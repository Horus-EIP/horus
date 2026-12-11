from __future__ import annotations

import json
import platform
import re
import sys
from pathlib import Path

import images
from common import EXIT_COMPOSE_PULL_FAILED, InstallError, Log, run

COMMIT_FILE = "release-commit.txt"
ISSUER = "https://token.actions.githubusercontent.com"
WORKFLOW = "https://github.com/Horus-EIP/horus/.github/workflows/images.yml"


def _failure(detail: str) -> InstallError:
    return InstallError(
        EXIT_COMPOSE_PULL_FAILED,
        "The Horus image signature could not be verified.",
        detail,
        "Do not start this installation. Check your network and registry access, "
        "then extract a trusted release ZIP and try again.",
    )


def _cosign(bundle: Path) -> Path:
    machine = platform.machine().lower()
    arch = {"x86_64": "amd64", "amd64": "amd64", "arm64": "arm64", "aarch64": "arm64"}.get(machine)
    system = "windows" if sys.platform == "win32" else sys.platform
    if system == "windows" and arch == "arm64":
        arch = "amd64"
    if system not in ("linux", "darwin", "windows") or arch is None:
        raise _failure(f"No bundled Cosign executable supports {sys.platform}/{machine}.")
    suffix = ".exe" if system == "windows" else ""
    executable = bundle / "tools" / f"cosign-{system}-{arch}{suffix}"
    if not executable.is_file():
        raise _failure(f"Missing bundled verification executable: {executable}")
    return executable


def verify(log: Log, bundle: Path, services: dict[str, dict], version: str) -> None:
    commit_file = bundle / COMMIT_FILE
    try:
        commit = commit_file.read_text(encoding="ascii").strip()
    except (OSError, UnicodeError) as exc:
        raise _failure(f"Cannot read {commit_file}: {exc}") from exc
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise _failure(f"Invalid release commit in {commit_file}.")

    required = set(images.APP_SERVICES)
    if images.MOCK_SERVICE in services:
        required.add(images.MOCK_SERVICE)
    missing = required - services.keys()
    if missing:
        raise _failure("Compose is missing Horus services: " + ", ".join(sorted(missing)))
    cosign = _cosign(bundle)
    identity = f"{WORKFLOW}@refs/tags/v{version}"
    for service in sorted(required):
        image = str(services[service].get("image") or "")
        repository, tag = images.split_tag(image)
        if (
            not repository.endswith("/" + images.image_repository(service))
            or not tag.startswith(version + "-")
            or tag not in (version + "-cpu", version + "-gpu")
        ):
            raise _failure(f"Unexpected image for {service}: {image}")
        result = run(
            ["docker", "image", "inspect", "--format", "{{json .RepoDigests}}", image],
            log,
            timeout=60,
            log_output=False,
        )
        try:
            digests = json.loads(result.out) if result.ok else None
        except ValueError as exc:
            raise _failure(f"Docker returned invalid image metadata for {image}.") from exc
        matches = (
            [d for d in digests if isinstance(d, str) and d.startswith(repository + "@sha256:")]
            if isinstance(digests, list)
            else []
        )
        matches = [d for d in matches if re.fullmatch(r".+@sha256:[0-9a-f]{64}", d)]
        if len(matches) != 1:
            raise _failure(f"Docker did not identify one repository digest for {image}.")
        log.say(f"  Verifying {service} ({matches[0]})")
        result = run(
            [
                str(cosign),
                "verify",
                "--certificate-identity",
                identity,
                "--certificate-oidc-issuer",
                ISSUER,
                "--certificate-github-workflow-sha",
                commit,
                matches[0],
            ],
            log,
            timeout=180,
            log_output=False,
        )
        if not result.ok:
            raise _failure(f"Cosign rejected {matches[0]} (exit {result.code}): {result.err[:500]}")
