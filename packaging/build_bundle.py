#!/usr/bin/env python3

from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import stat
import subprocess
import sys
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PACKAGING = REPO / "packaging"
SIZE_LIMIT = 250 * 1024 * 1024

VERSION_FILE = REPO / "VERSION"


def read_version() -> str:
    try:
        text = VERSION_FILE.read_text(encoding="utf-8").strip()
    except OSError:
        return "0.0.0"
    return text or "0.0.0"


SOURCE_INCLUDE = [
    "src/infra",
    "demo_assets",
    "models",
    "LICENSES",
    "NOTICES",
]

SOURCE_FILES = [
    "LICENSE",
    "THIRD_PARTY_NOTICES",
]

PRUNE_DIRS = {
    ".git",
    ".github",
    ".venv",
    "venv",
    "env",
    "node_modules",
    "__pycache__",
    ".next",
    ".turbo",
    ".ruff_cache",
    ".pytest_cache",
    ".mypy_cache",
    "htmlcov",
    ".idea",
    ".vscode",
    "offload",
    "__tests__",
    "ks_chroma_backup",
    "ks_documents_backup",
    "grafana",
}

PRUNE_GLOBS = [
    ".env",
    ".env.bak.*",
    "*.pyc",
    "*.pyo",
    "*.log",
    "*.tmp",
    "*.swp",
    ".DS_Store",
    "Thumbs.db",
    "*.sqlite3",
    "*.db",
    "install-log.txt",
    "horus-profile.json",
    "*.gguf",
    "*.part",
    "*.gguf.sha256",
    "registry-token.txt",
]

PRUNE_PATHS = (
    "src/infra/certs/",
    "src/infra/.license-signing/",
    "src/services/mas/logs/",
    "src/services/agent/logs/",
    "src/services/knowledge-store/logs/",
    "src/infra/license/",
    "installer/tests/",
    "src/services/agent/app/models/",
)

BUNDLE_DEFAULTS_ARCNAME = "installer/bundle-defaults.env"
BUNDLE_DEFAULTS = (
    "# Written by packaging/build_bundle.py. An environment variable of the\n"
    "# same name overrides each line.\n"
    "HORUS_BUILD_FROM_SOURCE=0\n"
)

COSIGN_VERSION = "v3.1.5"
COSIGN_HASHES = {
    "cosign-linux-amd64": "912502def4baf810eaf36b210a4f51e1da214f9f6d664e2a9a2154cfc67ee0d6",
    "cosign-linux-arm64": "516893301e9ec0f2594edfcf8f943ec3b3ba96f3aad2b507eff2b71e644e5fca",
    "cosign-darwin-amd64": "8b6133ebdaf1e5c50df1eb4602d242a0581b63bbcf5fff3883148781cba71403",
    "cosign-darwin-arm64": "35cfceffe68448019f75bcbb2c470045ee2f4264cf5ad6d564f08f327f97d13f",
    "cosign-windows-amd64.exe": "b7716eaca8d592869feeffbcb4f826963f2feba3c5e72a03019fe024059ad1fc",
}
COSIGN_PLATFORMS = {
    "linux": ("cosign-linux-amd64", "cosign-linux-arm64"),
    "macos": ("cosign-darwin-amd64", "cosign-darwin-arm64"),
    "windows": ("cosign-windows-amd64.exe",),
}

EXECUTABLE = {".sh", ".command"}
LF_ONLY = {".sh", ".command", ".bash", ".dockerfile"}
LF_ONLY_NAMES = {"Dockerfile"}
CRLF_ONLY = {".bat", ".cmd"}
NORMALISED: list[str] = []


def line_endings(arcname: str, data: bytes) -> bytes:
    name = arcname.rsplit("/", 1)[-1]
    suffix = Path(name).suffix.lower()
    if suffix in LF_ONLY or name in LF_ONLY_NAMES:
        if b"\r\n" in data:
            NORMALISED.append(f"{arcname}  (CRLF -> LF)")
            return data.replace(b"\r\n", b"\n")
    elif suffix in CRLF_ONLY:
        if b"\n" in data.replace(b"\r\n", b""):
            NORMALISED.append(f"{arcname}  (LF -> CRLF)")
            return data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
    return data


