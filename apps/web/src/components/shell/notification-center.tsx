"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { Icon, Skeleton } from "@/components/ui";
import { ApiClientError, apiClient } from "@/lib/api-client";
import type { ApiNotification } from "@/lib/api-client";
import { cn } from "@/lib/cn";

function notificationHref(notification: ApiNotification): string {
  // Only known, first-party routes are returned. Related IDs never become URLs.
  switch (notification.type) {
    case "ASSIGNMENT_PUBLISHED":
    case "SUBMISSION_CREATED":
    case "SUBMISSION_GRADED":
      return "/learn";
  }
}

function formatTimestamp(value: string): string {
  const date = new Date(value);
  const elapsedMinutes = Math.max(0, Math.floor((Date.now() - date.getTime()) / 60_000));
  if (elapsedMinutes < 1) return "Právě teď";
  if (elapsedMinutes < 60) return `Před ${elapsedMinutes} min`;
  if (elapsedMinutes < 24 * 60) return `Před ${Math.floor(elapsedMinutes / 60)} h`;
  return date.toLocaleDateString("cs-CZ", { day: "numeric", month: "short" });
}

function errorMessage(error: unknown): string {
  return error instanceof ApiClientError
    ? error.message
    : "Oznámení se nepodařilo načíst.";
}

