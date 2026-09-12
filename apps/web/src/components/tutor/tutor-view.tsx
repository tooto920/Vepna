"use client";

import {
  FormEvent,
  useCallback,
  useEffect,
  useRef,
  useState,
} from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { WorkspaceNav } from "@/components/shell/workspace-nav";
import {
  Badge,
  Button,
  EmptyState,
  ErrorState,
  Icon,
  Skeleton,
} from "@/components/ui";
import {
  ApiClientError,
  apiClient,
  streamTutorMessage,
} from "@/lib/api-client";
import type {
  ApiActor,
  ApiAiStatus,
  ApiAssignment,
  ApiTutorConversation,
  ApiTutorMessage,
} from "@/lib/api-client";

interface UiMessage extends ApiTutorMessage {
  pending?: boolean;
}

const STATUS_LABELS: Record<ApiAiStatus["state"], string> = {
  online: "Připraven",
  model_unavailable: "Model chybí",
  offline: "Offline",
  degraded: "Omezený provoz",
  disabled: "Vypnuto",
};

function viewError(error: unknown): string {
  return error instanceof ApiClientError
    ? error.message
    : "AI Tutor se nepodařilo načíst. Zkuste to prosím znovu.";
}

function tempId(prefix: string): string {
  return `${prefix}-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

export function TutorView() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const requestedAssignmentId = searchParams.get("assignment");
  const [actor, setActor] = useState<ApiActor | null>(null);
  const [status, setStatus] = useState<ApiAiStatus | null>(null);
  const [conversations, setConversations] = useState<ApiTutorConversation[]>([]);
  const [assignments, setAssignments] = useState<ApiAssignment[]>([]);
  const [selectedConversationId, setSelectedConversationId] = useState<string | null>(null);
  const [selectedAssignmentId, setSelectedAssignmentId] = useState<string | null>(
    requestedAssignmentId,
  );
  const [messages, setMessages] = useState<UiMessage[]>([]);
  const [draft, setDraft] = useState("");
  const [loading, setLoading] = useState(true);
  const [messagesLoading, setMessagesLoading] = useState(false);
  const [creating, setCreating] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [streamError, setStreamError] = useState<string | null>(null);
  const [lastFailedContent, setLastFailedContent] = useState<string | null>(null);
  const [online, setOnline] = useState(true);
  const [announcement, setAnnouncement] = useState("");
  const abortRef = useRef<AbortController | null>(null);
  const transcriptRef = useRef<HTMLDivElement>(null);
  const keepAtBottomRef = useRef(true);

  const loadWorkspace = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [nextActor, nextStatus, nextConversations, classes] = await Promise.all([
        apiClient.getMe(),
        apiClient.getAiStatus(),
        apiClient.getTutorConversations(),
        apiClient.getClasses(),
      ]);
      const assignmentGroups = await Promise.all(
        classes.map((schoolClass) => apiClient.getAssignments(schoolClass.id)),
      );
      const nextAssignments = assignmentGroups.flat();
      setActor(nextActor);
      setStatus(nextStatus);
      setConversations(nextConversations);
      setAssignments(nextAssignments);
      setSelectedAssignmentId((current) => {
        const requested = current ?? requestedAssignmentId;
        return requested && nextAssignments.some((item) => item.id === requested)
          ? requested
          : nextAssignments[0]?.id ?? null;
      });
      setSelectedConversationId((current) => {
        if (current && nextConversations.some((item) => item.id === current)) return current;
        const contextual = requestedAssignmentId
          ? nextConversations.find((item) => item.assignment_id === requestedAssignmentId)
          : undefined;
        return contextual?.id ?? nextConversations[0]?.id ?? null;
      });
    } catch (requestError) {
      if (requestError instanceof ApiClientError && requestError.status === 401) {
        router.replace("/login?reason=expired");
        return;
      }
      setError(viewError(requestError));
    } finally {
      setLoading(false);
    }
  }, [requestedAssignmentId, router]);

  useEffect(() => {
    void loadWorkspace();
  }, [loadWorkspace]);

  useEffect(() => {
    const update = () => setOnline(navigator.onLine);
    update();
    window.addEventListener("online", update);
    window.addEventListener("offline", update);
    return () => {
      window.removeEventListener("online", update);
      window.removeEventListener("offline", update);
    };
  }, []);

  useEffect(() => {
    if (!selectedConversationId) {
      setMessages([]);
      return;
    }
    let current = true;
    setMessagesLoading(true);
    setStreamError(null);
    void apiClient
      .getTutorMessages(selectedConversationId)
      .then((items) => {
        if (current) setMessages(items);
      })
      .catch((requestError: unknown) => {
        if (current) setStreamError(viewError(requestError));
      })
      .finally(() => {
        if (current) setMessagesLoading(false);
      });
    return () => {
      current = false;
    };
  }, [selectedConversationId]);

  useEffect(() => {
    if (!keepAtBottomRef.current) return;
    const transcript = transcriptRef.current;
    if (transcript) transcript.scrollTop = transcript.scrollHeight;
  }, [messages, generating]);

  async function createConversation(): Promise<ApiTutorConversation> {
    setCreating(true);
    setStreamError(null);
    try {
      const conversation = await apiClient.createTutorConversation({
        assignment_id: selectedAssignmentId,
      });
      setConversations((current) => [conversation, ...current]);
      setSelectedConversationId(conversation.id);
      setMessages([]);
      return conversation;
    } finally {
      setCreating(false);
    }
  }

  async function startNewConversation() {
    try {
      await createConversation();
      setAnnouncement("Nová konverzace je připravená.");
    } catch (requestError) {
      setStreamError(viewError(requestError));
    }
  }

  async function sendContent(content: string) {
    const normalized = content.trim();
    if (!normalized || generating) return;
    if (!online) {
      setStreamError("Zařízení je offline. Po obnovení připojení můžete pokračovat.");
      return;
    }
    if (!status?.available) {
      setStreamError(status?.message ?? "AI Tutor není právě dostupný.");
      return;
    }

    let conversationId = selectedConversationId;
    try {
      if (!conversationId) conversationId = (await createConversation()).id;
    } catch (requestError) {
      setStreamError(viewError(requestError));
      return;
    }

    const now = new Date().toISOString();
    const userId = tempId("user");
    const assistantId = tempId("assistant");
    const userMessage: UiMessage = {
      id: userId,
      conversation_id: conversationId,
      role: "USER",
      content: normalized,
      created_at: now,
    };
    const assistantMessage: UiMessage = {
      id: assistantId,
      conversation_id: conversationId,
      role: "ASSISTANT",
      content: "",
      created_at: now,
      pending: true,
    };
    setMessages((current) => [...current, userMessage, assistantMessage]);
    setDraft("");
    setGenerating(true);
    setStreamError(null);
    setLastFailedContent(null);
    setAnnouncement("AI Tutor připravuje odpověď.");
    keepAtBottomRef.current = true;
    const controller = new AbortController();
    abortRef.current = controller;

    try {
      await streamTutorMessage(
        conversationId,
        normalized,
        {
          onToken: (token) => {
            setMessages((current) =>
              current.map((item) =>
                item.id === assistantId
                  ? { ...item, content: item.content + token }
                  : item,
              ),
            );
          },
          onDone: (message) => {
            setMessages((current) =>
              current.map((item) => (item.id === assistantId ? message : item)),
            );
          },
        },
        controller.signal,
      );
      setAnnouncement("Odpověď AI Tutora je hotová.");
      setConversations((current) =>
        current.map((item) =>
          item.id === conversationId ? { ...item, updated_at: new Date().toISOString() } : item,
        ),
      );
    } catch (requestError) {
      const cancelled = requestError instanceof ApiClientError && requestError.code === "AiCancelled";
      setStreamError(
        cancelled ? "Generování bylo zastaveno. Můžete otázku upravit nebo odeslat znovu." : viewError(requestError),
      );
      setLastFailedContent(normalized);
      try {
        setMessages(await apiClient.getTutorMessages(conversationId));
      } catch {
        setMessages((current) => current.filter((item) => item.id !== assistantId));
      }
    } finally {
      abortRef.current = null;
      setGenerating(false);
    }
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void sendContent(draft);
  }

  if (loading) return <TutorLoading />;
  if (error) {
    return (
      <div className="container-page py-12">
        <ErrorState title="AI Tutor se nepodařilo načíst" description={error} onRetry={() => void loadWorkspace()} />
      </div>
    );
  }

  const selectedConversation = conversations.find((item) => item.id === selectedConversationId);
  const selectedAssignment = assignments.find((item) => item.id === selectedAssignmentId);
  const disabled = !online || !status?.available;

  return (
    <div className="container-wide py-6 md:py-8">
      <WorkspaceNav active="tutor" role={actor?.role ?? undefined} platformOperator={actor?.platform_operator} />
      <header className="flex flex-col gap-5 py-7 md:flex-row md:items-end md:justify-between">
        <div>
          <p className="section-kicker">Bezpečný pedagogický asistent</p>
          <h1 className="mt-3 text-h1 font-semibold text-ink-900">AI Tutor</h1>
          <p className="mt-2 max-w-2xl text-body text-ink-600">
            Pomáhá pochopit další krok. Kontext školy i oprávnění vždy sestavuje server.
          </p>
        </div>
        <StatusBadge status={status} online={online} />
      </header>

      {!online ? (
        <div role="status" className="mb-4 rounded-sm border border-warning bg-warning-bg px-4 py-3 text-body-sm text-warning-text">
          Jste offline. Historii můžete číst, nové odpovědi se odešlou až po obnovení připojení.
        </div>
      ) : null}
      {status && !status.available ? (
        <div role="status" className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-sm border border-line-strong bg-surface-muted px-4 py-3">
          <div>
            <p className="font-medium text-ink-900">{status.message}</p>
            <p className="mt-1 text-caption text-ink-500">Lekce, úlohy a odevzdání zůstávají plně dostupné.</p>
          </div>
          <Button type="button" variant="secondary" size="sm" onClick={() => void loadWorkspace()}>
            <Icon name="refresh" className="size-4" /> Ověřit znovu
          </Button>
        </div>
      ) : null}

      <div className="grid min-h-[42rem] overflow-hidden rounded-lg border border-line bg-surface shadow-sm lg:grid-cols-[18rem_minmax(0,1fr)]">
        <aside className="border-b border-line bg-surface-muted lg:border-b-0 lg:border-r">
          <div className="border-b border-line p-4">
            <label htmlFor="tutor-context" className="text-caption font-semibold uppercase tracking-wide text-ink-500">
              Kontext nové konverzace
            </label>
            <select
              id="tutor-context"
              value={selectedAssignmentId ?? ""}
              onChange={(event) => setSelectedAssignmentId(event.target.value || null)}
              disabled={creating || generating}
              className="mt-2 h-11 w-full rounded-sm border border-line-strong bg-surface px-3 text-body-sm text-ink-900"
            >
              <option value="">Obecná konzultace</option>
              {assignments.map((assignment) => (
                <option key={assignment.id} value={assignment.id}>{assignment.title}</option>
              ))}
            </select>
            <Button
              type="button"
              variant="secondary"
              className="mt-3 w-full"
              loading={creating}
              onClick={() => void startNewConversation()}
            >
              <Icon name="plus" className="size-4" /> Nová konverzace
            </Button>
          </div>
          <div className="max-h-64 overflow-y-auto p-2 lg:max-h-[33rem]">
            <p className="px-2 pb-2 pt-1 text-caption font-semibold uppercase tracking-wide text-ink-500">Historie</p>
            {conversations.length === 0 ? (
              <p className="px-2 py-5 text-body-sm leading-relaxed text-ink-500">
                Zatím tu nic není. Zvolte úlohu a položte první otázku.
              </p>
            ) : (
              <ul className="space-y-1" role="list">
                {conversations.map((conversation) => (
                  <li key={conversation.id}>
                    <button
                      type="button"
                      onClick={() => setSelectedConversationId(conversation.id)}
                      aria-pressed={conversation.id === selectedConversationId}
                      className={`w-full rounded-sm px-3 py-3 text-left transition-colors duration-(--duration-fast) ${conversation.id === selectedConversationId ? "bg-ink-900 text-white" : "text-ink-700 hover:bg-surface-sunken"}`}
                    >
                      <span className="block truncate text-body-sm font-medium">{conversation.title}</span>
                      <span className={`mt-1 block text-caption ${conversation.id === selectedConversationId ? "text-white/55" : "text-ink-500"}`}>
                        {new Date(conversation.updated_at).toLocaleDateString("cs-CZ")}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </aside>

        <section className="flex min-w-0 flex-col bg-surface" aria-label="Konverzace s AI Tutorem">
          <div className="flex min-h-20 flex-wrap items-center justify-between gap-3 border-b border-line px-5 py-4 md:px-6">
            <div className="min-w-0">
              <h2 className="truncate font-semibold text-ink-900">{selectedConversation?.title ?? "Nová konverzace"}</h2>
              <p className="mt-1 truncate text-caption text-ink-500">
                {selectedAssignment?.title ? `Kontext: ${selectedAssignment.title}` : "Bez konkrétní úlohy"}
              </p>
            </div>
            {actor?.role === "SCHOOL_ADMIN" && status?.provider ? (
              <span className="text-caption text-ink-500">
                {status.provider} · {status.model ?? "model neurčen"} · {status.latency_ms ?? "—"} ms
              </span>
            ) : null}
          </div>

          <div
            ref={transcriptRef}
            onScroll={(event) => {
              const element = event.currentTarget;
              keepAtBottomRef.current = element.scrollHeight - element.scrollTop - element.clientHeight < 120;
            }}
            className="min-h-0 flex-1 overflow-y-auto px-4 py-6 md:px-8"
            role="log"
            aria-label="Historie zpráv"
          >
            {messagesLoading ? <MessageSkeletons /> : null}
            {!messagesLoading && messages.length === 0 ? (
              <EmptyState
                title="Začněte tím, co právě řešíte"
                description="Popište vlastní pokus nebo místo, kde jste se zasekli. Tutor nabídne další krok, ne hotový výsledek."
                icon={<Icon name="spark" className="size-8" />}
              />
            ) : null}
            {!messagesLoading && messages.length > 0 ? (
              <ol className="mx-auto flex w-full max-w-3xl flex-col gap-6">
                {messages.map((message) => (
                  <MessageBubble key={message.id} message={message} />
                ))}
              </ol>
            ) : null}
          </div>

          <div className="border-t border-line bg-surface p-4 md:px-6 md:py-5">
            {streamError ? (
              <div role="alert" className="mx-auto mb-3 flex max-w-3xl flex-wrap items-center justify-between gap-3 rounded-sm border border-danger-bg bg-danger-bg/45 px-4 py-3 text-body-sm text-danger-text">
                <span>{streamError}</span>
                {lastFailedContent && !generating ? (
                  <button type="button" className="inline-flex min-h-9 items-center gap-2 font-semibold underline" onClick={() => void sendContent(lastFailedContent)}>
                    <Icon name="refresh" className="size-4" /> Zkusit znovu
                  </button>
                ) : null}
              </div>
            ) : null}
            <form onSubmit={handleSubmit} className="mx-auto max-w-3xl">
              <label htmlFor="tutor-message" className="sr-only">Zpráva pro AI Tutora</label>
              <div className="rounded-md border border-line-strong bg-surface shadow-xs focus-within:border-accent-700 focus-within:ring-2 focus-within:ring-accent-100">
                <textarea
                  id="tutor-message"
                  value={draft}
                  onChange={(event) => setDraft(event.target.value)}
                  onKeyDown={(event) => {
                    if (event.key === "Enter" && !event.shiftKey) {
                      event.preventDefault();
                      event.currentTarget.form?.requestSubmit();
                    }
                  }}
                  maxLength={2000}
                  rows={3}
                  disabled={generating}
                  placeholder="Např. Nerozumím, proč funkce vrací None…"
                  className="block w-full resize-none rounded-t-md bg-transparent px-4 py-3 text-body text-ink-900 outline-none placeholder:text-ink-400 disabled:opacity-60"
                />
                <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line px-3 py-2">
                  <span className="text-caption text-ink-500">Enter odeslat · Shift + Enter nový řádek · {draft.length}/2000</span>
                  {generating ? (
                    <Button type="button" variant="secondary" size="sm" onClick={() => abortRef.current?.abort()}>
                      <Icon name="stop" className="size-4" /> Zastavit
                    </Button>
                  ) : (
                    <Button type="submit" size="sm" disabled={disabled || !draft.trim()}>
                      Odeslat <Icon name="arrow" className="size-4" />
                    </Button>
                  )}
                </div>
              </div>
              <p className="mt-2 text-center text-caption text-ink-500">AI se může mýlit. Ověřujte výsledek a nesdílejte citlivé údaje.</p>
            </form>
          </div>
        </section>
      </div>
      <p className="sr-only" aria-live="polite">{announcement}</p>
      <div className="mt-4 text-center text-caption text-ink-500">
        Zpět na <Link href="/learn" className="font-medium text-accent-700 underline">výukový prostor</Link>
      </div>
    </div>
  );
}

function StatusBadge({ status, online }: { status: ApiAiStatus | null; online: boolean }) {
  const state = online ? status?.state ?? "offline" : "offline";
  const tone = state === "online" ? "success" : state === "model_unavailable" ? "warning" : "neutral";
  return <Badge tone={tone}>{online ? STATUS_LABELS[state] : "Zařízení offline"}</Badge>;
}

function TutorLoading() {
  return (
    <div className="container-wide py-8">
      <Skeleton className="h-11 w-72 max-w-full" />
      <div className="mt-6 grid min-h-[42rem] overflow-hidden rounded-lg border border-line lg:grid-cols-[18rem_1fr]">
        <div className="border-r border-line bg-surface-muted p-4"><Skeleton className="h-11 w-full" /></div>
        <div className="p-8"><MessageSkeletons /></div>
      </div>
    </div>
  );
}

function MessageSkeletons() {
  return (
    <div className="mx-auto max-w-3xl space-y-6" aria-hidden="true">
      <Skeleton className="ml-auto h-16 w-3/5" />
      <Skeleton className="h-28 w-4/5" />
      <Skeleton className="ml-auto h-14 w-1/2" />
    </div>
  );
}

function MessageBubble({ message }: { message: UiMessage }) {
  const assistant = message.role === "ASSISTANT";
  const [copied, setCopied] = useState(false);

  async function copy() {
    try {
      await navigator.clipboard.writeText(message.content);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1200);
    } catch {
      setCopied(false);
    }
  }

  return (
    <li className={`flex ${assistant ? "justify-start" : "justify-end"}`}>
      <article
        className={`group max-w-[92%] md:max-w-[82%] ${assistant ? "w-full" : ""}`}
        data-testid={`tutor-message-${message.role.toLowerCase()}`}
      >
        <div className="mb-2 flex items-center gap-2 text-caption font-medium text-ink-500">
          {assistant ? <span className="flex size-6 items-center justify-center rounded-sm bg-ink-900 text-white"><Icon name="spark" className="size-3.5" /></span> : null}
          <span>{assistant ? "Vepna Tutor" : "Vy"}</span>
          {message.pending ? <span role="status">· generuje…</span> : null}
        </div>
        <div
          className={`rounded-lg px-4 py-3 text-body-sm leading-relaxed ${assistant ? "rounded-tl-sm border border-line bg-surface-muted text-ink-800" : "rounded-tr-sm bg-ink-900 text-white"}`}
          data-testid="tutor-message-content"
        >
          {message.pending && !message.content ? <TypingIndicator /> : <MessageContent content={message.content} />}
        </div>
        {assistant && message.content && !message.pending ? (
          <button type="button" onClick={() => void copy()} className="mt-2 inline-flex min-h-9 items-center gap-2 rounded-sm px-2 text-caption font-medium text-ink-500 transition-colors hover:bg-surface-sunken hover:text-ink-900" aria-label={copied ? "Odpověď zkopírována" : "Kopírovat odpověď"}>
            <Icon name={copied ? "check" : "copy"} className="size-3.5" /> {copied ? "Zkopírováno" : "Kopírovat"}
          </button>
        ) : null}
      </article>
    </li>
  );
}

function MessageContent({ content }: { content: string }) {
  const parts = content.split(/```([\w+-]*)\n?([\s\S]*?)```/g);
  return (
    <>
      {parts.map((part, index) => {
        if (index % 3 === 1) return null;
        if (index % 3 === 2) {
          const language = parts[index - 1];
          return (
            <div key={`${index}-${part.slice(0, 12)}`} className="my-3 overflow-hidden rounded-sm border border-white/10 bg-ink-900 text-white">
              {language ? <div className="border-b border-white/10 px-3 py-1.5 text-[11px] uppercase tracking-wide text-white/45">{language}</div> : null}
              <pre className="overflow-x-auto p-3 text-caption leading-relaxed"><code>{part.trimEnd()}</code></pre>
            </div>
          );
        }
        return part.split(/\n{2,}/).map((paragraph, paragraphIndex) => (
          paragraph ? <p key={`${index}-${paragraphIndex}`} className="whitespace-pre-wrap [&+p]:mt-3">{paragraph}</p> : null
        ));
      })}
    </>
  );
}

function TypingIndicator() {
  return (
    <span className="inline-flex items-center gap-1" aria-label="AI Tutor píše">
      {[0, 1, 2].map((item) => <span key={item} className="tutor-typing-dot size-1.5 rounded-full bg-ink-400" style={{ animationDelay: `${item * 120}ms` }} />)}
    </span>
  );
}