def is_executable_on_disk(path: Path) -> bool:
    try:
        return bool(path.stat().st_mode & 0o111)
    except OSError:
        return False


def pruned(path: Path) -> bool:
    if any(part in PRUNE_DIRS for part in path.parts):
        return True
    posix = path.as_posix()
    if any(posix.startswith(prefix) for prefix in PRUNE_PATHS):
        return True
    return any(path.match(pattern) for pattern in PRUNE_GLOBS)


def _git_tracked(root: Path, rel: str) -> list[Path] | None:
    if shutil.which("git") is None:
        return None
    try:
        proc = subprocess.run(
            ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", rel],
            cwd=str(root),
            capture_output=True,
            timeout=60,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    names = [n for n in proc.stdout.decode("utf-8", "replace").split("\0") if n]
    return [root / n for n in names]


def collect(root: Path, rel: str) -> list[Path]:
    base = root / rel
    if base.is_file():
        return [] if pruned(base.relative_to(root)) else [base]

    tracked = _git_tracked(root, rel)
    if tracked is not None:
        found = [p for p in tracked if p.is_file() and not pruned(p.relative_to(root))]
        if found or base.is_dir():
            return found
        print(f"  warning: {rel} does not exist, skipping")
        return []

    if not base.is_dir():
        print(f"  warning: {rel} does not exist, skipping")
        return []
    out = []
    for item in base.rglob("*"):
        if not item.is_file():
            continue
        if pruned(item.relative_to(root)):
            continue
        out.append(item)
    return out


def check_app_dir(app_root: Path) -> str:
    for app in sorted(app_root.glob("*.app")):
        macos_dir = app / "Contents" / "MacOS"
        if not macos_dir.is_dir():
            return f"{app.name} has no Contents/MacOS - it is not a macOS bundle"
        binaries = [p for p in macos_dir.iterdir() if p.is_file()]
        if not binaries:
            return f"{app.name}/Contents/MacOS is empty"
        not_executable = [p.name for p in binaries if not is_executable_on_disk(p)]
        if not_executable:
            return (
                f"{app.name}/Contents/MacOS/{not_executable[0]} is not executable.\n"
                "         macOS will refuse to open the app and will not say why.\n"
                "         Fix it before archiving:\n"
                f"           chmod +x {macos_dir}/*\n"
                "         If you are on Windows, build the archive on Linux or "
                "macOS instead:\n"
                "         a Windows filesystem cannot carry the bit at all."
            )
    return ""


def add_symlink(zf: zipfile.ZipFile, src: Path, arcname: str) -> int:
    target = os.readlink(src)
    info = zipfile.ZipInfo(arcname)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = (stat.S_IFLNK | 0o777) << 16
    info.create_system = 3
    info.date_time = (2026, 1, 1, 0, 0, 0)
    zf.writestr(info, target)
    return len(target)


def escapes(link: Path, root: Path) -> bool:
    try:
        resolved = (link.parent / os.readlink(link)).resolve()
    except OSError:
        return True
    try:
        return not resolved.is_relative_to(root.resolve())
    except (OSError, ValueError):
        return True


def add_text(zf: zipfile.ZipFile, arcname: str, text: str) -> int:
    data = text.encode("utf-8")
    info = zipfile.ZipInfo(arcname)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = (stat.S_IFREG | 0o644) << 16
    info.date_time = (2026, 1, 1, 0, 0, 0)
    zf.writestr(info, data)
    return len(data)


def add(
    zf: zipfile.ZipFile, src: Path, arcname: str, keep_mode: bool = False, executable: bool = False
) -> int:
    data = line_endings(arcname, src.read_bytes())
    info = zipfile.ZipInfo(arcname)
    info.compress_type = zipfile.ZIP_DEFLATED
    if executable or (keep_mode and is_executable_on_disk(src)):
        mode = 0o755
    else:
        mode = 0o755 if src.suffix in EXECUTABLE else 0o644
    info.external_attr = (stat.S_IFREG | mode) << 16
    info.date_time = (2026, 1, 1, 0, 0, 0)
    zf.writestr(info, data)
    return len(data)


def unpack_for_review(archive: Path, dest: Path) -> int:
    if dest.exists():
        shutil.rmtree(dest)
    written = 0
    with zipfile.ZipFile(archive) as zf:
        for info in zf.infolist():
            target = dest / info.filename
            target.parent.mkdir(parents=True, exist_ok=True)
            mode = info.external_attr >> 16
            payload = zf.read(info.filename)
            if stat.S_ISLNK(mode):
                os.symlink(payload.decode("utf-8"), target)
            else:
                target.write_bytes(payload)
                if os.name == "posix":
                    os.chmod(target, mode & 0o777)
            written += 1
    return written


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--out", default="dist", help="output directory (default: dist)")
    ap.add_argument("--platform", required=True, choices=COSIGN_PLATFORMS)
    ap.add_argument(
        "--cosign-dir", required=True, help="directory containing pinned Cosign binaries"
    )
    ap.add_argument("--release-commit", required=True, help="40-character commit SHA signed by CI")
    ap.add_argument("--release-version", help="release tag without v; defaults to VERSION")
    ap.add_argument(
        "--app-dir",
        default=None,
        help="directory holding the built desktop apps (Horus.exe, "
        "Horus.app, horus_*.deb). Omitted = build a ZIP without them.",
    )
    ap.add_argument(
        "--stage",
        nargs="?",
        const="Beta_Test_Installer",
        default=None,
        metavar="NAME",
        help="also unpack the archive into <out>/NAME so you can browse "
        "exactly what the tester receives (default name: "
        "Beta_Test_Installer). Generated output - never edit it, "
        "and on Windows send the .zip rather than re-zipping the "
        "folder, because NTFS cannot carry the executable bit that "
        "Horus.app needs.",
    )
    ap.add_argument(
        "--allow-oversize", action="store_true", help="do not fail when the archive exceeds 250 MiB"
    )
    args = ap.parse_args()

    base_version = read_version()
    version = args.release_version or base_version
    if not re.fullmatch(re.escape(base_version) + r"(?:-rc\.?\d+)?", version):
        print(f"  ERROR: release version {version!r} does not match VERSION {base_version!r}")
        return 1
    args.release_version = version
    out_dir = REPO / args.out
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"Horus-Beta-{version}-{args.platform}.zip"
    if target.exists():
        target.unlink()

    partial = out_dir / (target.name + ".partial")
    if partial.exists():
        partial.unlink()

    print(f"Building {target.name}")
    print()

    try:
        return _fill(partial, target, args)
    finally:
        if partial.exists():
            partial.unlink()


def _fill(partial: Path, target: Path, args) -> int:
    totals: dict[str, int] = {}
    if not re.fullmatch(r"[0-9a-f]{40}", args.release_commit):
        print("  ERROR: --release-commit must be a full lowercase Git commit SHA")
        return 1
    cosign_dir = Path(args.cosign_dir)
    for name in COSIGN_PLATFORMS[args.platform]:
        path = cosign_dir / name
        if (
            not path.is_file()
            or hashlib.sha256(path.read_bytes()).hexdigest() != COSIGN_HASHES[name]
        ):
            print(f"  ERROR: {path} is missing or does not match the pinned Cosign SHA-256")
            return 1
    with zipfile.ZipFile(partial, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        section = 0
        for name in (
            "START-HERE-Windows.bat",
            "START-HERE-macOS.command",
            "START-HERE-Linux.sh",
            "README-FIRST.txt",
        ):
            src = PACKAGING / name
            if not src.is_file():
                print(f"  ERROR: missing {src}")
                return 1
            section += add(zf, src, name)
        guide = REPO / "docs" / "beta-testers.md"
        if not guide.is_file():
            print(f"  ERROR: missing {guide}")
            return 1
        section += add(zf, guide, "docs/beta-testers.md")
        if not VERSION_FILE.is_file():
            print(f"  ERROR: missing {VERSION_FILE}")
            return 1
        section += add_text(zf, "VERSION", args.release_version + "\n")
        totals["launchers + README"] = section

        section = 0
        for item in collect(REPO, "installer"):
            arcname = str(item.relative_to(REPO)).replace("\\", "/")
            if arcname == BUNDLE_DEFAULTS_ARCNAME:
                continue
            section += add(zf, item, arcname)
        section += add_text(zf, BUNDLE_DEFAULTS_ARCNAME, BUNDLE_DEFAULTS)
        section += add_text(zf, "release-commit.txt", args.release_commit + "\n")
        for name in COSIGN_PLATFORMS[args.platform]:
            section += add(zf, cosign_dir / name, "tools/" + name, executable=True)
        section += add_text(
            zf,
            "tools/COSIGN-NOTICE.txt",
            "Cosign v3.1.5 by the Sigstore project, Apache License 2.0.\n"
            "Source: https://github.com/sigstore/cosign/tree/v3.1.5\n"
            "License: ../horus/LICENSES/Apache-2.0.txt\n",
        )
        totals["installer"] = section

        section = 0
        for rel in SOURCE_INCLUDE:
            for item in collect(REPO, rel):
                arc = "horus/" + str(item.relative_to(REPO)).replace("\\", "/")
                if arc == "horus/src/infra/docker-compose.yml":
                    text = item.read_text(encoding="utf-8")
                    mount = "      - ../services/agent/app:/app\n"
                    if text.count(mount) != 1:
                        print("  ERROR: expected agent development mount not found exactly once")
                        return 1
                    section += add_text(zf, arc, text.replace(mount, ""))
                else:
                    section += add(zf, item, arc)
        for rel in SOURCE_FILES:
            src = REPO / rel
            if src.is_file():
                section += add(zf, src, "horus/" + rel)
            else:
                print(f"  warning: {rel} missing")
        totals["runtime configuration"] = section

        section = 0
        if args.app_dir:
            app_root = Path(args.app_dir).expanduser().resolve()
            if not app_root.is_dir():
                print(f"  ERROR: --app-dir {app_root} is not a directory")
                return 1
            problem = check_app_dir(app_root)
            if problem:
                print(f"  ERROR: {problem}")
                return 1
            for item in app_root.rglob("*"):
                rel = item.relative_to(app_root)
                top = rel.parts[0]
                if args.platform == "windows" and top != "Horus.exe":
                    continue
                if args.platform == "macos" and top != "Horus.app":
                    continue
                if args.platform == "linux" and not top.endswith(".deb"):
                    continue
                if item.is_symlink():
                    if pruned(rel):
                        continue
                    if escapes(item, app_root):
                        print(
                            f"  warning: skipping symlink out of the tree: "
                            f"{rel} -> {os.readlink(item)}"
                        )
                        continue
                    arc = "app/" + str(rel).replace("\\", "/")
                    section += add_symlink(zf, item, arc)
                    continue
                if item.is_file() and not pruned(item.relative_to(app_root)):
                    arc = "app/" + str(item.relative_to(app_root)).replace("\\", "/")
                    section += add(zf, item, arc, keep_mode=True)
            if section == 0:
                print(f"  warning: {app_root} contained no files")
        else:
            print("  note: --app-dir not given, so the desktop apps are NOT included.")
            print("        Build them in CI (desktop-release.yml) and pass the")
            print("        downloaded artifacts directory here.")
        totals["desktop apps"] = section

    if NORMALISED:
        print()
        print(f"  WARNING: {len(NORMALISED)} file(s) had the wrong line endings in the")
        print("  working tree and were rewritten on the way into the archive:")
        for note in NORMALISED:
            print(f"    {note}")
        print("  The checkout is what is wrong: run `git add --renormalize .` so the")
        print("  .gitattributes rules take effect, then rebuild.")

    size = partial.stat().st_size
    print()
    print("  uncompressed by section:")
    for label, count in totals.items():
        print(f"    {label:<22} {count / 1024 / 1024:6.2f} MB")
    print()
    print(f"  archive:  {size / 1024 / 1024:.2f} MB  ({size:,} bytes)")
    print(f"  budget :  {SIZE_LIMIT / 1024 / 1024:.0f} MB")
    with zipfile.ZipFile(partial) as zf:
        print(f"  files  :  {len(zf.namelist())}")

    if size > SIZE_LIMIT and not args.allow_oversize:
        print()
        print(f"  FAIL: over the 250 MiB budget by {(size - SIZE_LIMIT) / 1024 / 1024:.2f} MiB")
        return 1

    partial.replace(target)
    print()
    print(f"  OK -> {target}")

    if args.stage:
        staged = target.parent / args.stage
        count = unpack_for_review(target, staged)
        print(f"  OK -> {staged}{os.sep}  ({count} files, generated - do not edit)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