export function NotificationCenter() {
  const [open, setOpen] = useState(false);
  const [notifications, setNotifications] = useState<ApiNotification[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [announcement, setAnnouncement] = useState("");
  const triggerRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const rootRef = useRef<HTMLDivElement>(null);

  const loadUnreadCount = useCallback(async () => {
    try {
      const result = await apiClient.getNotificationUnreadCount();
      setUnreadCount(result.unread_count);
    } catch {
      // The surrounding authenticated view owns global session/error handling.
    }
  }, []);

  const loadNotifications = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [result, count] = await Promise.all([
        apiClient.getNotifications(),
        apiClient.getNotificationUnreadCount(),
      ]);
      setNotifications(result);
      setUnreadCount(count.unread_count);
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadUnreadCount();
  }, [loadUnreadCount]);

  useEffect(() => {
    if (!open) return;
    void loadNotifications();
    panelRef.current?.focus();

    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setOpen(false);
        triggerRef.current?.focus();
      }
    }

    function handlePointerDown(event: PointerEvent) {
      if (!rootRef.current?.contains(event.target as Node)) setOpen(false);
    }

    document.addEventListener("keydown", handleKeyDown);
    document.addEventListener("pointerdown", handlePointerDown);
    return () => {
      document.removeEventListener("keydown", handleKeyDown);
      document.removeEventListener("pointerdown", handlePointerDown);
    };
  }, [loadNotifications, open]);

  async function markRead(notification: ApiNotification) {
    if (notification.read_at) return;
    const markedAt = new Date().toISOString();
    setNotifications((current) =>
      current.map((item) =>
        item.id === notification.id ? { ...item, read_at: markedAt } : item,
      ),
    );
    setUnreadCount((current) => Math.max(0, current - 1));
    try {
      const updated = await apiClient.markNotificationRead(notification.id);
      setNotifications((current) =>
        current.map((item) => (item.id === updated.id ? updated : item)),
      );
      setAnnouncement("Oznámení bylo označeno jako přečtené.");
    } catch (requestError) {
      setNotifications((current) =>
        current.map((item) => (item.id === notification.id ? notification : item)),
      );
      setUnreadCount((current) => current + 1);
      setError(errorMessage(requestError));
    }
  }

  async function markAllRead() {
    const previous = notifications;
    const previousCount = unreadCount;
    const markedAt = new Date().toISOString();
    setNotifications((current) =>
      current.map((item) => (item.read_at ? item : { ...item, read_at: markedAt })),
    );
    setUnreadCount(0);
    try {
      await apiClient.markAllNotificationsRead();
      setAnnouncement("Všechna oznámení byla označena jako přečtená.");
    } catch (requestError) {
      setNotifications(previous);
      setUnreadCount(previousCount);
      setError(errorMessage(requestError));
    }
  }

  const triggerLabel =
    unreadCount > 0
      ? `Oznámení, nepřečtených: ${unreadCount}`
      : "Oznámení, žádná nepřečtená";

  return (
    <div ref={rootRef} className="relative ml-auto flex shrink-0 items-center pl-2">
      <button
        ref={triggerRef}
        type="button"
        aria-label={triggerLabel}
        aria-expanded={open}
        aria-controls="notification-panel"
        className="relative inline-flex size-11 items-center justify-center rounded-sm text-ink-600 transition-colors duration-(--duration-fast) hover:bg-surface-sunken hover:text-ink-900"
        onClick={() => setOpen((current) => !current)}
      >
        <Icon name="bell" className="size-5" />
        {unreadCount > 0 ? (
          <span
            aria-hidden="true"
            className="absolute right-0.5 top-0.5 min-w-4 rounded-full bg-accent-700 px-1 text-center text-[10px] font-bold leading-4 text-white"
          >
            {unreadCount > 99 ? "99+" : unreadCount}
          </span>
        ) : null}
      </button>

      {open ? (
        <div
          ref={panelRef}
          id="notification-panel"
          role="region"
          aria-label="Oznámení"
          tabIndex={-1}
          className="absolute right-0 top-[calc(100%+0.5rem)] z-50 w-[min(24rem,calc(100vw-2rem))] overflow-hidden rounded-lg border border-line bg-surface-raised shadow-lg"
        >
          <div className="flex items-center justify-between gap-4 border-b border-line px-4 py-3">
            <div>
              <h2 className="text-body font-semibold text-ink-900">Oznámení</h2>
              <p className="text-caption text-ink-500">
                {unreadCount > 0 ? `${unreadCount} nepřečtených` : "Vše je přečtené"}
              </p>
            </div>
            {unreadCount > 0 ? (
              <button
                type="button"
                className="rounded-sm px-2 py-1 text-caption font-semibold text-accent-700 hover:bg-accent-50"
                onClick={() => void markAllRead()}
              >
                Přečíst vše
              </button>
            ) : null}
          </div>

          {loading ? (
            <div aria-label="Načítání oznámení" className="space-y-3 p-4">
              <Skeleton className="h-14 w-full" />
              <Skeleton className="h-14 w-full" />
              <Skeleton className="h-14 w-4/5" />
            </div>
          ) : error ? (
            <div className="p-5 text-center">
              <p role="alert" className="text-body-sm text-danger-text">{error}</p>
              <button
                type="button"
                className="mt-3 rounded-sm px-3 py-2 text-body-sm font-semibold text-accent-700 hover:bg-accent-50"
                onClick={() => void loadNotifications()}
              >
                Zkusit znovu
              </button>
            </div>
          ) : notifications.length === 0 ? (
            <div className="px-6 py-9 text-center">
              <span className="mx-auto flex size-10 items-center justify-center rounded-full bg-surface-sunken text-ink-500">
                <Icon name="bell" />
              </span>
              <p className="mt-3 text-body-sm font-semibold text-ink-900">Zatím bez oznámení</p>
              <p className="mt-1 text-caption text-ink-500">
                Nová zadání a hodnocení se objeví tady.
              </p>
            </div>
          ) : (
            <ul className="max-h-96 divide-y divide-line overflow-y-auto">
              {notifications.map((notification) => {
                const unread = notification.read_at === null;
                return (
                  <li
                    key={notification.id}
                    className={cn("relative", unread && "bg-accent-50/60")}
                  >
                    <div className="flex items-start gap-2 px-4 py-3">
                      <Link
                        href={notificationHref(notification)}
                        className="min-w-0 flex-1 rounded-sm"
                        onClick={() => void markRead(notification)}
                      >
                        <div className="flex items-center gap-2">
                          {unread ? (
                            <span className="text-[10px] font-bold uppercase tracking-wide text-accent-700">
                              Nové
                            </span>
                          ) : null}
                          <time
                            dateTime={notification.created_at}
                            className="text-caption text-ink-500"
                          >
                            {formatTimestamp(notification.created_at)}
                          </time>
                        </div>
                        <p className={cn("mt-1 text-body-sm text-ink-900", unread && "font-semibold")}>
                          {notification.title}
                        </p>
                        <p className="mt-0.5 line-clamp-2 text-caption text-ink-600">
                          {notification.body}
                        </p>
                      </Link>
                      {unread ? (
                        <button
                          type="button"
                          aria-label={`Označit „${notification.title}“ jako přečtené`}
                          className="mt-1 inline-flex size-9 shrink-0 items-center justify-center rounded-sm text-ink-500 hover:bg-surface hover:text-ink-900"
                          onClick={() => void markRead(notification)}
                        >
                          <Icon name="check" className="size-4" />
                        </button>
                      ) : null}
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      ) : null}
      <p className="sr-only" aria-live="polite">{announcement}</p>
    </div>
  );
}
