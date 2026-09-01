# Vepna AI Tutor and local inference

Status: **implemented first vertical slice**. Authenticated users can create
private, tenant-scoped tutor conversations, attach an authorized assignment,
stream a response through the FastAPI API, and reload persisted history.
RAG, background GPU queues and teacher-governed solution reveal remain future
milestones and are not represented as production controls.

## Trust boundary

```text
browser -> Next.js -> FastAPI -> provider interface -> Ollama
                         |              |
                    PostgreSQL      local/private network
                       + Redis
```

The browser never receives an Ollama URL and never contacts a model directly.
User, organization and role come only from the server-side session. Assignment
context is loaded through the same object-aware policies as the learning API.
AI tables carry `organization_id` and use forced PostgreSQL RLS; conversation
ownership is additionally enforced in application queries.

## Implemented components

- `InferenceEngine`: provider-neutral chat and health contract.
- `OllamaEngine`: native `/api/chat` streaming and `/api/tags` model checks.
- `OpenAICompatEngine`: optional hosted/OpenAI-shaped provider boundary.
- `FakeEngine`: deterministic tests only; rejected for enabled production AI.
- `AiTutorService`: authorization, pedagogical context, persistence and usage.
- Redis quotas: user/hour, organization/day and cross-worker concurrency lease.
- Status states: disabled, online, offline and model unavailable.
- SSE API: bounded token stream, safe public failures and disconnect cancellation.

Default product bounds are 2,000 input characters, 700 output tokens, 12,000
output characters, 30 turns per user/hour, 500 turns per organization/day and
five concurrent turns per organization. All values are configurable within
server-enforced limits.

## Local Ollama

AI stays disabled in the base development stack. To run the CPU-compatible
Ollama service on the private Compose network:

```powershell
docker compose --env-file .env -f infra/compose/dev.yml -f infra/compose/ai.yml up --build -d
docker compose --env-file .env -f infra/compose/dev.yml -f infra/compose/ai.yml exec ollama ollama pull qwen2.5-coder:7b
```

No Ollama port is published by this profile. Only the API service can reach it.
Model downloads are deliberately explicit because they use significant disk
space and bandwidth.

For NVIDIA on a supported host, add `-f infra/compose/ai.nvidia.yml`. The host
must already have a working NVIDIA driver and NVIDIA Container Toolkit. For AMD
ROCm on Linux, add `-f infra/compose/ai.amd.yml`; the host must expose
`/dev/kfd` and `/dev/dri`. Do not apply either GPU override blindly.

## Existing Ollama on the developer host

The base stack can connect to a native host installation through
`host.docker.internal`. Set the ignored `.env` values:

```dotenv
VEPNA_AI_ENABLED=true
VEPNA_AI_PROVIDER=ollama
VEPNA_AI_MODEL=qwen2.5-coder:7b
VEPNA_AI_BASE_URL=http://host.docker.internal:11434
```

Never expose the native Ollama listener to an untrusted network.

## Dedicated AI server later

`infra/compose/ai-server.example.yml` is an intentionally small starting point
for a private AI host. `VEPNA_AI_BIND_ADDRESS` is mandatory so an operator must
choose loopback or an explicit private LAN/VPN address. The production API then
uses an internal DNS name or private IP. Prefer TLS or a private tunnel;
plaintext private-IP HTTP requires the explicit
`VEPNA_AI_ALLOW_INSECURE_PRIVATE_NETWORK=true` acknowledgement.

The API rejects credentials embedded in provider URLs, unsafe URL shapes,
link-local/metadata-style IPs, multicast/unspecified IPs, public plaintext
Ollama endpoints, and fake inference when enabled in production. Network policy
must additionally restrict API egress to the designated AI host.

## Persistence and privacy

`ai_conversations`, `ai_messages` and `ai_usage` were introduced by migration
`0005_ai_tutor`. Messages and usage are append-only for the runtime DB role.
Prompts, model output, tokens, cookies and database credentials are not written
to application logs. Usage records contain identifiers, provider/model,
token counts, latency and a safe failure code.

Retention/export/deletion policy for AI conversations still needs legal and
product decisions before a school pilot. Conversations must be treated as
student data, not disposable telemetry.

## Degradation behavior

Non-AI learning remains available when Ollama is disabled, offline, slow, or
missing the selected model. The tutor UI provides a clear status and retry path.
Production quota enforcement fails closed when Redis is unavailable; local
development uses a bounded in-process fallback that is explicitly not suitable
for multi-instance deployment.

## Next AI milestones

1. Czech tutor quality evaluation set and model benchmark.
2. Teacher policy for hint ladders and solution reveal.
3. Post-generation safety scanning and security-event workflow.
4. RAG ingestion with malware-safe file handling and permission-filtered retrieval.
5. Redis Streams worker queue only when pilot concurrency proves it necessary.
6. Conversation retention, export/deletion and school-level governance.

Do not add tools, arbitrary URL retrieval or browser-to-model connections to
the tutor. Those would materially change the threat model.
