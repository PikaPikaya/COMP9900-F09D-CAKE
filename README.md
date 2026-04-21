# Email Agent

EmailAi-agent is an AI-powered email assistant backend built on ConnectOnion. Following is structured for software quality assessment with reproducible deployment, explicit test paths, and audit-friendly runtime evidence.

## Table of Contents

1. [Project Summary](#1-project-summary)
2. [Assessment-Oriented Scope and Contribution](#2-assessment-oriented-scope-and-contribution)
3. [System Architecture](#3-system-architecture)
4. [Feature Coverage Matrix (Requirement -> Implementation -> Evidence)](#4-feature-coverage-matrix-requirement---implementation---evidence)
5. [Quick Start for Assessors](#5-quick-start-for-assessors)
6. [Testing Strategy and Evidence](#6-testing-strategy-and-evidence)
7. [Docker and Reproducibility](#7-docker-and-reproducibility)
8. [Verification Checklist](#8-verification-checklist)
9. [Known Limitations and Risk Controls](#9-known-limitations-and-risk-controls)
10. [Documentation Index](#10-documentation-index)

## 1. Project Summary

This project delivers an AI-powered email assistant backend with Gmail-first support for inbox automation, scheduling analysis, and communication intelligence.

The implementation focuses on backend orchestration and automation. The client-facing frontend is provided externally.

### What the system does

- synchronizes Gmail inbox and contacts into local runtime datasets
- detects urgent emails and extracts actionable signals
- detects schedule conflicts by comparing email-derived events with Google Calendar events
- generates summary outputs (for example weekly and meeting-related views)
- classifies spam/newsletter emails
- extracts writing style signals for response consistency
- supports optional Telegram notifications

### Current support scope

- **Gmail:** fully supported and used as the primary assessed workflow
- **Outlook:** partially supported (subject to current ConnectOnion capability constraints)

For full deployment and environment details, see `9900-F09D-CAKE_Installation_Manual.pdf`.

## 2. Assessment-Oriented Scope and Contribution

This section maps delivered work to software-quality assessment expectations.

### 2.1 Scope of this repository

This repository implements the backend agent system and related automation workflows, including:

- agent orchestration (`agent.py`)
- tools and plugins (`tools/`, `plugins/`)
- cron workflows (`cron/`)
- runtime artifacts (`data/`)
- Docker assets (`Dockerfile`, `docker-compose.yml`)
- backend tests (`tests/`)

### 2.2 Team-owned implementation contribution

- Gmail-first intelligent email operations
- automated sync and analysis pipelines
- schedule conflict detection with configurable buffer thresholds
- extensible tool/plugin architecture
- separated non-real-API and real-API testing paths
- containerized runtime for reproducible assessment

### 2.3 Assessment alignment summary

- **Completeness:** core backend goals are implemented and operational in containerized runtime
- **Technical quality:** modular architecture with explicit responsibility boundaries
- **Code style and testing:** structured Python code with pytest and tox-based validation paths
- **User experience (backend context):** stable runtime behavior, clear outputs, and assessor-friendly verification flow

## 3. System Architecture

The system follows a modular, tool-driven backend architecture centered on ConnectOnion.

![矢量图描述](./assets/SystemArchitecture.svg)

![矢量图描述](./assets/detailed.svg)

### 3.1 Architectural style

- **Agent orchestration layer** (`agent.py`): provider selection, startup behavior, tool/plugin composition
- **Tool layer** (`tools/`): operational backend capabilities
- **Plugin layer** (`plugins/`): cross-cutting behavior and interaction controls
- **Background workflow layer** (`cron/`): batch sync and analysis tasks
- **Data layer** (`data/`): runtime evidence and memory artifacts

### 3.2 Runtime data flow (Gmail-first path)

1. Runtime loads environment-based provider/auth configuration.
2. External client sends user intent to the backend agent.
3. Agent routes work to tools/plugins.
4. Cron scripts execute sync/detection workflows when triggered.
5. Outputs are persisted to `data/` artifacts and returned to client channels.

### 3.3 Persistence artifacts (assessment evidence)

- `data/emails.csv`
- `data/contacts.csv`
- `data/memory.md`
- `data/meetings.md`
- `data/spam_newsletters.md`

## 4. Feature Coverage Matrix (Requirement -> Implementation -> Evidence)

| Requirement / Goal              | Implementation (Current Repo)                                 | Evidence / Verification                                                                                                                 |
| ------------------------------- | ------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------- |
| Gmail inbox synchronization     | `cron/sync_gmail_inbox.py`, `tools/sync_inbox.py`             | `docker exec email-agent python cron/sync_gmail_inbox.py --days-back 1`; verify `data/emails.csv` and `data/contacts.csv`               |
| CRM-style memory updates        | startup/analysis paths in `agent.py` and memory workflows     | verify updates in `data/memory.md`                                                                                                      |
| Urgency detection workflow      | urgency scripts and urgency report tooling                    | run urgency flow and verify outputs/logs                                                                                                |
| Schedule conflict detection     | `cron/detect_schedule_conflicts.py` with buffer configuration | `docker exec email-agent python cron/detect_schedule_conflicts.py --dry-run`; verify workflow/logs and `data/meetings.md` (non-dry run) |
| Spam/newsletter classification  | spam detection path in sync workflow                          | verify `data/spam_newsletters.md`                                                                                                       |
| Writing-style extraction        | writing-style plugin/tool and cron paths                      | verify style-related outputs and retrieval behavior                                                                                     |
| Optional Telegram notifications | `tools/telegram_bot.py` and notifier calls in workflows       | configure Telegram env vars and verify send result/logs                                                                                 |
| Dockerized reproducibility      | `Dockerfile`, `docker-compose.yml`                            | `docker compose up -d`, `docker compose ps`, stable logs                                                                                |
| Non-real-API baseline testing   | pytest default subset                                         | `pytest tests/ -m "not real_api"`                                                                                                       |
| Real-API validation path        | `@pytest.mark.real_api` tests                                 | `pytest tests/ -m real_api` with valid credentials                                                                                      |

## 5. Quick Start for Assessors

For complete setup instructions, use `9900-F09D-CAKE_Installation_Manual.pdf`. This section provides a minimal assessor path.

### 5.1 Minimal setup

```bash
pip install -r requirements.txt
pip install -U connectonion
pip install pytest pytest-cov python-dotenv
```

Authenticate and prepare env:

```bash
co auth
co auth google
cp .env.example .env
# fill .env with authenticated values
```

### 5.2 Start runtime

```bash
docker compose up -d
docker compose ps
docker logs -f email-agent
```

### 5.3 Valid access check (either path)

- **Primary:** OO-Chat at `https://chat.openonion.ai/`, connecting with the `0x` agent address
- **Alternative:** `http://localhost:8000/docs#/`

Note: `http://localhost:8000` alone is only a service endpoint and not a functional validation page.

### 5.4 Baseline verification commands

```bash
pytest tests/ -m "not real_api"
```

Optional real-API path:

```bash
pytest tests/ -m real_api
```

## 6. Testing Strategy and Evidence

### 6.1 Test paths

- **Path A (default):** non-real-API tests for deterministic baseline verification
- **Path B (optional):** real-API tests for live external integration validation

### 6.2 Command matrix

| Scenario                      | Command                                           | Expected Outcome                                    |
| ----------------------------- | ------------------------------------------------- | --------------------------------------------------- |
| Baseline backend verification | `pytest tests/ -m "not real_api"`                 | core backend tests pass without live API dependency |
| Live integration verification | `pytest tests/ -m real_api`                       | real-API tests execute with valid credentials       |
| Coverage evidence             | `pytest --cov=. --cov-report=term-missing tests/` | line-level coverage summary                         |
| Tox baseline                  | `tox`                                             | runs default non-real-API workflow                  |
| Tox real-API                  | `tox -e real_api`                                 | executes real-API subset with valid credentials     |

### 6.3 Real-API preconditions

- complete `co auth`
- complete `co auth google`
- ensure required `.env` credentials are valid

Telegram settings are optional unless notification-specific validation is included.

## 7. Docker and Reproducibility

### 7.1 Runtime modes

- **Primary:** Docker Compose using configured runtime image
- **Secondary:** local source build from `Dockerfile`

### 7.2 Compose baseline

```bash
docker compose up -d
docker compose ps
docker logs -f email-agent
```

Current compose profile includes service/image/env/volume configuration for reproducible assessment runs.

### 7.3 Local rebuild path

```bash
docker build -t email-agent-local:latest .
docker run -d --name email-agent-local --env-file ./.env -p 8000:8000 email-agent-local:latest
```

## 8. Verification Checklist

- [ ] dependencies installed
- [ ] `co auth` and `co auth google` completed
- [ ] `.env` created from `.env.example` and populated
- [ ] container started successfully (`docker compose up -d`)
- [ ] runtime healthy (`docker compose ps`, `docker logs -f email-agent`)
- [ ] at least one valid access path works:
  - OO-Chat (`https://chat.openonion.ai/`) with `0x` agent address, or
  - `http://localhost:8000/docs#/`
- [ ] non-real-API baseline tests pass
- [ ] optional real-API tests pass (if credentials provided)
- [ ] at least one workflow executed and `data/` artifacts updated

## 9. Known Limitations and Risk Controls

### 9.1 Known limitations

- Outlook support is partial; Gmail is the primary validated path
- real-API behavior depends on external service availability and credential validity
- frontend rendering is out of repository scope

### 9.2 Risk controls

- split test paths (deterministic baseline vs live API)
- environment-driven secret handling via `.env`
- containerized runtime for reproducibility
- artifact-based operational traceability in `data/`

## 10. Documentation Index

- `README.md`: project scope, architecture, feature coverage, verification strategy
- `9900-F09D-CAKE_Installation_Manual.pdf`: detailed install, runtime, env, access, and troubleshooting guidance
- `.env.example`: environment template (no secrets)
- `pytest.ini` / `tox.ini`: test configuration and scenario execution paths
- `tests/`: backend verification suite

Suggested assessor flow:

1. read `README.md`
2. follow `9900-F09D-CAKE_Installation_Manual.pdf`
3. run non-real-API tests (and optional real-API)
4. verify runtime artifacts under `data/`
