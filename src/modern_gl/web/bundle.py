"""The React build (`frontend/`, `npm run build`) inside the package: served as it is."""

from __future__ import annotations

from pathlib import Path

STATIC = Path(__file__).parent / "static"
KINDS = {".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8"}


def index() -> str:
    return (STATIC / "index.html").read_text(encoding="utf-8")


def asset(name: str) -> tuple[str, str] | None:
    """A file of the build by its name, with its type; only what the build put there."""
    folder = STATIC / "assets"
    kind = KINDS.get(Path(name).suffix)
    if kind is None or name not in {p.name for p in folder.iterdir()}:
        return None
    return (folder / name).read_text(encoding="utf-8"), kind
