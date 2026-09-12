# Local development and product demo

This is the supported path for demonstrating Vepna as a real multi-tenant
application. The browser talks to FastAPI, workflow data is persisted in
PostgreSQL, the API uses the RLS-bound `vepna_app` role, and login throttling
uses Redis. Docker services bind only to `127.0.0.1`.

## Prerequisites

- Docker Desktop with Compose v2
- Node.js 20 or newer for checks outside the web container
- Python 3.12 for API checks outside the API container

Docker Desktop must report a running engine before continuing.

## One-time configuration

From the repository root in PowerShell:

```powershell
Copy-Item .env.example .env
```

Edit the ignored `.env`, replace every database password placeholder with a
different local value, and choose one 12+ character demonstration password.
The PostgreSQL bootstrap password and the Alembic migration-owner password
must remain distinct; neither is exposed to the API container:

```dotenv
VEPNA_DEV_SEED_PASSWORD=choose-a-local-password-of-your-own
VEPNA_E2E_DEMO_PASSWORD=choose-a-local-password-of-your-own
VEPNA_MFA_ENCRYPTION_KEY=generate-a-fernet-key-for-this-checkout
```

Generate the MFA encryption key once and keep it only in the ignored `.env`:

```powershell
Set-Location apps/api
.venv\Scripts\python.exe -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Changing this key makes existing encrypted platform-TOTP factors unreadable.

These are local credentials only. Never reuse or deploy them.
The provided Redis URL uses `127.0.0.1` intentionally: on Windows, resolving
`localhost` through IPv6 can exceed the API's bounded connection timeout even
though Docker publishes Redis correctly on the IPv4 loopback interface.

## Start, migrate and seed

```powershell
docker compose --env-file .env -f infra/compose/dev.yml config --quiet
docker compose --env-file .env -f infra/compose/dev.yml up --build -d
docker compose --env-file .env -f infra/compose/dev.yml ps
$env:VEPNA_DEV_SEED_PASSWORD = (Get-Content .env | Where-Object { $_ -like 'VEPNA_DEV_SEED_PASSWORD=*' }).Split('=', 2)[1]
docker compose --env-file .env -f infra/compose/dev.yml run --rm -e VEPNA_ENVIRONMENT=dev -e VEPNA_DEV_SEED_PASSWORD migrate python scripts/seed_dev.py
```

The migration service must complete successfully, then PostgreSQL, Redis,
Mailpit, API and web should report healthy. Verify directly:

```powershell
Invoke-RestMethod http://localhost:8000/healthz
Invoke-RestMethod http://localhost:8000/readyz
Invoke-WebRequest http://localhost:3000 -UseBasicParsing
```

Development transactional email is captured by Mailpit at
[http://localhost:8025](http://localhost:8025). Mailpit is loopback-only and
must never be treated as a production email provider.

Open [http://localhost:3000/login](http://localhost:3000/login) and use school
identifier `vepna-demo` with the password chosen above:

| Role | Local fictional identity |
|---|---|
| School admin | `admin@demo.vepna.local` |
| Teacher | `teacher@demo.vepna.local` |
| Student | `student@demo.vepna.local` |

For local Operations HQ testing, the seeded school-admin identity also has
an **independent** development-only `platform_operators` grant. After login,
leave the school identifier blank and open
[http://localhost:3000/platform](http://localhost:3000/platform). The school
role itself does not grant access. The development seed authorizes only the
first passkey bootstrap and never bypasses password, TOTP, WebAuthn or CSRF.
See `docs/OPERATIONS-HQ.md` for the two-door model, production bootstrap,
trusted-credential lifecycle, recovery boundary and optional explicitly
labeled development access.

The seed creates **Vepna Demo Gymnázium**, class **1.A**, three fictional
students, a teacher, a Python course, two lessons, two published assignments
and one already reviewed example submission.

The school-admin member area is available at `/admin`; personal profile,
password and session management is at `/settings`. Invitations, activation and
password-reset messages are sent to local Mailpit. See
`docs/ADMIN-MEMBER-LIFECYCLE.md` and
`docs/TRANSACTIONAL-EMAIL-AND-RECOVERY.md`.

## Optional local AI Tutor

The base stack keeps AI disabled so normal development never depends on a model
download. To add an isolated Ollama container, use the supplied override and
then explicitly pull the selected model:

```powershell
docker compose --env-file .env -f infra/compose/dev.yml -f infra/compose/ai.yml up --build -d
docker compose --env-file .env -f infra/compose/dev.yml -f infra/compose/ai.yml exec ollama ollama pull qwen2.5-coder:7b
```

For supported NVIDIA hosts append `-f infra/compose/ai.nvidia.yml`; for AMD
ROCm on Linux append `-f infra/compose/ai.amd.yml`. These profiles do not
install host drivers. Ollama is not published to the host by `ai.yml`; the API
is its only network client. See `docs/AI-AND-RAG.md` for native-host and future
dedicated-server configuration.

## Real database and RLS checks

The integration suite needs both URLs from `.env`: the owner URL for isolated
fixture setup and the runtime URL for the actual assertions.

```powershell
Set-Location apps/api
$env:MIGRATE_DATABASE_URL = (Get-Content ..\..\.env | Where-Object { $_ -like 'MIGRATE_DATABASE_URL=*' }).Split('=', 2)[1]
$env:VEPNA_TEST_DATABASE_URL = (Get-Content ..\..\.env | Where-Object { $_ -like 'VEPNA_TEST_DATABASE_URL=*' }).Split('=', 2)[1]
$env:VEPNA_DEV_SEED_PASSWORD = (Get-Content ..\..\.env | Where-Object { $_ -like 'VEPNA_DEV_SEED_PASSWORD=*' }).Split('=', 2)[1]
.venv\Scripts\python.exe -m pytest -m integration -v
```

These tests query the database as `vepna_app`, verify all tenant tables
including sessions, audit logs, notifications and AI Tutor records, guess
cross-tenant IDs and attempt a cross-tenant mutation. The explicit seed
password keeps the deterministic demo identities usable by the browser suite
after the API integration flow re-seeds them. Mocks are not a substitute for
this gate.

## Browser E2E

Keep the seeded Compose stack running. Install Chromium once and run:

```powershell
Set-Location apps/web
npm ci
npm run test:e2e:install
$env:VEPNA_E2E_DEMO_PASSWORD = (Get-Content ..\..\.env | Where-Object { $_ -like 'VEPNA_E2E_DEMO_PASSWORD=*' }).Split('=', 2)[1]
npm run test:e2e
```

The suite performs the full admin → teacher → student → teacher review flow,
the Mailpit-backed invitation and password-recovery flows, platform MFA, and
uses Chromium's virtual WebAuthn authenticator for the real Operations HQ
two-door flow, and checks wrong-password, CSRF, HttpOnly cookie, role-escalation, guessed-object,
logout and revoked-session boundaries without arbitrary sleeps.

The Operations HQ scenario consumes the one-time demo bootstrap and revokes its
virtual passkey. Run it against a clean disposable seeded database. Do not use
it against an operator account or database you intend to preserve.

## Local quality gates

```powershell
Set-Location apps/api
.venv\Scripts\python.exe -m ruff check src tests alembic scripts
.venv\Scripts\python.exe -m ruff format --check src tests scripts
.venv\Scripts\python.exe -m mypy src
.venv\Scripts\python.exe -m pytest

Set-Location ..\web
npm ci
npm run lint
npm run typecheck
npm test
npm run build
npm audit
```

## Stop

```powershell
docker compose --env-file .env -f infra/compose/dev.yml down
```

Named PostgreSQL and Redis volumes deliberately persist data. Use `down -v`
only when you explicitly intend to delete the local demo database.
