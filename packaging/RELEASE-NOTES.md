Horus 0.1.3, a beta build. Everything runs locally on your machine — no data
leaves it.

## What's new in 0.1.3

A hotfix of 0.1.2:

- **Real AI works on RTX 20-series GPUs.** On these cards the model server
  failed on the first question. The installer now picks an attention method
  these cards can run.
- **GTX 10-series GPUs run Horus on the CPU.** The model server cannot run on
  them, so the installer now chooses a CPU profile and says why, instead of a
  GPU profile that cannot work.
- **The Knowledge Store page lists your documents again**, and its delete
  button works. Before, the list stayed empty after an upload.

## What's new in 0.1.2

- **No licence needed.** The built-in Development licence is on by default
  ("Development / demo mode, not for production"). Production installs set
  `HORUS_LICENSE_MODE=production` to enforce a signed licence.
- Previous ZIPs built containers locally; current platform ZIPs download
  prebuilt images and require private registry access.
- The agent starts even when its spaCy language model is missing, and the
  GPU images of MAS and the knowledge store no longer carry PyTorch.
- Mock AI sends the demo questions to the right agent.
- A file above 20 MiB is refused on its own; the other files of the upload
  go through.
- When the model server is cut off, you see a readable message instead of
  a raw connection error.
- The login token of the chat connection no longer appears in the logs.
- Production licensing (signed licence file, offline check, grace period,
  restricted mode) and an Admin → License page.

Everything else is in `CHANGELOG.md`.

## Before you start

| | |
|---|---|
| **Docker Desktop** | installed **and running** |
| **Python 3.11+** | only used to run the installer |
| **NVIDIA GPU** | strongly recommended: an RTX 20-series card or newer — see Known limitations |
| **Memory without a GPU** | at least 13.5 GiB for Docker (15.0 GiB for the larger CPU profile). On Windows Docker gets only half of the RAM unless you raise it, so in practice that takes a 24 GB machine. Planning figures, kept until the run on the 16 GB reference machine (a first run on a development laptop gives 10.5 GiB for the larger CPU profile, see ADR-006): the installer checks them first and stops before any download when the machine is too small |
| **Free disk** | 150 GB (125 GB with an NVIDIA GPU); about 12 GiB for mock AI |
| **Time** | Prebuilt installation has not been timed; the earlier real-AI source build took 1.5 to 2 hours |
| **Access token** | GitHub classic personal access token with `read:packages` and access to Horus's private packages |
| **Licence** | none: the built-in Development licence is active ("Development / demo mode, not for production") |

## Install

1. Download the `Horus-Beta-<version>-<platform>.zip` for your computer and extract **all** of it
2. Save `USERNAME:TOKEN` on one line in `registry-token.txt` in the extracted folder. Keep it private. No licence file is needed:
   - **Windows** — double-click `START-HERE-Windows.bat`
   - **macOS** — right-click `START-HERE-macOS.command` → Open
   - **Linux** — `./START-HERE-Linux.sh`
3. It asks two or three questions, then downloads the containers, verifies
   the Horus image signatures and starts them. It is not frozen — leave it running.
4. When it finishes, open Horus from the `app/` folder:
   - Windows: `app/Horus.exe`
   - macOS: `app/Horus.app`
   - Linux: install `app/Horus_<version>_amd64.deb`, then launch Horus

   Or just open `http://localhost:3000` in any browser.

## Your computer will warn you

These apps are not code-signed yet.

- **Windows** — "Windows protected your PC" → **More info** → **Run anyway**
- **macOS** — "cannot be opened because the developer cannot be verified" →
  **right-click the app → Open → Open**. Double-clicking will not work the
  first time.

Would rather not bypass an OS warning? Fair. Use the browser at
`http://localhost:3000` instead — it is a fully supported path.

## Known limitations

- **Without an NVIDIA GPU, Horus is not usable yet.** On CPU a single question
  took **14 minutes** and returned a wrong answer. With a GPU the same question
  answers in about 4 seconds. If you have no NVIDIA GPU, the stack will install
  and every part of it works except the model itself.
- The first install downloads about 26.5 GB of container images and model
  weights with an NVIDIA GPU (measured). On the CPU it is about 16.6 GB,
  derived from the 25 GB we measured before the CPU model changed: the two
  models the containers downloaded (11.2 GB) are gone, and a 2.5 GB model
  file and a 0.3 GB model server came in. The install needs 150 GB / 125 GB
  of free disk while it builds, settling to 130 GB / 110 GB afterwards
  (measured before that change).
- The disk figures were measured when testers built the containers. The ZIP
  now downloads prebuilt containers; peak disk and installation time have not
  yet been measured for that path.
- Licensing is not enforced: this build uses the built-in Development licence.
  Production installs set `HORUS_LICENSE_MODE=production`.
- On the CPU the installer downloads the language model itself, shows its
  size, speed and time left, resumes an interrupted download and checks its
  SHA-256. It is kept in `horus/models`, also after `--uninstall`.
- Your documents are mounted **read-only**. Horus cannot modify anything you own.

## If something goes wrong

Send us **`install-log.txt`** from the folder you extracted. Also send
**`horus-profile.json`** if it was generated during this attempt, not an
earlier attempt. Review these files for sensitive information before sharing.

To stop, keeping your data: run your `START-HERE` file with `--stop`
To remove everything: run it with `--uninstall` — this deletes ingested documents.
