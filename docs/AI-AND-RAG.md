# Vepna — AI Infrastructure, Tutor & RAG

Status: **PROPOSAL** — awaiting approval before Phase 0.
Covers: inference abstraction, GPU worker pool & queue, model strategy,
tutor pedagogy engine, safety pipeline, RAG ingestion/retrieval, file storage.

---

## 1. Goals & Non-Goals

Goals:
- Tutor-like AI: hints and guided discovery, not answer vending.
- Backend-agnostic inference: swap Ollama → vLLM → hosted without app changes.
- Survive GPU failure with graceful degradation; never block non-AI features.
- Czech-language quality as a first-class engineering metric.
- Permission-respecting retrieval over teacher materials (RAG).

Non-goals v1: multi-modal input, voice, agent tool-calling, fine-tuning,
realtime (<300 ms) interactivity — streaming latency budget is seconds, not ms.

## 2. Inference Abstraction

The application depends only on this interface (`services/gpu-worker` and the
API's `tutor` module share it):

```python
class InferenceEngine(Protocol):
    async def chat(
        self, messages: list[ChatMessage], *, params: ChatParams,
        on_token: Callable[[str], Awaitable[None]] | None = None,
    ) -> ChatResult: ...
    async def embed(self, texts: list[str]) -> list[list[float]]: ...
    async def health(self) -> EngineHealth: ...

@dataclass(frozen=True)
class ChatParams:
    max_tokens: int = 700
    temperature: float = 0.4
    stop: tuple[str, ...] = ()
    timeout_s: float = 90
```

Implementations:
| Engine | Status | Notes |
|---|---|---|
| `OllamaEngine` | v1 | HTTP to `localhost:11434`, streaming via NDJSON |
| `OpenAICompatEngine` | v1.5 | same protocol covers vLLM/LiteLLM/any OpenAI-shaped API → future GPU nodes or burst-to-cloud |
| `FakeEngine` | tests/CI | deterministic canned responses; E2E runs without a GPU |

Model selection, context limits, and per-job timeouts come from
`system_settings` / license features — never hard-coded.

## 3. Model Strategy (Czech-first)

| Role | Primary candidate | Alternatives to benchmark | Why |
|---|---|---|---|
| Tutor chat | **Qwen2.5-Coder-7B-Instruct** (Q4_K_M ≈ 4.7 GB) | Mistral-Nemo-12B, Gemma-2-9B-it, Qwen2.5-14B if VRAM allows | strongest open coding ability at small size; adequate Czech; fast enough for classroom bursts |
| Embeddings | **bge-m3** (1024-dim) | multilingual-e5-large | strong Czech retrieval; runs on CPU or GPU |
| Reranker (Phase 7+) | bge-reranker-v2-m3 | — | improves precision when corpus grows |

**Evaluation harness built before pilot** (~150 golden Czech tutoring dialogs +
code-explanation tasks): score hint quality, refusal-of-full-solution rate,
Czech fluency (diacritics correctness), hallucination rate vs materials.
Model choice is data-driven, re-run per candidate release. This is the single
highest-leverage AI engineering task.

## 4. Queue & GPU Worker Design

Redis Streams, two consumer groups by priority class:

```text
ai:jobs:{interactive}   student chat, hints          (SLO: start < 3 s)
ai:jobs:{batch}         grading explanations, embeddings, summaries
```

Job envelope (JSON): `{id, kind, org_id, user_id, payload, reply_channel,
deadline_at, attempt}`.

Worker loop:
1. `XREADGROUP` lease job (BLOCK 5 s), `XADD` heartbeat key `ai:hb:{id}` TTL 15 s.
2. Execute via `InferenceEngine`; publish tokens to Redis pub/sub `ai:replies:{id}`;
   final result + usage counters in completion message.
3. `XACK` + completion event. On crash: heartbeat expires → another worker
   claims via pending-list reclaim (min-idle-time) → retry ≤ 2 → dead-letter stream.

Cancellation: client disconnect sets `ai:cancel:{id}`; worker checks between
token batches and aborts (saves GPU time).

Backpressure & fairness:
- Per-user pending cap: 3 interactive jobs (429 beyond).
- Per-org concurrent cap from license features (default 5).
- Global queue cap 500; beyond that instant graceful "fronta je plná" response.
- Round-robin across orgs so one school cannot starve others.

Circuit breaker (per engine endpoint):
- Trip: 5 consecutive failures OR p95 wait > 60 s over 2 min.
- States closed→open(60 s)→half-open(probe). While open, API short-circuits to
  degradation mode without touching the queue.

## 5. Capacity Planning (illustrative math)

Assume 24 GB GPU (adjust when hardware confirmed):
- Qwen2.5-Coder-7B Q4_K_M ≈ 4.7 GB weights + KV cache ~0.5–1 GB/concurrent seq
  → comfortably 8–12 concurrent sequences within Ollama's parallel setting.
- Classroom burst: 30 students submit questions within ~60 s.
  At ~8 concurrent × ~25 tok/s effective each → drain 30 requests in roughly
  2–4 minutes worst case; typical interleaved usage feels near-instant.
- Mitigations if pilot shows pain: smaller/faster model tier for first-response
  ("acknowledge + plan" token-cheap reply), raise concurrency via quantized KV,
  add second GPU node (architecture already supports N workers).

Key point: user count does not scale AI load linearly — quotas + queue caps bound
worst-case GPU demand deterministically.

## 6. Graceful Degradation Matrix

| Failure | User-visible behavior | Non-AI impact |
|---|---|---|
| gpu-worker down | chat returns friendly "AI je dočasně nedostupné", auto-retry later | none |
| Ollama down, worker up | breaker opens, same message | none |
| Queue saturated | immediate polite 429 with retry-after | none |
| Slow model (high wait) | queued indicator with position; batch jobs yield to interactive | none |
| Embedding model down | uploads still stored; chunking deferred; search falls back to full-text-only | minor |
| Redis down | platform read paths degrade (no AI, no rate-limit new logins? — sessions are DB-backed fallback read-only) | partial; see OPERATIONS drills |

## 7. Tutor Pedagogy Engine

The differentiator. Implemented as an explicit state machine per
conversation+exercise, not free-form chat:

```text
states: ASSESS → HINT_1 → HINT_2 → … → HINT_N → SCAFFOLD_EXAMPLE →
        (policy gate) SOLUTION_DISCUSSION
transitions driven by: student messages, submission results, hint-ladder index,
reveal_solution_policy, teacher settings
```

Rules encoded in system policy + enforced by orchestration:
1. Never output a complete working solution while hints remain unused and
   policy forbids reveal. The orchestrator *removes* solution material from
   context entirely unless the gate is open — the model cannot leak what it
   was never given.
2. Start by diagnosing: ask what the student already tried/understands.
3. Use exercise `hints[]` ladder verbatim before improvising.
4. Adapt level from progress profile (e.g., "zná proměnné a podmínky, bojuje s cykly").
5. Praise process, normalize errors, keep responses ≤ ~150 words unless asked.
6. When solution gate opens (attempts ≥ N or teacher toggle), discuss the
   solution step-by-step with explanation — logged as SOLUTION_REVEALED.
7. Off-topic requests → gentle redirect to the task; repeated attempts →
   INJECTION_SUSPECTED signal.

Context assembly order (all server-side, all authorized):
system policy → conversation summary (if long) → lesson/exercise metadata →
RAG chunks (if any) → student level profile → recent turns (sliding window).

## 8. Safety Pipeline

Pre-model:
- Input length cap (2 000 chars), strip control chars.
- Injection heuristics (pattern + lightweight classifier later).
- Quota/rate checks.

Post-model (before persisting/streaming end):
- Secret-pattern scanner (API-key shapes, connection strings, private IPs).
- Cross-tenant identifier check (other org slugs/user emails must not appear).
- Solution-leak heuristic when gate closed (similarity of output to solution_code;
  high similarity ⇒ replace tail with safe continuation + flag).
- Self-harm / crisis keyword detection → supportive static resources shown to
  student AND flagged to school admin per duty-of-care design (**legal review required**
  on notification mechanics — privacy vs care tradeoff).
- All flags → security_events with severity; dashboard for school admin.

## 9. RAG Pipeline

### 9.1 Ingestion (ARQ workflow, resumable stages recorded in ingestion_jobs)

```text
UPLOADED → scan(ClamAV) → extract(sandboxed parser) → clean/normalize text
        → chunk(structure-aware) → embed(bge-m3, batched) → index(pgvector)
        → READY
```

Chunking: split on headings/paragraph boundaries; target ~512 tokens, overlap
~64 tokens; attach heading breadcrumb to each chunk for retrieval context;
code blocks kept whole when ≤ 200 lines.

### 9.2 Retrieval (hybrid)

```sql
-- vector leg (org + visibility filtered BEFORE ranking)
SELECT id, content, 1 - (embedding <=> :qvec) AS score
FROM material_chunks
WHERE organization_id = :org_id
  AND (:class_ids IS NULL OR scope_class_ids && :class_ids OR visibility = 'ORG')
ORDER BY embedding <=> :qvec LIMIT 20;

-- keyword leg over tsv; merged via Reciprocal Rank Fusion (k=60)
```

Permission filter is part of the SQL itself — retrieval physically cannot return
rows the actor may not read. Optional rerank pass (Phase 7+). Top 4–6 chunks
(≈1 500–2 500 tokens) go into the delimited untrusted-context block.

### 9.3 Answering with citations

Prompt requires answers grounded in `<materiál>` blocks; each claim cites
`[název materiálu, kapitola]`. If materials don't cover the question, tutor says
so explicitly and falls back to general tutoring (labeled as "not from your
teacher's materials"). No fabricated citations tolerated — citation strings are
validated against actually-retrieved chunk metadata before display.

### 9.4 Quality loop
- Teacher feedback button on AI answers ("pomohlo / nepomohlo") → eval dataset growth.
- Weekly review of sampled conversations for pedagogy quality (privacy-preserving sampling).

## 10. File Storage Design

- MinIO bucket `vepna-files`, versioning ON, quota per org enforced at API layer.
- Hot storage on NVMe-backed MinIO; backup/archive on HDD via restic snapshots
  (OPERATIONS §7). Lifecycle rules move nothing automatically in v1 (school data
  retention is contractual, not automatic).
- Access: never public. Downloads via short-TTL presigned GET after policy check,
  or API-proxied stream when audit matters.
- Deletion: soft delete in DB → GC job removes objects after retention window;
  versioned objects pruned by lifecycle rule.

## 11. Usage Accounting & Quotas

Every AI job writes `ai_usage` (tokens in/out, kind, org, user). Redis counters
(hydrated lazily) enforce:
- per-user hourly/daily message limits,
- per-org daily token budget (license feature),
- per-org concurrent jobs.
License seat counting (licensing module): distinct students active in trailing
30 days vs `licenses.seats_total`; thresholds trigger `license_events` and admin
notifications (enforcement ladder in ROADMAP §4).