from pathlib import Path

from downloads_organizer import file_context


def test_collect_file_context_includes_basic_file_facts(tmp_path: Path) -> None:
    path = tmp_path / "report.pdf"
    path.write_bytes(b"hello")

    context = file_context.collect_file_context(path)

    assert context["filename"] == "report.pdf"
    assert context["extension"] == ".pdf"
    assert context["size_bytes"] == 5
    assert "modified_at" in context
    assert "created_at" in context


def test_collect_file_context_detects_common_file_signatures(tmp_path: Path) -> None:
    path = tmp_path / "mislabeled.txt"
    path.write_bytes(b"%PDF-1.7\n")

    context = file_context.collect_file_context(path)

    assert context["detected_format"] == "pdf"


def test_collect_file_context_omits_unavailable_spotlight_metadata(
    tmp_path: Path, monkeypatch
) -> None:
    path = tmp_path / "song.mp3"
    path.write_bytes(b"audio")
    monkeypatch.setattr(file_context.platform, "system", lambda: "Linux")

    context = file_context.collect_file_context(path)

    assert "indexed_text" not in context
    assert context["mime_type"] == "audio/mpeg"


def test_spotlight_metadata_is_bounded_and_failure_safe(
    tmp_path: Path, monkeypatch
) -> None:
    path = tmp_path / "document.pdf"
    path.write_bytes(b"pdf")
    monkeypatch.setattr(file_context.platform, "system", lambda: "Darwin")

    class Result:
        returncode = 0
        stdout = "(null)\n(null)\n(null)\n(null)\n(null)\n(null)\n" + ("x" * 10000)

    monkeypatch.setattr(
        file_context.subprocess, "run", lambda *args, **kwargs: Result()
    )

    metadata = file_context._spotlight_metadata(path)

    assert len(metadata["indexed_text"]) == 6000


def test_first_page_text_is_optional_and_bounded(tmp_path: Path, monkeypatch) -> None:
    path = tmp_path / "document.pdf"
    path.write_bytes(b"pdf")

    class Result:
        returncode = 0
        stdout = "title " * 2000

    monkeypatch.setattr(
        file_context.subprocess, "run", lambda *args, **kwargs: Result()
    )

    text = file_context._first_page_text(path)

    assert text is not None
    assert len(text) == 6000
