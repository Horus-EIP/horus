# Reproducibility test by an outsider

**Objective:** Tek5 Objective 1, action 1.5. Someone outside Epitech installs Horus using only the README and the installer, and we record who, when, how long it took, what blocked them, and what we fixed.

**Backlog:** B-39. Blockers found here become GitHub issues.

---

## 1. Rules

- **Who:** a person who is not an Epitech student, mentor or staff member, and who has never installed Horus.
- **Before the test:** they sign the Horus Contributor Agreement and tick "Access only". Nobody gets the bundle, the code or a registry token before that.
- **What they get:** one of these, and nothing else (no call, no extra explanation):
  - the release ZIP (named after the version, for example `Horus-Beta-0.1.2.zip`), whose readme is `README-FIRST.txt`, plus a registry access token. The installer downloads Horus's prebuilt images from our private registry, so it needs the token, saved as `registry-token.txt` next to the START-HERE files;
  - or the repository, whose readme is `README.md`. Its installer, `installer/horus_install.py`, also downloads the prebuilt images and needs the same token, saved as `registry-token.txt` at the repository root, unless they run it with `--build-from-source`.
- **When we help:** only when they have been stuck for 15 minutes, or when they ask. Every time we help, it is written in the blockers table, with what we said.
- **Who watches:** one of us, on a call or next to them, with a timer. The tester talks through what they do.
- **Their machine:** any machine they have. We record what it is; the installer decides the profile. If the installer refuses the machine, that is a result too: write it down.

---

## 2. The test

| | |
|---|---|
| Tester (name or pseudonym) | |
| Background (developer? Docker before?) | |
| Date | |
| Observer | |
| Horus version (the `VERSION` file) and commit | |
| ZIP or repository | |
| Prebuilt images or `--build-from-source` | |

### Machine

| | |
|---|---|
| OS and version | |
| CPU | |
| RAM | |
| GPU and VRAM (or none) | |
| Free disk before the install | |
| Docker and Docker Compose versions | |
| Profile chosen by the installer (`profile:` line after "Checking your hardware") | |

### Steps and times

The tester does each step from the readme they were given. The observer writes the time each one starts and ends. The names in quotes are the headings the installer prints.

| # | Step | Start | End | Duration | Notes |
|---|---|---|---|---|---|
| 1 | Download and extract the ZIP, or clone the repository | | | | |
| 2 | Install the prerequisites the readme lists: Docker (Docker Desktop on Windows and macOS) with Docker Compose 2.33 or newer, and Python 3.11 or newer for the installer. Save the token as `registry-token.txt` | | | | |
| 3 | Start the installer (the START-HERE file for their system, or `python installer/horus_install.py`) and go through the checks, from "1/6  Python" to "Preflight passed." | | | | |
| 4 | Answer "What should Horus be allowed to read?", then wait through "Downloading container images" ("Building the images" with `--build-from-source`) and, on a CPU profile, "Downloading the language model" | | | | |
| 5 | First start: "Starting the stack", "Waiting for services to become healthy" (on a GPU profile the model downloads here) and "Verifying the installation", until the installer prints "Horus is running." | | | | |
| 6 | Open http://localhost:3000 (or the Horus app in the `app` folder of the ZIP) and sign in with the username the installer prints after "Sign in as" and the password it prints after "Password" (shown once) | | | | |
| 7 | Upload a document on the Knowledge Store page | | | | |
| 8 | Ask a question about it in Chat; the answer lists the document under "Sources" | | | | |
| 9 | Stop Horus and start it again: run the START-HERE file (or `installer/horus_install.py`) with `--stop`, then with `--start`, or use the Horus app | | | | |
| | **Total** | | | | |

The sign-in details come from `SUPER_USER_USERNAME` and `SUPER_USER_PASSWORD` in `src/infra/.env`, which the installer creates from `src/infra/.env.example`; it generates the password and prints it once, at the end, never in `install-log.txt`. On a CPU profile the installer warns at the end that answers take minutes, not seconds: time step 8 anyway.

### Blockers

| # | Step | What happened | How it was solved | Did we help? | Issue |
|---|---|---|---|---|---|
| | | | | | |

---

## 3. Result

- **Did they get a correct answer with its source without our help?**
- **Total time**, and the slowest step:
- **What we changed afterwards** (commit or issue for each blocker):
- **What the tester said** (two or three quotes, with their agreement):

---

## 4. After the test

1. Keep the tester's `install-log.txt` and `horus-profile.json` with this form. The installer writes both next to the START-HERE files, or at the repository root when it runs from a clone. They hold no passwords and no registry token.
2. Open one issue per blocker, labelled `bug` or `documentation`, and link it in the table.
3. Fix the readme or the installer where the tester got lost.
4. Add the tester to [CONTRIBUTORS.md](../../CONTRIBUTORS.md) if they agree to be credited.
5. Log the test as done in the backlog (B-39).

---

## 5. Run 1: a tester on macOS, seminar of 29/10/2026

This is the first run. It was not a full timed run of the form above: the tester got stuck at the download and stopped. What is known is written here; what was not recorded at the time says so.

### Who, when, where

