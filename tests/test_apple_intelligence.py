import json
import subprocess
from pathlib import Path

import pytest

import downloads_organizer.apple_intelligence as ai


def test_check_is_unavailable_off_macos(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ai.platform, "system", lambda: "Linux")

    status = ai.check_apple_intelligence()

    assert not status.available
    assert status.reason == "Apple Intelligence is only available on macOS"


def test_configured_helper_is_checked_first(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    configured = tmp_path / "configured-helper"
    configured.touch()
    monkeypatch.setenv("DLO_FOUNDATION_MODEL_HELPER", str(configured))

    assert ai._helper_candidates()[0] == configured


def test_suggestion_accepts_markdown_wrapped_json(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    helper = tmp_path / "helper"
    helper.touch()
    monkeypatch.setattr(ai, "_helper_candidates", lambda: [helper])
    payload = {
        "category": "document",
        "proposed_name": "report.pdf",
        "confidence": 0.9,
        "reason": "PDF document",
    }
    monkeypatch.setattr(
        ai.subprocess,
        "run",
        lambda *args, **kwargs: subprocess.CompletedProcess(
            args, 0, f"```json\n{json.dumps(payload)}\n```\n", ""
        ),
    )

    assert (
        ai.suggest_file_action("report-final.pdf", ["document"], {"size_bytes": 10})[
            "category"
        ]
        == "document"
    )


def test_suggestion_normalizes_known_category_display_label(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    helper = tmp_path / "helper"
    helper.touch()
    monkeypatch.setattr(ai, "_helper_candidates", lambda: [helper])
    payload = {
        "category": "Code Files",
        "proposed_name": "script.py",
        "confidence": 1,
    }
    monkeypatch.setattr(
        ai.subprocess,
        "run",
        lambda *args, **kwargs: subprocess.CompletedProcess(
            args, 0, json.dumps(payload), ""
        ),
    )

    result = ai.suggest_file_action("script.py", ["document", "code"])

    assert result["category"] == "code"


@pytest.mark.parametrize(
    "payload",
    [
        {"category": "unknown", "proposed_name": "x.pdf", "confidence": 1},
        {"category": "document", "proposed_name": "../x.pdf", "confidence": 1},
        {"category": "document", "proposed_name": "x.pdf", "confidence": 2},
        {"category": "document", "proposed_name": "x\n.pdf", "confidence": 1},
    ],
)
def test_suggestion_rejects_unsafe_or_invalid_output(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, payload: dict[str, object]
) -> None:
    helper = tmp_path / "helper"
    helper.touch()
    monkeypatch.setattr(ai, "_helper_candidates", lambda: [helper])
    monkeypatch.setattr(
        ai.subprocess,
        "run",
        lambda *args, **kwargs: subprocess.CompletedProcess(
            args, 0, json.dumps(payload), ""
        ),
    )

    with pytest.raises(ai.AppleIntelligenceError):
        ai.suggest_file_action("report.pdf", ["document"])


def test_suggestion_restores_missing_original_extension(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    helper = tmp_path / "helper"
    helper.touch()
    monkeypatch.setattr(ai, "_helper_candidates", lambda: [helper])
    payload = {
        "category": "document",
        "proposed_name": "clean-report",
        "confidence": 0.9,
    }
    monkeypatch.setattr(
        ai.subprocess,
        "run",
        lambda *args, **kwargs: subprocess.CompletedProcess(
            args, 0, json.dumps(payload), ""
        ),
    )

    result = ai.suggest_file_action("report.pdf", ["document"])

    assert result["proposed_name"] == "clean-report.pdf"


def test_suggestion_rejects_changed_extension(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    helper = tmp_path / "helper"
    helper.touch()
    monkeypatch.setattr(ai, "_helper_candidates", lambda: [helper])
    payload = {
        "category": "document",
        "proposed_name": "report.txt",
        "confidence": 0.9,
    }
    monkeypatch.setattr(
        ai.subprocess,
        "run",
        lambda *args, **kwargs: subprocess.CompletedProcess(
            args, 0, json.dumps(payload), ""
        ),
    )

    with pytest.raises(ai.AppleIntelligenceError, match="extension"):
        ai.suggest_file_action("report.pdf", ["document"])


def test_suggestion_rejects_invented_extension(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    helper = tmp_path / "helper"
    helper.touch()
    monkeypatch.setattr(ai, "_helper_candidates", lambda: [helper])
    payload = {
        "category": "document",
        "proposed_name": "README.txt",
        "confidence": 0.9,
    }
    monkeypatch.setattr(
        ai.subprocess,
        "run",
        lambda *args, **kwargs: subprocess.CompletedProcess(
            args, 0, json.dumps(payload), ""
        ),
    )

    with pytest.raises(ai.AppleIntelligenceError, match="invented"):
        ai.suggest_file_action("README", ["document"])
