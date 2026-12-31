"""Runtime detection for Apple's on-device Foundation Model on macOS."""

from __future__ import annotations

import platform
import subprocess
from pathlib import Path


class AppleIntelligenceStatus:
    def __init__(self, available: bool, reason: str | None = None) -> None:
        self.available = available
        self.reason = reason


def _helper_candidates() -> list[Path]:
    project_root = Path(__file__).resolve().parents[2]
    helper = project_root / "native" / "dlo-foundation-model" / ".build" / "debug" / "dlo-foundation-model"
    return [helper]


def check_apple_intelligence() -> AppleIntelligenceStatus:
    """Check Apple Foundation Models without invoking a model request."""
    if platform.system() != "Darwin":
        return AppleIntelligenceStatus(False, "Apple Intelligence is only available on macOS")

    helper = next((path for path in _helper_candidates() if path.is_file()), None)
    if helper is None:
        return AppleIntelligenceStatus(False, "Apple Intelligence helper is not installed")

    try:
        result = subprocess.run(
            [str(helper), "--availability"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return AppleIntelligenceStatus(False, "Apple Intelligence availability check failed")

    output = result.stdout.strip()
    if output == "available":
        return AppleIntelligenceStatus(True)
    if output.startswith("unavailable:"):
        return AppleIntelligenceStatus(False, output.removeprefix("unavailable:"))
    return AppleIntelligenceStatus(False, "Apple Intelligence availability is unknown")