| | |
|---|---|
| Tester (name or pseudonym) | An Epitech student in 5th year (not named) |
| Background (developer? Docker before?) | A developer, outside the Horus team. Whether he had used Docker before: not recorded |
| Date | 29/10/2026, at a seminar |
| Observer | not recorded; Loup Marquez-Luttringer gave him the copy of the repository |
| Contributor Agreement signed, "Access only" ticked | not recorded |
| ZIP or repository, and version | The repository, handed over as a ZIP of the repository folder (not the release ZIP). Exact commit: not recorded |
| Prebuilt images or `--build-from-source` | not recorded |

### Machine

| | |
|---|---|
| OS and version | macOS; version not recorded |
| CPU | Apple Silicon, M2 (MacBook Pro) |
| RAM | 16 GB |
| GPU | None usable by Docker (no Mac can run the NVIDIA profiles; every Mac runs on the CPU, see the readme) |
| Free disk before the install | not recorded |
| Docker and Docker Compose versions | not recorded |
| Profile chosen by the installer | not recorded |

### What happened

| | |
|---|---|
| Time | 30 minutes to 1 hour, then he stopped |
| Furthest step reached | The download (step 4 of the form: the container images and the language model). The tester did not get to step 5, the first start. At one point during the attempt the Mac crashed (see blocker 3). |
| Result | Not installed. No sign-in, no document, no answer. |

### Blockers

