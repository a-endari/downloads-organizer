"""Runtime detection for Apple's on-device Foundation Model on macOS."""

from __future__ import annotations

import json
import os
import platform
import subprocess
import unicodedata
from pathlib import Path


class AppleIntelligenceStatus:
    def __init__(self, available: bool, reason: str | None = None) -> None:
        self.available = available
        self.reason = reason


class AppleIntelligenceError(RuntimeError):
    """A safe, user-facing Apple Intelligence failure."""


def _normalize_category(value: str, categories: list[str]) -> str | None:
    """Map common display labels to configured keys without guessing unknown keys."""
    normalized = " ".join(value.casefold().replace("_", " ").replace("-", " ").split())
    for category in categories:
        if normalized == category.casefold():
            return category

    aliases = {
        "documents": "document",
        "pictures": "picture",
        "images": "picture",
        "photos": "picture",
        "music": "audio",
        "compressed": "archive",
        "archives": "archive",
        "code files": "code",
        "source code": "code",
        "programs": "program",
        "applications": "program",
        "ebooks": "ebook",
        "other files": "other",
    }
    candidate = aliases.get(normalized, normalized)
    return next(
        (category for category in categories if category.casefold() == candidate), None
    )


def _helper_candidates() -> list[Path]:
    project_root = Path(__file__).resolve().parents[2]
    package_dir = project_root / "native" / "dlo-foundation-model"
    candidates: list[Path] = []
    configured = os.environ.get("DLO_FOUNDATION_MODEL_HELPER")
    if configured:
        candidates.append(Path(configured).expanduser())
    candidates.extend(
        [
            package_dir / ".build" / "release" / "dlo-foundation-model",
            package_dir / ".build" / "debug" / "dlo-foundation-model",
            Path(__file__).resolve().parent / "dlo-foundation-model",
        ]
    )
    return candidates


def check_apple_intelligence() -> AppleIntelligenceStatus:
    """Check Apple Foundation Models without invoking a model request."""
    if platform.system() != "Darwin":
        return AppleIntelligenceStatus(
            False, "Apple Intelligence is only available on macOS"
        )

    helper = next((path for path in _helper_candidates() if path.is_file()), None)
    if helper is None:
        return AppleIntelligenceStatus(
            False, "Apple Intelligence helper is not installed"
        )

    try:
        result = subprocess.run(
            [str(helper), "--availability"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return AppleIntelligenceStatus(
            False, "Apple Intelligence availability check failed"
        )

    output = result.stdout.strip()
    if output == "available":
        return AppleIntelligenceStatus(True)
    if output.startswith("unavailable:"):
        return AppleIntelligenceStatus(False, output.removeprefix("unavailable:"))
    return AppleIntelligenceStatus(False, "Apple Intelligence availability is unknown")


def suggest_file_action(
    filename: str,
    categories: list[str],
    context: dict[str, object] | None = None,
) -> dict[str, object]:
    """Ask the local helper for a category and filename suggestion."""
    helper = next((path for path in _helper_candidates() if path.is_file()), None)
    if helper is None:
        raise AppleIntelligenceError("Apple Intelligence helper is not installed")

    request = json.dumps(
        {"filename": filename, "categories": categories, "context": context or {}},
        ensure_ascii=False,
    )
    try:
        result = subprocess.run(
            [str(helper), "--request"],
            input=request + "\n",
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise AppleIntelligenceError("Apple Intelligence request failed") from error

    output = result.stdout.strip()
    if output.startswith("```"):
        lines = output.splitlines()
        output = "\n".join(lines[1:-1]).strip()
    try:
        response = json.loads(output)
    except json.JSONDecodeError as error:
        raise AppleIntelligenceError(
            "Apple Intelligence returned invalid data"
        ) from error
    if result.returncode != 0 or "error" in response:
        raise AppleIntelligenceError(str(response.get("error", "model request failed")))

    category = response.get("category")
    proposed_name = response.get("proposed_name")
    confidence = response.get("confidence")
    if not isinstance(category, str):
        raise AppleIntelligenceError("Apple Intelligence returned an invalid category")
    normalized_category = _normalize_category(category, categories)
    if normalized_category is None:
        raise AppleIntelligenceError("Apple Intelligence returned an invalid category")
    response["category"] = normalized_category
    if not isinstance(proposed_name, str) or not proposed_name.strip():
        raise AppleIntelligenceError("Apple Intelligence returned an invalid filename")
    if not isinstance(confidence, (int, float)) or not 0 <= confidence <= 1:
        raise AppleIntelligenceError(
            "Apple Intelligence returned an invalid confidence"
        )
    if Path(proposed_name).name != proposed_name:
        raise AppleIntelligenceError("Apple Intelligence returned an unsafe filename")
    original_suffix = Path(filename).suffix
    proposed_suffix = Path(proposed_name).suffix
    if original_suffix and not proposed_suffix:
        proposed_name = f"{proposed_name}{original_suffix}"
        response["proposed_name"] = proposed_name
    elif original_suffix and proposed_suffix.casefold() != original_suffix.casefold():
        raise AppleIntelligenceError("Apple Intelligence changed the file extension")
    elif not original_suffix and proposed_suffix:
        raise AppleIntelligenceError("Apple Intelligence invented a file extension")
    if proposed_name in {".", ".."} or any(
        unicodedata.category(character) == "Cc" for character in proposed_name
    ):
        raise AppleIntelligenceError("Apple Intelligence returned an unsafe filename")
    if len(proposed_name) > 255:
        raise AppleIntelligenceError(
            "Apple Intelligence returned an excessively long filename"
        )
    return response
