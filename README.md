# Horus AI

[![CI](https://github.com/Horus-EIP/horus/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Horus-EIP/horus/actions/workflows/ci.yml)
[![Python 3.11](https://img.shields.io/badge/python-3.11-blue.svg)](https://www.python.org/)
[![License: Proprietary](https://img.shields.io/badge/license-proprietary-red.svg)](LICENSE)

Horus answers questions about your organisation's documents. It runs on your own machine in Docker: specialised AI agents search the documents you give it and answer from them, citing the documents they used. An installer picks a setup that fits your hardware, from an NVIDIA GPU down to a CPU-only machine.

What Horus is not:

- **Not a cloud service.** Nothing is hosted for you. Horus runs on your machine and your documents stay there. The install downloads the container images and the language model once.
- **Not a general chatbot.** It is built to answer from the documents you give it.
- **Not open source.** Horus is proprietary. Using it needs a signed agreement; only its benchmark and evaluation kit is open source (see [License](#license)).
- **Not finished.** Horus is a beta for invited testers. Its version is in `VERSION`.

## Start here

| Your situation | Choose |
|---|---|
| You received the beta ZIP | [Install from the ZIP](docs/beta-testers.md#install-from-the-beta-zip): prebuilt images and registry credentials. |
| You cloned the repository | [Install from a clone](docs/beta-testers.md#install-from-a-git-clone): build the checked-out code. |
| You want to evaluate real answers | Choose **real AI**; the installer selects the GPU or CPU profile. |
| You only want to explore or have a smaller machine | [Install with mock AI](docs/beta-testers.md#choose-mock-mode): lighter, but answers and search are simulated. |
| Horus is installed and you want mock AI | [Switch to mock AI](docs/beta-testers.md#switch-an-existing-installation-to-mock). |

[Check requirements and install](docs/beta-testers.md) ·
[Ask your first question](docs/beta-testers.md#3-your-first-question) ·
[Choose settings](docs/beta-testers.md#5-choose-your-settings) ·
[Get help](docs/beta-testers.md#troubleshooting)

No licence file is needed: 0.1.2 runs with the built-in **Development
licence** by default (Admin → License shows "Development / demo mode, not for
production") and nothing is locked. Real enforcement is the explicit
`HORUS_LICENSE_MODE=production` setting; see
[Licensing](docs/eip/licensing-development.md#runtime-configuration).

## Requirements

For most people: install and open [Docker Desktop](https://www.docker.com/products/docker-desktop/)
and [Python 3.11 or newer](https://www.python.org/downloads/), and keep an
internet connection available for installation. Docker is the application
that runs Horus on your computer. On Windows, select **Add python.exe to PATH**
when installing Python.

| What you want | Space and memory |
|---|---|
| Real AI answers | 150 GB free disk on CPU (125 GB with NVIDIA GPU); without a usable NVIDIA GPU, at least 13.5 GiB of memory available to Docker. |
| Try the interface with simulated answers | 12 GiB free disk for the ZIP or 23 GiB for a source build, and at least 3.0 GiB memory available to Docker. |

The installer checks your machine. See the [beta guide](docs/beta-testers.md#1-before-you-start)
for prerequisites and what to do if it cannot proceed.

<details>
<summary>Detailed hardware requirements (optional)</summary>

| | |
|---|---|
| Docker | Docker Desktop or Docker Engine, running, with **Docker Compose 2.33.0 or newer** (`docker compose version`). The installer stops on an older Compose. |
| Python | 3.11 or newer, only to run the installer. |
| Free disk | **150 GB** for CPU or **125 GB** with an NVIDIA GPU. The installer checks the requirement for the selected profile and stops below it. It settles to about 130 GB (CPU) or 110 GB (GPU) after the install. These figures were measured when the images were built on a tester's machine; the download of the prebuilt images has not been measured yet. On 26/11/2026 a tester's `gpu-8g` install from the 0.1.2 ZIP used about 60 GB once finished (`docker system df`: 56.3 GB of images, 3.5 GB of volumes), so the 110 GB figure is high; it stays until more installs are measured ([reproducibility test, run 2](docs/eip/reproducibility-test.md#6-run-2-the-atp-v8-peer-testers-23-to-29112026)). |
| With an NVIDIA GPU | Docker must be able to use the card (NVIDIA Container Toolkit; on Windows, WSL 2 and the NVIDIA driver). An RTX 20-series card or newer (compute capability 7.5 or more): the vLLM image has no kernels for older cards, such as the GTX 10-series, so the installer runs them on the CPU. At least 6.0 GiB of VRAM. The installer picks `gpu-8g` from 6.0 to under 10.0 GiB, `gpu-16g` from 10.0 to under 17.0, `gpu-24g` from 17.0 to under 25.0, and `gpu-large` from 25.0. Only `gpu-8g` has been measured. AMD and Intel GPUs, and every Mac, run on the CPU. |
| Without a usable NVIDIA GPU | Memory Docker can use: **15.0 GiB** or more for `cpu-standard`, **13.5 to under 15.0 GiB** for `cpu-lean`. Under 13.5 GiB the installer stops before any large download and says what to change. On Windows Docker gets half of the RAM unless WSL is given more, so in practice that takes a 24 GB machine. These are the planning figures of [ADR-006](docs/adr/ADR-006-low-ram-machines.md), kept until the run on the 16 GB reference machine. A first run on a development laptop gives 10.5 GiB for `cpu-standard` by the ADR's rule. |
| Mock AI mode | No GPU and no model download: **3.0 GiB** of memory for Docker and **12 GiB** of free disk (23 GiB with `--build-from-source`). The answers and the search are simulated, so it is for demos and tests ([Mock AI mode](#mock-ai-mode-horus-without-any-ai-model)). |
| Time | Two testers installed with `gpu-8g` from the ZIP, which builds Horus's images and pulls the model server's: 30 minutes (0.1.2, 26/11/2026) and 40 minutes (0.1.3, 27/11/2026), from the start of the installer to "Horus is running." An older first install that built everything took 1.5 to 2 hours. A CPU install has not been timed: it also downloads the language model. |

The prebuilt images are built for x86-64 only. On Apple Silicon Docker runs them through emulation.

</details>

## Install

### Where are the files?

Paths below are relative to the **extracted ZIP folder** or the **repository
root** (the `horus` folder created by `git clone`, containing `installer/`
and `src/`). In a terminal, open that folder before running its commands.

| What | Beta ZIP, after extraction | Git clone |
|---|---|---|
| Start the installer | `START-HERE-Windows.bat`, `START-HERE-macOS.command` or `START-HERE-Linux.sh` in the extracted folder | [`installer/horus_install.py`](installer/horus_install.py), run from the repository root using the commands below |
| Beta guide | `docs/beta-testers.md` | [`docs/beta-testers.md`](docs/beta-testers.md) |
| Registry credentials | None: the ZIP builds Horus's containers from source by default | Create `registry-token.txt` in the repository root **only if using prebuilt images**; a source build does not need it |
| Configuration example | `horus/src/infra/.env.example` | [`src/infra/.env.example`](src/infra/.env.example) |
| Active configuration | `horus/src/infra/.env` | `src/infra/.env` |
| Example documents | `horus/demo_assets/` | [`demo_assets/`](demo_assets/) |
| Install log and hardware report | `install-log.txt` and `horus-profile.json` in the extracted folder | `install-log.txt` and `horus-profile.json` in the repository root |

The installer creates `.env` during installation; `.env.example` describes
the available settings. You do not need to edit either for a normal install.
Files starting with a dot may be hidden in your file browser. The log and
hardware report are generated during installation and may be absent if it
stops early. A hardware report left by an earlier attempt does not describe
the current failure. Keep `.env` and `registry-token.txt` private: they contain
credentials. For configuration changes, see
[Choose your settings](docs/beta-testers.md#5-choose-your-settings).

### Testers: the beta bundle

You need the Horus-Beta ZIP; no access token and no licence file. For the
complete step-by-step path, including your first question, see the
[beta tester guide](docs/beta-testers.md), also included in the ZIP.

1. Extract the whole ZIP into a folder.
2. Run the START-HERE file for your system:
   - Windows: double-click `START-HERE-Windows.bat`
   - macOS: right-click `START-HERE-macOS.command` and choose Open
   - Linux: `bash START-HERE-Linux.sh`

The START-HERE files run `installer/horus_install.py`. It checks Docker, Compose, the disk, the network and the ports, picks a profile for your hardware, asks which folder Horus may read (read-only), builds Horus's images from the source in the ZIP (the ZIP's default, `HORUS_BUILD_FROM_SOURCE=1`; set it to `0` to download the prebuilt images instead, which needs a registry token), downloads the model, and starts everything. Mounting a folder does not automatically add its documents; upload them in Knowledge-Store to get started. Local access needs no certificate; configure a trusted TLS certificate first only if you want LAN access (see [Getting started](docs/getting-started.md#local-and-lan-access)). When it finishes, open http://localhost:3000 and sign in with the user name and password it prints.

- To stop, restart, or remove Horus, use the [complete commands for your system](docs/beta-testers.md#start-stop-switch-mode-or-uninstall). Uninstalling deletes the documents added to Horus.
- If something goes wrong, send us `install-log.txt` from the same folder. Also send `horus-profile.json` if it was generated during this attempt.

The short tester notes are `README-FIRST.txt` in the extracted ZIP folder;
in a clone, their source is [packaging/README-FIRST.txt](packaging/README-FIRST.txt).

#### Testers: install in mock AI mode only

Use this when the machine cannot run the models (no NVIDIA GPU and under 13.5 GiB of memory for Docker, as on most laptops), or when you only want to try Horus. Nothing is downloaded for a language model, and the answers and the search are simulated (see [Mock AI mode](#mock-ai-mode-horus-without-any-ai-model)).

What you need, from the same ZIP:

- Docker Desktop installed and running, with Docker Compose 2.33.0 or newer (`docker compose version`), able to use **3.0 GiB** of memory or more.
- Python 3.11 or newer, only to run the installer.
- About **23 GiB** of free disk (the ZIP builds the images; 12 GiB with prebuilt images), instead of 150 GB. The first run takes about 10 minutes.
- No access token and no licence file: the ZIP builds Horus's images, `llm-mock` among them, from its source, and the built-in Development licence is active.

Steps:

1. Extract the whole ZIP into a folder.
2. Run your START-HERE file with `--profile mock`, from a terminal, because a double-click cannot pass an option:
   - Windows (Command Prompt, in the folder): `START-HERE-Windows.bat --profile mock`
   - Linux: `bash START-HERE-Linux.sh --profile mock`
   - macOS (Terminal, in the folder): `bash START-HERE-macOS.command --profile mock`
3. The installer prints `profile: mock`, a **MOCK AI MODE** warning, and then builds the images and starts Horus. No model is downloaded.
4. When it finishes, open http://localhost:3000 and sign in with the user name and password it prints. The web client shows a banner, and each answer a **Simulated** badge.

From a clone, run `py -3 installer/horus_install.py --build-from-source --profile mock` on Windows, or `python3 installer/horus_install.py --build-from-source --profile mock` on macOS/Linux, from the repository root.

Without `--profile mock`, an interactive install on a machine too small for the CPU profiles stops, or, when Docker can use at least 3.0 GiB, asks "Install Horus in mock AI mode instead?". `--non-interactive` never asks. To see the choice without installing anything, add `--dry-run`. To move to a real model later: `--ai local` (it checks memory and disk and downloads the model); `--ai status` says which mode is on.

On macOS:

- Open Docker Desktop first and wait until it says it is running. If it can use less than 3.0 GiB, raise the memory in Docker Desktop's settings, then run the installer again.
- A Mac with an Apple Silicon chip runs the prebuilt x86-64 images through emulation, which is slower and not tested yet. If the download or the start fails, add `--build-from-source` (23 GiB of free disk, and the build takes longer).
- Running the command in Terminal as above avoids the "developer cannot be verified" warning of a double-click. If macOS still blocks the file, right-click it and choose Open, then Open again.
- If something goes wrong, send us `install-log.txt` from the extracted folder. Also send `horus-profile.json` if it was generated during this attempt.

### Contributors: from the repository

Testers using a clone can follow the
[beta tester guide](docs/beta-testers.md#install-from-a-git-clone) for
platform-specific commands, mock mode, and first use.

Contributions need a signed Contributor Agreement first (see [Contributing](#contributing)).

Open a terminal in the folder where you want to keep Horus ([how to do this](docs/beta-testers.md#open-a-terminal-in-the-right-folder)).
Copy and run these commands one at a time; the first creates a `horus` folder
and the second opens it:

```bash
git clone https://github.com/Horus-EIP/horus.git
```

```bash
cd horus
```

With Docker running, copy the install command for your system:

| System | Command |
|---|---|
| Windows Command Prompt | `py -3 installer/horus_install.py --build-from-source` |
| macOS / Linux Terminal | `python3 installer/horus_install.py --build-from-source` |

The installer chooses the hardware settings, creates `src/infra/.env`, and
builds the images. For help opening the terminal and the next steps, use the
[clone instructions](docs/beta-testers.md#install-from-a-git-clone).

<details>
<summary>Manual Docker setup for developers (optional)</summary>

Or, on a machine with an NVIDIA GPU, with Docker Compose directly:

```bash
cd src/infra
./init-env.sh             # creates .env; no certificate is needed for localhost
docker compose up --build
```

Without a GPU the stack needs the CPU overlay ([`src/infra/docker-compose.cpu.yml`](src/infra/docker-compose.cpu.yml)) and the CPU settings in `src/infra/.env`: the model server URL `http://llm:8080/v1`, longer timeouts and a context size. The installer writes them; `python installer/horus_install.py --dry-run` prints them. The model file is listed in [`models/manifest.json`](models/manifest.json): the installer downloads it into `models/`, and without the installer the one-shot `llm-model` service fetches it ([the CPU model server](docs/operations.md#the-cpu-model-server)). See also [docs/getting-started.md](docs/getting-started.md) and [docs/operations.md](docs/operations.md#local-deployment-with-docker).

</details>

### Mock AI mode: Horus without any AI model

Mock mode lets you explore Horus without downloading or running an AI model.
**Answers and search are simulated**, so do not use them to evaluate AI quality.
The web interface shows a mock-mode banner and marks answers **Simulated**.

Start Docker, then open a terminal in the **extracted ZIP folder** or, for a
clone, the **repository root** (the folder containing `installer/` and `src/`).
If you are unfamiliar with a terminal, follow
[these steps](docs/beta-testers.md#open-a-terminal-in-the-right-folder). Choose
the command for your system:

| Your copy | System | First install in mock mode | Switch an existing install to mock |
|---|---|---|---|
| ZIP | Windows Command Prompt | `START-HERE-Windows.bat --profile mock` | `START-HERE-Windows.bat --ai mock` |
| ZIP | macOS Terminal | `bash START-HERE-macOS.command --profile mock` | `bash START-HERE-macOS.command --ai mock` |
| ZIP | Linux | `bash START-HERE-Linux.sh --profile mock` | `bash START-HERE-Linux.sh --ai mock` |
| Git clone | Windows Command Prompt | `py -3 installer/horus_install.py --build-from-source --profile mock` | `py -3 installer/horus_install.py --ai mock` |
| Git clone | macOS / Linux | `python3 installer/horus_install.py --build-from-source --profile mock` | `python3 installer/horus_install.py --ai mock` |

For the first install, follow the prompts and the
[beta guide](docs/beta-testers.md#choose-mock-mode). Neither the ZIP nor a
clone needs registry credentials: both build from source. Mock requires
3.0 GiB memory for Docker and about 23 GiB free disk for a source build (12 GiB
with prebuilt images). No licence is needed: the built-in Development licence
is active.

When switching an existing installation, wait for the command to finish and
answer any confirmation prompt. Horus updates stored documents for search, but
does not recompute their analysis. For ready-to-copy commands to return to real
AI or check the current mode, see [everyday commands](docs/beta-testers.md#start-stop-switch-mode-or-uninstall).
Returning to real AI checks hardware and may download a model.

**Advanced configuration:** The installer manages the Compose files and
`COMPOSE_FILE` for you; you do not need to edit them to switch modes. The
active settings are in `horus/src/infra/.env` in the extracted ZIP or
`src/infra/.env` in a clone. The `.env.example` in the same folder documents
the options; editing it does not change an existing installation. These files
may be hidden by your file browser, and `.env` contains secrets.

Mock uses the `docker-compose.cpu.yml` and `docker-compose.mock.yml` files in
that same folder. It disables spaCy and, by default, monitoring. To enable
monitoring, set `HORUS_MONITORING=on` in the active `.env`, then use the
[Restart command for your system](docs/beta-testers.md#start-stop-switch-mode-or-uninstall).
For manual Compose setup and other settings, see [Mock AI mode](docs/mock-ai.md).

CI runs the whole stack this way on every push (`e2e-mock`). How it works and its settings: [docs/mock-ai.md](docs/mock-ai.md) and [ADR-008](docs/adr/ADR-008-mock-ai-mode.md).

## What it looks like

![Chat: a question about the Q4 2025 financial report, answered with the document it came from](docs/assets/readme/chat.png)

A question about the demo documents: the agents search them and answer, citing the documents they used.

![Knowledge store with the five demo documents](docs/assets/readme/knowledge-store.png)

The knowledge store. Each document added gets a category and a summary.

![Dashboard with the agents online and the task counts](docs/assets/readme/dashboard.png)

The dashboard: the agents online, their skills, and the tasks.

![One trace: the agent handing an answer back to MAS, with each database call](docs/assets/readme/admin-traces.png)

For admins, the logs, metrics and traces of the whole stack, inside the web client. Here, one trace across the agent and MAS: the agent handing back an answer, down to each database call.

Taken on 14/10/2026 with Horus 0.1.2, local mode, `cpu-standard` profile (Qwen3-4B-Instruct-2507, Q4_K_M), with the five documents in `demo_assets/`.

## Measured results

The 100-question test set (`tests/eval/testset.yaml`, version 1.0.0, over the five documents in `demo_assets/`), run on 2026-10-06 on a development laptop: AMD Ryzen AI 9 HX 370 (12 cores, AVX2), 64 GB of LPDDR5-7500, Docker Desktop on WSL 2 with 31 GiB. The GPU run used its NVIDIA GeForce RTX 4070 Laptop GPU (8 GB).

| Profile | Model server | Questions | Answers correct | Median time per answer |
|---|---|---:|---:|---:|
| `cpu-standard` | llama-server, Qwen3-4B-Instruct-2507 Q4_K_M | 100 | 93 | 18.2 s |
| `cpu-lean` | llama-server, same model, 4,096-token context, q8_0 KV cache | first 30 | 29 | 33.2 s |
| `gpu-8g` | vLLM, Qwen3-4B-Instruct-2507 AWQ | 100 | 96 | 2.97 s |

On the same first 30 questions `cpu-standard` got 28 right, with a median of 17.7 s. Answers are checked automatically; the two-reviewer check has not been done yet. This is not the 16 GB reference machine. The reports and how to run them: [benchmarks/README.md](benchmarks/README.md).

## Architecture

```mermaid
graph TB
    User([User]) -->|HTTP| Web[Web Client<br/>Next.js :3000]
    Web -->|REST / WebSocket| MAS[MAS Orchestrator<br/>FastAPI :8000]
    Web -->|REST| KS
    MAS -->|AMQP| RMQ[(RabbitMQ<br/>:5672)]
    RMQ -->|Task queue| Agent[Agent Service<br/>FastAPI :8001]
    Agent -->|REST| MAS
    Agent -->|REST| KS[Knowledge Store<br/>FastAPI :8080]
    KS --- Chroma[(ChromaDB)]
    MAS --- PG[(PostgreSQL<br/>:5432)]
    MAS --- Redis[(Valkey<br/>:6379)]
    MAS -->|OpenAI-compatible API| LLM[Model server<br/>vLLM on GPU, llama-server on CPU]
    Agent -->|OpenAI-compatible API| LLM
    MAS -.->|OTLP| Tempo[Tempo]
    Agent -.->|OTLP| Tempo
    KS -.->|OTLP| Tempo
    Tempo --- Admin[Web client<br/>/admin observability]
    Prometheus[Prometheus] --- Admin
    Loki[Loki] --- Admin
```

## Technology stack

| Layer | Technologies |
|-------|-------------|
| Frontend | TypeScript, Next.js 16, React 19, Tailwind CSS 4, Mantine 8 |
| Backend | Python 3.11 in the service images (3.15 for the agent), FastAPI, SQLAlchemy 2, Alembic, Pydantic |
| Language model | Qwen3-4B-Instruct-2507: vLLM 0.23.0 (AWQ) on an NVIDIA GPU, llama.cpp llama-server b11382 (Q4_K_M GGUF) on the CPU |
| Retrieval | ChromaDB 1.5.2, FastEmbed 0.8.1 on ONNX Runtime (BAAI/bge-base-en-v1.5 in the knowledge store, all-MiniLM-L6-v2 for MAS routing), LangChain tools in the agent |
| Messaging | RabbitMQ 4.1 (pika) |
| Data | PostgreSQL, Valkey 9.1 (Redis protocol; the Compose service is still called `redis`) |
| Observability | Prometheus, Loki fed by Grafana Alloy, Tempo, OpenTelemetry (viewed in the web client's `/admin` pages) |
| Auth | JWT + bcrypt, OAuth2 password flow, four roles (admin, manager, user, system) |
| Install | Python installer (`installer/`), Tauri desktop app (`desktop/`) |
| Testing | pytest, Vitest, Locust ([TESTING.md](TESTING.md)) |
| CI/CD | GitHub Actions: service and installer tests on the images' Python (3.15.2 for agent and LLM mock, 3.14.10 for MAS and knowledge store, 3.11.17 for the installer), signed release images, desktop release |

## Repository structure

```
src/
  infra/                  Docker Compose files (GPU base, CPU and mock overlays), configs, .env.example
  services/
    mas/                  MAS orchestrator (FastAPI)
    agent/                AI agent service (FastAPI)
    knowledge-store/      Document store + vector search (FastAPI + ChromaDB)
    web-client/           Dashboard (Next.js)
    llm-mock/             Mock model server of mock AI mode (Python standard library)
installer/                Beta installer: hardware profiles, preflight, model download
packaging/                START-HERE scripts, README-FIRST.txt, release notes, bundle builder
desktop/                  Desktop app (Tauri) that starts and stops Horus
opensource/               The benchmark and evaluation kit (Apache-2.0), a copy of Horus-EIP/horus-bench-kit
models/                   Model manifest; the CPU model file lands here
benchmarks/               Measured results (JSON) and how to produce them
tests/                    pytest suites (MAS, agent, knowledge store, CI wiring) and the eval test set
scripts/                  Benchmarks, evaluation, load and resilience tests, integration checks
demo_assets/              The sample documents used by demos and the test set
docs/                     Project documentation (MkDocs site); adr/ holds the decision records
LICENSES/, NOTICES/       Licence texts and NOTICE files of the third-party components
.github/workflows/        CI, eval test set, release images, desktop release
```

## Service ports

| Service | URL | Notes |
|---------|-----|-------|
| Web Client | http://localhost:3000 | Dashboard, chat, knowledge store UI |
| LAN gateway | `https://<host-or-ip>:3443` | Optional; requires trusted TLS and explicit enablement |
| MAS API | http://localhost:8000 | Swagger at `/docs` |
| Agent | http://localhost:8001 | |
| Knowledge Store | http://localhost:8080 | Swagger at `/docs` (`root_path` is only for proxies) |
| vLLM | http://localhost:18000 | GPU profiles only (`VLLM_HOST_PORT`). The CPU model server publishes no port |
| RabbitMQ UI | http://localhost:15672 | `RABBITMQ_USER` / `RABBITMQ_PASSWORD` in `.env` |
| PostgreSQL, Valkey, RabbitMQ (AMQP) | 5432, 6379, 5672 | `DB_PORT`, `REDIS_PORT`, `RABBITMQ_PORT` |
| Tempo (OTLP) | 4317 (gRPC), 4318 (HTTP) | |
| Observability | http://localhost:3000/admin/logs · /admin/metrics · /admin/traces | Admin role, in the web client |
| PgAdmin | http://localhost:5433 | Development tool, only with `docker compose --profile dev-tools up` |

By default, published ports bind to 127.0.0.1. Prometheus, Loki, Tempo's query port and the CPU model server are not published at all. The HTTP gateway on port 3000 remains local. For LAN access, configure `HORUS_WEB_BIND=0.0.0.0`, `HORUS_LAN_TLS=1`, and a trusted certificate and key; clients then use HTTPS on port 3443. Follow [Local and LAN access](docs/getting-started.md#local-and-lan-access) and do not expose Horus to the public Internet. From scripts, use `127.0.0.1` rather than `localhost`: on Windows a client that tries `::1` first waits about 2 s per connection before it falls back to 127.0.0.1.

## Running tests

```bash
# Python, from the repository root (each service has its own pytest.ini)
pytest -c tests/mas/pytest.ini tests/mas -m "not requires_stack"
pytest -c tests/agent/pytest.ini tests/agent
pytest -c tests/knowledge_store/pytest.ini tests/knowledge_store
# Or all three: ./scripts/test/run-all.sh

# Web client
cd src/services/web-client && npm test

# Load tests (need a running stack)
cd scripts/perf && locust -f load-locust.py
```

Tests that need a running stack are in [scripts/integration-checks/](scripts/integration-checks/README.md). Every CI run posts a per-service coverage table to its Workflow Summary. A MAS, agent or knowledge-store test job that fails also uploads its coverage and junit reports, the HTML report included, as an artifact kept 3 days (`coverage-mas`, `coverage-agent`, `coverage-knowledge-store`); a green run uploads none.

## Test coverage

As CI measured it on 13/10/2026, in run #274 on `Sprint#1_September2026_Tek5` (commit `047fd47`):

| Suite | Lines | Lines and branches | Tests | CI gate |
|---|---:|---:|---|---:|
| MAS | 93.8 % | 92.69 % | 1691 passed, 2 skipped | 85 % |
| Agent | 94.8 % | 94.06 % | 811 passed, 2 skipped | 90 % |
| Knowledge store | 92.1 % | 90.72 % | 375 passed | 85 % |
| Installer | 79.3 % | 77.00 % | 779 passed, 9 skipped | none |
| LLM mock | 98.0 % | 97.40 % | 164 passed | 90 % |

Each CI run prints both figures in the summaries of its test jobs and gathers them in one table (job `coverage-summary`). Lines is the share of lines covered. Lines and branches counts both together (`--cov-branch`, see [TESTING.md](TESTING.md#coverage)): it is the figure a gate compares with its minimum, the same as the job log's `Total coverage`, and usually the lower of the two. The installer's tests have no gate.

## Documentation

Full documentation lives under [`docs/`](docs/) and is published as a browsable site with MkDocs.

| Topic | Link |
|-------|------|
| Beta testing (ZIP or Git clone, first use, tasks and troubleshooting) | [docs/beta-testers.md](docs/beta-testers.md) |
| Getting started (onboarding, config, troubleshooting) | [docs/getting-started.md](docs/getting-started.md) |
| Architecture (overview, services, data model) | [docs/architecture.md](docs/architecture.md) |
| API reference (MAS, Knowledge Store, WebSocket) | [docs/api-reference.md](docs/api-reference.md) |
| Operations (deployment, hardware profiles, monitoring, secrets) | [docs/operations.md](docs/operations.md) |
| Mock AI mode (Horus without a language model) | [docs/mock-ai.md](docs/mock-ai.md) |
| Security and compliance (RBAC, audit, data, telemetry) | [docs/security.md](docs/security.md) |
| How to contribute | [CONTRIBUTING.md](CONTRIBUTING.md) |
| CI and branches (branch model, sync to the Epitech repository, CI jobs) | [docs/ci-and-branches.md](docs/ci-and-branches.md) |
| Code style | [docs/contributing.md](docs/contributing.md) |
| Test strategy | [TESTING.md](TESTING.md) |
| Versions and releases | [VERSIONING.md](VERSIONING.md) |
| Benchmarks | [benchmarks/README.md](benchmarks/README.md) |
| Demo (script, cheatsheet) | [docs/demo.md](docs/demo.md) |
| Changelog | [CHANGELOG.md](CHANGELOG.md) |
| Beta test plan | `beta_test_plan.md`, in the team's private repository |
| Decision records | [docs/adr/](docs/adr/) |
| EIP deliverables (start here for the jury) | [docs/eip/README.md](docs/eip/README.md) |

To build the site and the API references (pdoc, TypeDoc) into HTML:

```bash
pip install mkdocs mkdocs-material mkdocs-mermaid2-plugin pdoc
cd src/services/web-client && npm install --save-dev typedoc && cd -
./scripts/docs.sh            # or ./scripts/docs.sh --serve for live reload
```

## Contributing

All work starts as a GitHub issue, and contributions need a signed Horus Contributor Agreement. [CONTRIBUTING.md](CONTRIBUTING.md) says how to get one and how to send a change: branches, commits, pull requests and tests.

## License

Horus is **closed-source, proprietary software** (all rights reserved). Having access to this repository or to a Horus build gives no right to use, copy or distribute it: every use requires a signed agreement with the licensors (commercial licence, evaluation licence or contributor agreement).

- Terms: [LICENSE](LICENSE) (Horus Proprietary Software Licence v2.1, 08/10/2026)
- Why Horus is closed source: [ADR-004](docs/adr/ADR-004-closed-source-licence.md)
- `opensource/horus-bench-kit/`, our benchmark and evaluation kit, is under the Apache License 2.0, unlike the rest of the repository: section 1 of [LICENSE](LICENSE) leaves it out ([ADR-007](docs/adr/ADR-007-open-source-benchmark-kit.md)).
- Third-party components keep their own licences: [THIRD_PARTY_NOTICES](THIRD_PARTY_NOTICES) lists them (generated by `scripts/licences/third_party_notices.py`), and the dependency licence inventory (in the team's private repository) reviews them. Their full licence texts are in [LICENSES/](LICENSES/) and the NOTICE files they ship in [NOTICES/](NOTICES/); the release ZIP and every Horus image (in `/usr/share/doc/horus/`) carry all three
- Contributions are accepted only under a signed Contributor Agreement ([LICENSE](LICENSE), section 9).

## Authors

- **Loup Marquez** -- loup.marquez@epitech.eu
- **Matheus Lopez** -- matheus.lopez@epitech.eu
- **Noah Gibelli** -- noah.gibelli@epitech.eu

What each of us built, and the external contributors: [CONTRIBUTORS.md](CONTRIBUTORS.md).