| # | Step | What happened | How it was solved | Did we help? | Issue |
|---|---|---|---|---|---|
| 1 | 4, the download | The tester installed on a Mac and got stuck downloading. The install they could use was the mock-only one (no AI model, small download), and that option was not ready yet. Without it, a Mac runs a CPU profile, which needs a language model download and 13.5 GiB of memory for Docker, and the installer stops on a machine under that. | The mock-only option is now in the release and the package: `--profile mock` (the `llm-mock` image is built and bundled; 3.0 GiB of memory, 12 GiB of disk, no model download). The readme did not say how to use it. | No | [#82](https://github.com/Horus-EIP/horus/issues/82) |
| 2 | Before step 3, the macOS start | The readme and the bundle only say "right-click, Open" for the START-HERE file, so there was no way to hand it the option `--profile mock`. | The readme now gives the macOS Terminal command, `bash START-HERE-macOS.command --profile mock`, with the prerequisites and the macOS notes. | No | [#82](https://github.com/Horus-EIP/horus/issues/82) |
| 3 | During the attempt | At one point the Mac crashed. | Not solved on the day. The likely cause is memory: without the mock-only option a Mac runs a CPU profile, which asks Docker for 13.5 GiB, close to all of a 16 GB machine. The mock-only option needs 3.0 GiB. Not proven: no log was kept. | No | [#82](https://github.com/Horus-EIP/horus/issues/82) |

### Result

- **Did they get a correct answer with its source without our help?** No. They did not get Horus running.
- **Total time**, and the slowest step: 30 minutes to 1 hour. The slowest step was the download, where they got stuck.
- **What we changed afterwards:** issue [#82](https://github.com/Horus-EIP/horus/issues/82): the "Testers: install in mock AI mode only" section of `README.md` (prerequisites, the command for Windows, Linux and macOS, macOS notes). The mock-only option itself (`--profile mock`, `docs/mock-ai.md`) was already in the release.
- **What the tester said** (two or three quotes, with their agreement): none recorded

### What is still open

- The new readme steps have **not been run on a Mac**: the commands were checked against the installer and the START-HERE scripts in the repository, not on macOS. A second run with the mock-only option, on a Mac, with the full timed form above, is still to do.
- The tester's `install-log.txt` and `horus-profile.json`, if they exist: not kept.
- Crediting the tester in [CONTRIBUTORS.md](../../CONTRIBUTORS.md) (step 4 of "After the test"): no; the tester is not named in CONTRIBUTORS.md.

---

## 6. Run 2: the ATP v8 peer testers, 23 to 29/11/2026

During the peer testing week of the acceptance test plan (ATP v8), four groups from other Epitech projects tested Horus. Their test TC-INFRA-001 is this test: install Horus from the downloaded ZIP, using only `README-FIRST.txt` and the "Start here" tab of the ATP, and reach the login screen. They wrote the start and end times, the profile, the disk used and what blocked them in their ATP file. This section is taken from those four files.

How this run differs from the rules in section 1:

- The testers are Epitech students, not people outside Epitech, but outside the Horus team, and none had installed Horus before.
- Nobody from the team watched: each group tested alone and wrote its own times. Whether anyone asked us for help is not recorded in the files.
- Steps 7 to 9 of the form were done in other ATP tests (upload, a question with its sources, stop and start), so they are reported from those.

The testers are named by their report number; their names are in the ATP files, kept outside this repository.

### Who, when, what

| Report | Date | Version | Machine | Profile | Result |
|---|---|---|---|---|---|
| 517 | 26/11/2026 | 0.1.2 ZIP | Windows laptop, Intel Core Ultra 9 275HX, NVIDIA RTX 5070 Laptop (8 GB) | `gpu-8g` | Installed, after a workaround |
| 525 | 27/11/2026 | 0.1.3 ZIP | Windows, NVIDIA GPU (model not written), Docker's disk image moved to drive E: | `gpu-8g` | Installed, after a workaround |
| 932 | 27/11/2026 | not recorded | not recorded | not recorded | Installed (TC-INFRA-001 "Pass"); no times or details written |
| 952 | 29/11/2026 | 0.1.2 link (served 0.1.3) | A cloud Linux container, 15 GB RAM, no GPU, about 60 GB of disk | none | Not installed: the machine is under the requirements. Only the download and the Docker-stopped error (TC-INFRA-002) were checked |

### Steps and times

| Step | 517 | 525 |
|---|---|---|
| 3, preflight | Four runs refused at the disk check, at 11:19, 11:30, 11:34 and 11:37 (blocker 1) | One run refused at the disk check, at 17:25 (blocker 1) |
| 3 to 5, from the run with `--skip-disk-check` to "Horus is running." | 11:37 to 12:07, **about 30 minutes**: model server image pull about 11 min, image build about 11 min, start about 4 min | 17:33:15 to 18:12:44, **about 40 minutes**; the 8 services were healthy 6 min 40 s after the start |
| Total, from the first try | about 48 minutes | about 48 minutes |
| Self-check | 9 of 9 steps in 1 min 23 s; the first answer, on a cold model, took 1 min 19 s | 9 of 9 |
| 6, sign in | Login screen at http://localhost:3000 and in the desktop app, with the password printed once | Login screen at http://localhost:3000 |
| 7, upload | Upload worked, but the knowledge-store page listed nothing (blocker 2) | Worked |
| 8, a question with its source | The financial question answered with the right figure and source in under 2 s (TC-AI-003) | About 5 s, right figure and source (TC-AI-003) |
| 9, stop and start | `--stop` kept the documents; `--uninstall` asked first (TC-INFRA-004) | `--uninstall` worked, but left about 90 GB in Docker's disk image (blocker 3) |
| Disk used once installed | about 60 GB (`docker system df`: 56.3 GB of images, 3.5 GB of volumes); the installer reclaimed 14.8 GB of build cache | not written; the installer reclaimed 19.7 GB of build cache |

### Blockers

| # | Step | What happened | How it was solved | Did we help? | Issue |
|---|---|---|---|---|---|
| 1 | 3, preflight (517 and 525) | On Windows, the disk check measured `%LOCALAPPDATA%\Docker\wsl\disk` on C: (99.8 GB free for 517, 47.8 GB for 525) although Docker's disk image was on another drive with enough space. The install stopped with exit 14 (`EXIT_DISK_SPACE`). | Both testers re-ran with `--skip-disk-check`, which the installer's message offers. The fix, the check measuring Docker's real disk, is to do. | Not recorded | [#138](https://github.com/Horus-EIP/horus/issues/138) |
| 2 | 7, upload (517, 0.1.2) | The knowledge-store page stayed empty after the upload (`GET /api/knowledge/file` answered 401), although the documents were indexed and the chat used them. | Fixed in 0.1.3 | No | [#130](https://github.com/Horus-EIP/horus/issues/130) |
| 3 | 9, uninstall (525) | Docker's virtual disk stayed at about 90 GB after `--uninstall`: WSL does not shrink it, and the installer does not say how to get the space back. | Not solved | No | [#149](https://github.com/Horus-EIP/horus/issues/149) |

### Result

- **Did they get a correct answer with its source without our help?** Yes, 517 and 525, on `gpu-8g`, once past the disk check.
- **Total time**, and the slowest step: about 48 minutes from the first try for both, 30 and 40 minutes of it for the install itself. The slowest step was pulling and building the images. This is much shorter than the 1.5 to 2 hours the ATP and the readme announced.
- **What we changed afterwards:**
  - `README.md`, "Requirements": the install time and the disk used are now the measured ones (30 and 40 minutes with `gpu-8g`; about 60 GB used), instead of the 1.5 to 2 hours and 110 GB of an older build.
  - The disk check (blocker 1) and the uninstall message (blocker 3): [#138](https://github.com/Horus-EIP/horus/issues/138) and [#149](https://github.com/Horus-EIP/horus/issues/149). Every other bug of the ATP v8 reports is an issue too, #136 to #157.
  - The empty knowledge-store page (blocker 2): fixed in 0.1.3, [#130](https://github.com/Horus-EIP/horus/issues/130).
- **What the testers said:** "Install was much faster than the announced 1.5-2 h (about 30 min). Real footprint about 60 GB, well below the 110 GB 'settled' figure in the docs." (517); "Clear, actionable message with a distinct exit code; stops immediately at the right step." (517, Docker stopped); "Desktop app works well." (517). Quoted from their ATP files, without names; we have not asked them yet whether they agree to be quoted by name.

### What is still open

- A run with nobody from Epitech, watched with a timer, as section 1 asks: still to do.
- No CPU install and no Mac install was timed: 952's machine was under the requirements, and 932 wrote no details.
- 525's machine (CPU and GPU model) and disk used were not written.
- The testers' `install-log.txt` and `horus-profile.json`: not sent to us.
