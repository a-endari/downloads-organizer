"""Collect small, local-only file facts for optional AI classification."""

from __future__ import annotations

import mimetypes
import platform
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


def _iso_timestamp(value: float) -> str:
    return datetime.fromtimestamp(value, UTC).isoformat()


def _spotlight_metadata(path: Path) -> dict[str, str]:
    """Read indexed macOS metadata when available; never fail classification."""
    if platform.system() != "Darwin":
        return {}
    try:
        result = subprocess.run(
            [
                "mdls",
                "-raw",
                "-name",
                "kMDItemAuthors",
                "-name",
                "kMDItemAlbum",
                "-name",
                "kMDItemArtist",
                "-name",
                "kMDItemDurationSeconds",
                "-name",
                "kMDItemPixelHeight",
                "-name",
                "kMDItemPixelWidth",
                "-name",
                "kMDItemTextContent",
                str(path),
            ],
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return {}
    if result.returncode != 0:
        return {}
    values = [line.strip() for line in result.stdout.splitlines()]
    keys = [
        "authors",
        "album",
        "artist",
        "duration_seconds",
        "pixel_height",
        "pixel_width",
        "indexed_text",
    ]
    metadata: dict[str, str] = {}
    for key, value in zip(keys, values, strict=False):
        if value and value != "(null)":
            metadata[key] = value[:6000]
    return metadata


def _first_page_text(path: Path) -> str | None:
    """Extract PDF page one when a local system extractor is available."""
    if path.suffix.casefold() != ".pdf":
        return None
    try:
        result = subprocess.run(
            ["pdftotext", "-f", "1", "-l", "1", "-layout", str(path), "-"],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0 or not result.stdout.strip():
        return None
    return result.stdout.strip()[:6000]


def collect_file_context(path: Path) -> dict[str, Any]:
    """Return bounded metadata; inaccessible optional fields are omitted."""
    try:
        stat = path.stat()
    except OSError:
        return {"filename": path.name, "extension": path.suffix.lower()}

    context: dict[str, Any] = {
        "filename": path.name,
        "extension": path.suffix.lower(),
        "mime_type": mimetypes.guess_type(path.name)[0],
        "size_bytes": stat.st_size,
        "modified_at": _iso_timestamp(stat.st_mtime),
    }
    try:
        with path.open("rb") as handle:
            signature = handle.read(16)
        if signature.startswith(b"%PDF-"):
            context["detected_format"] = "pdf"
        elif signature.startswith(b"PK\\x03\\x04"):
            context["detected_format"] = "zip_container"
        elif signature.startswith(b"\\x89PNG\\r\\n\\x1a\\n"):
            context["detected_format"] = "png"
        elif signature.startswith(b"\\xff\\xd8\\xff"):
            context["detected_format"] = "jpeg"
        elif signature.startswith((b"ID3", b"\\xff\\xfb")):
            context["detected_format"] = "mp3"
    except OSError:
        pass
    # macOS exposes birth time directly; on Unix, ctime is the closest
    # portable creation/status timestamp available from os.stat().
    birthtime = getattr(stat, "st_birthtime", stat.st_ctime)
    context["created_at"] = _iso_timestamp(birthtime)
    context.update(_spotlight_metadata(path))
    first_page_text = _first_page_text(path)
    if first_page_text:
        context["first_page_text"] = first_page_text
    return {key: value for key, value in context.items() if value is not None}
