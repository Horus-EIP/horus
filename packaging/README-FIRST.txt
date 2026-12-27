HORUS - BETA TEST BUILD
=======================
CHOOSE IN SECONDS
  Want real answers? Use the normal install below. Horus chooses GPU
  or CPU for you.
  Just exploring or short on memory? Choose mock AI below. It uses no
  model and its answers and search are simulated.
  Unsure which files to share? At the prompt choose 1 (demo). You can
  upload your own files later in Knowledge-Store.

For the full step-by-step guide, open docs/beta-testers.md in this
folder (use a text editor if needed). It works offline.

BEFORE YOU START you need Docker Desktop installed AND RUNNING
(https://www.docker.com/products/docker-desktop/) with Docker
Compose 2.33 or newer (check with: docker compose version), Python 3.11+
(https://www.python.org/downloads/), and internet.
For real AI, allow 150 GB free disk (125 GB with an NVIDIA GPU).
Without an NVIDIA GPU, Docker needs at least 13.5 GiB of memory. On
Windows Docker gets only half of the RAM unless you raise it, so in
practice that takes a 24 GB machine. The installer checks this first
and, if it is short, stops before downloading anything and says what
you can do. Mock AI needs about 12 GiB free disk and 3.0 GiB memory
for Docker instead. Prebuilt installation time has not been measured.

REGISTRY TOKEN NEEDED, NO LICENCE NEEDED
This ZIP downloads Horus's prebuilt containers; it does not build
them. Ask the team for access to the private GHCR packages and use
your own GitHub personal access token (classic) with read:packages.
Write USERNAME:TOKEN on one line in registry-token.txt next to this
file. Keep it private. The installer checks Horus image signatures
with the included Cosign before starting them.
It runs with the built-in Development licence: chat, tasks
and agents are not locked and you need no licence file. Admin >
License shows "Development / demo mode, not for production".

OPEN A TERMINAL IN THIS FOLDER
Windows: open this folder in File Explorer, type cmd in its address
  bar and press Enter.
macOS: open Terminal, type cd followed by a space, drag this folder
  from Finder into Terminal, then press Enter.
Linux: open Terminal, type cd followed by a space, drag this folder
  from your file manager into Terminal, then press Enter.
Paste the command for your system into that window and press Enter.

TO INSTALL
  Windows  double-click  START-HERE-Windows.bat
  macOS    RIGHT-CLICK   START-HERE-macOS.command  and choose Open
  Linux    run           bash START-HERE-Linux.sh
It asks two or three questions, then downloads Horus's containers and
starts everything. Installation time with prebuilt images has not
been measured; a first source build took 1.5 to 2 hours. Real AI also
downloads an AI model. It is NOT frozen. Leave it running and it will finish. A
download that fails is retried automatically, and an interrupted one
resumes where it stopped when you run it again.

MOCK AI INSTEAD
Open a terminal in this extracted folder, then run:
  Windows Command Prompt: START-HERE-Windows.bat --profile mock
  macOS Terminal:        bash START-HERE-macOS.command --profile mock
  Linux:                 bash START-HERE-Linux.sh --profile mock
Mock needs Docker to have 3.0 GiB memory and about 12 GiB free disk.
It needs the registry token but no licence, and downloads no language model.

ALREADY INSTALLED? SWITCH TO MOCK
Start Docker, open a terminal in this extracted folder, and run:
  Windows Command Prompt: START-HERE-Windows.bat --ai mock
  macOS Terminal:        bash START-HERE-macOS.command --ai mock
  Linux:                 bash START-HERE-Linux.sh --ai mock
Wait for the switch and answer any confirmation prompt. Stored documents
are re-embedded; their analysis is not recomputed. To return to real AI,
run the same command with --ai local instead. Use --ai status to check.
Mock answers and search are simulated, not real AI results.

ABOUT THE DISK SPACE
150 GB is the peak measured for real AI when containers were built
locally. The prebuilt installation has not yet been measured.

SECURITY WARNINGS ARE EXPECTED
Our apps are not code-signed yet, so your computer will warn you:
  Windows: "Windows protected your PC"
           click  More info  then  Run anyway
  macOS:   "cannot be opened because the developer cannot be verified"
           RIGHT-CLICK the file, choose Open, then Open again.
           Double-clicking will NOT work the first time.
Prefer not to bypass a warning? Fair. Use the browser instead (below).

WHEN IT FINISHES
Open Horus from the app folder here (Linux: install the .deb in it) -
it starts and stops Horus for you. Or use http://localhost:3000.
Sign in with the username and password the installer prints at the end.
It shows a password it generated only once; it is also in
horus/src/infra/.env, as SUPER_USER_PASSWORD. Keep that file private.
If an existing account's password was changed, it may not match .env.
Chat and tasks need no licence: the built-in Development licence is
active (see "License and configuration" in the beta tester guide).

ABOUT YOUR FILES
The installer asks which folder Horus may read and mounts it
read-only. Unsure? Pick option 1: it mounts our sample folder.
Mounting does not automatically index files. To ask about one, use
Knowledge-Store > Add files > Upload. See the beta tester guide.

IF SOMETHING GOES WRONG
Send us install-log.txt from this folder. Also send horus-profile.json
if it was generated during this attempt, not an earlier attempt.
Review them for sensitive information before sharing. Never send
a registry token, .env, passwords, or confidential documents.

TO START OR STOP AGAIN
Open a terminal in this folder (see above), then copy one command:
  Windows: START-HERE-Windows.bat --start
  macOS:   bash START-HERE-macOS.command --start
  Linux:   bash START-HERE-Linux.sh --start
To stop Horus and keep your data:
  Windows: START-HERE-Windows.bat --stop
  macOS:   bash START-HERE-macOS.command --stop
  Linux:   bash START-HERE-Linux.sh --stop

For commands to check the AI mode, return to real AI, restart or
uninstall, open docs/beta-testers.md in this folder and find
"Start, stop, switch mode or uninstall". Uninstalling deletes the
documents, accounts, conversations and tasks stored by Horus.
