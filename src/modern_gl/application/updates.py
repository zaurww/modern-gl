"""A newer version of the program (D191): what the latest release on GitHub means
for the one running. Pure — the network is `infrastructure/github_releases`, the line in the
sidebar and the installer's start are `desktop/updater`."""

from __future__ import annotations

import hashlib
import json
import re
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

SETUP_SUFFIX = "-setup.exe"
SUMS_NAME = "SHA256SUMS"  # «<sha256>  <file>» per line, made by .github/workflows/release.yml
# a tag goes into a file name and the installer's cmd line: digits and dots only
VERSION_TAG = re.compile(r"^v?\d+(\.\d+){1,3}$")
# browser_download_url is on github.com (it redirects to *.githubusercontent.com itself)
DOWNLOAD_HOSTS = frozenset({"github.com", "objects.githubusercontent.com"})


@dataclass(frozen=True)
class Release:
    version: str
    setup_url: str
    size: int  # bytes of the installer, 0 when GitHub did not say
    # a trial version (GitHub: «pre-release»): built, not yet tried on real work — only
    # the computers that asked for trial versions are offered it (D223)
    trial: bool = False
    sums_url: str = ""  # the release's SHA256SUMS, "" in releases made before it (0.1.32)


def parse_release(body: bytes) -> Release | None:
    """The release in GitHub's JSON, or None when it carries no installer. GitHub answers
    with one release (the latest that is not a trial) or, asked for all of them, with a
    list — then the newest by its number, trial or not."""
    data = json.loads(body)
    found = [_release(d) for d in (data if isinstance(data, list) else [data])]
    return max((r for r in found if r), key=lambda r: version_key(r.version), default=None)


def _release(data: object) -> Release | None:
    """None for a draft, a tag that is not a version number or an installer that is not on
    GitHub: an odd answer is no update rather than a file from elsewhere."""
    if not isinstance(data, dict) or data.get("draft"):
        return None
    tag = str(data.get("tag_name", ""))
    if not VERSION_TAG.match(tag):
        return None
    assets = [a for a in data.get("assets") or [] if isinstance(a, dict)]
    urls = {str(a.get("name", "")): str(a.get("browser_download_url") or "") for a in assets}
    sums_url = urls.get(SUMS_NAME, "")
    for asset in assets:
        url = str(asset.get("browser_download_url") or "")
        if str(asset.get("name", "")).endswith(SETUP_SUFFIX) and on_github(url):
            trial = bool(data.get("prerelease"))
            sums = sums_url if on_github(sums_url) else ""
            return Release(tag.removeprefix("v"), url, int(asset.get("size") or 0), trial, sums)
    return None


def on_github(url: str) -> bool:
    parts = urlsplit(url)
    return parts.scheme == "https" and parts.hostname in DOWNLOAD_HOSTS


def check_setup(setup: Path, release: Release, sums: bytes | None) -> None:
    """The downloaded installer is the one GitHub announced: its size and, when the release
    carries SHA256SUMS, its SHA-256. ValueError otherwise — it must not be run."""
    if release.size and setup.stat().st_size != release.size:
        raise ValueError(f"{setup.name}: {setup.stat().st_size} bytes, expected {release.size}")
    if sums is None:
        return
    name = release.setup_url.rsplit("/", 1)[-1]
    expected = _sum_of(sums, name)
    if expected is None:
        raise ValueError(f"{SUMS_NAME} has no line for {name}")
    digest = hashlib.sha256()
    with setup.open("rb") as file:
        while chunk := file.read(1 << 20):
            digest.update(chunk)
    if digest.hexdigest() != expected:
        raise ValueError(f"{name}: SHA-256 does not match {SUMS_NAME}")


def _sum_of(sums: bytes, name: str) -> str | None:
    for line in sums.decode("ascii", errors="replace").splitlines():
        digest, _, file = line.strip().partition(" ")
        if file.strip().lstrip("*") == name:
            return digest.lower()
    return None


def version_key(version: str) -> tuple[int, ...]:
    """«0.1.10» after «0.1.9»: numbers, not text; a suffix («-rc1») is ignored."""
    parts = []
    for part in version.split("."):
        digits = "".join(ch for ch in part if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts)


def is_newer(latest: str, current: str) -> bool:
    return version_key(latest) > version_key(current)


def newer_release(current: str, fetch: Callable[[], bytes]) -> Release | None:
    """The release to offer, or None: nothing newer, no installer in it, no connection —
    quietly, an update is never urgent."""
    try:
        release = parse_release(fetch())
    except (OSError, ValueError):
        return None
    if release is None or not is_newer(release.version, current):
        return None
    return release


def installed_build() -> bool:
    """The program as installed (frozen by PyInstaller), not run from the source."""
    return bool(getattr(sys, "frozen", False))


def setup_path(release: Release, folder: Path) -> Path:
    if not VERSION_TAG.match(release.version):
        raise ValueError(f"not a version: {release.version!r}")
    return folder / f"modern-gl-{release.version}{SETUP_SUFFIX}"


def install_command(setup: Path, program: Path) -> str:
    """Run the installer quietly — it closes the program itself (Inno, CloseApplications)
    and shows only its progress — then start the program again, updated or not (a cancelled
    setup gives the old one back): one line for cmd, which waits in between. One string, not
    a list: a list would get its quotes escaped with backslashes, which cmd does not read
    (0.1.4: «Windows cannot find '\'»)."""
    silent = f'"{setup}" /SILENT /CLOSEAPPLICATIONS /NORESTART /SP-'
    return f'cmd /c start "" /wait {silent} & start "" "{program}"'
