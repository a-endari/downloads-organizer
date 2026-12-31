import filecmp
import re
import shutil
from collections.abc import Callable, Iterator
from pathlib import Path

from .apple_intelligence import AppleIntelligenceError, suggest_file_action
from .config import Config, load_config
from .constants import DEFAULT_IGNORED_FILE_SUFFIXES, DEFAULT_IGNORED_FILES
from .file_context import collect_file_context
from .models import Category, MoveResult, ScanResult
from .rules import PACKAGE_EXTENSIONS, FileCategorizer


class DownloadsOrganizer:
    """Scan directories and determine where files belong."""

    def __init__(
        self,
        source_directory: Path,
        config: Config | None = None,
    ) -> None:
        self.source_directory = source_directory
        self.config = config or load_config()
        self.categorizer = FileCategorizer(self.config.rules)

    @staticmethod
    def _is_package(path: Path) -> bool:
        """Return True if the path is a filesystem package treated as a file."""
        return path.suffix.lower() in PACKAGE_EXTENSIONS

    @staticmethod
    def _is_incomplete_download(path: Path) -> bool:
        """Return True for browser files that may still be downloading."""
        name = path.name.casefold()
        return name.endswith(DEFAULT_IGNORED_FILE_SUFFIXES)

    def _iter_folders(self) -> Iterator[Path]:
        """Yield directories that should be moved."""
        known_folder_names = set(self.config.categories.values())

        for item in self.source_directory.iterdir():
            if self._is_incomplete_download(item):
                continue

            if not item.is_dir():
                continue

            if self._is_package(item):
                continue

            if item.name in self.config.ignored_directories:
                continue

            if item.name in known_folder_names:
                continue

            yield item

    def _iter_files(self) -> Iterator[Path]:
        """Yield files from the source directory."""

        for item in self.source_directory.iterdir():
            if self._is_incomplete_download(item):
                continue

            if item.is_dir() and not self._is_package(item):
                continue

            if item.name in self.config.ignored_files:
                continue

            yield item

    def _is_effectively_empty(self, directory: Path) -> bool:
        """Return True if a directory contains no meaningful user content."""
        return all(item.name in DEFAULT_IGNORED_FILES for item in directory.iterdir())

    @staticmethod
    def _should_use_ai(path: Path, category: str) -> bool:
        """Use AI for unknown or plausibly ambiguous/generic filenames only."""
        if category == Category.OTHER.key:
            return True
        stem = path.stem.casefold()
        generic = (
            "download",
            "untitled",
            "unknown",
            "copy",
            "scan",
            "screenshot",
            "track",
            "recording",
            "lecture",
            "report",
            "invoice",
            "resume",
            "manual",
            "proposal",
            "contract",
            "budget",
            "warranty",
            "receipt",
            "letter",
            "meeting",
            "annual",
        )
        if any(token in stem for token in generic):
            return True
        return bool(re.fullmatch(r"[a-f0-9]{8,}|\d{8,}([_-]\d+)*", stem))

    def empty_category_directories(
        self,
        *,
        only: str | None = None,
    ) -> list[Path]:
        """Return empty configured category directories."""
        empty_directories: list[Path] = []

        for key, folder_name in self.config.categories.items():
            if only is not None and key != only and folder_name != only:
                continue

            directory = self.source_directory / folder_name

            if directory.is_dir() and self._is_effectively_empty(directory):
                empty_directories.append(directory)

        return empty_directories

    def clean_empty_category_directories(
        self,
        *,
        only: str | None = None,
    ) -> list[Path]:
        """Remove empty configured category directories."""
        empty_directories = self.empty_category_directories(only=only)

        for directory in empty_directories:
            for item in directory.iterdir():
                if item.name in DEFAULT_IGNORED_FILES:
                    item.unlink()

            directory.rmdir()

        return empty_directories

    def scan(
        self,
        *,
        ai: bool = False,
        ai_all: bool = False,
        progress: Callable[[int, int, Path], None] | None = None,
    ) -> list[ScanResult]:
        """Scan the directory and return categorized files."""

        results: list[ScanResult] = []

        files = list(self._iter_files())
        folders = list(self._iter_folders())
        total = len(files) + len(folders)
        processed = 0

        for item in files:
            category = self.categorizer.get_category(item)
            proposed_name = None
            confidence = None
            ai_error = None
            ai_reason = None
            if ai and (ai_all or self._should_use_ai(item, category)):
                try:
                    before = item.stat()
                    suggestion = suggest_file_action(
                        item.name,
                        list(self.config.categories.keys()),
                        collect_file_context(item),
                    )
                    after = item.stat()
                    if (
                        before.st_mtime_ns != after.st_mtime_ns
                        or before.st_size != after.st_size
                    ):
                        raise AppleIntelligenceError("file changed during AI analysis")
                    suggestion_confidence = float(suggestion["confidence"])
                    if suggestion_confidence < self.config.ai_confidence_threshold:
                        raise AppleIntelligenceError(
                            "AI confidence below "
                            f"{self.config.ai_confidence_threshold:.2f}"
                        )
                    category = str(suggestion["category"])
                    proposed_name = str(suggestion["proposed_name"])
                    confidence = suggestion_confidence
                    ai_reason = str(suggestion.get("reason", ""))[:240] or None
                except AppleIntelligenceError as error:
                    ai_error = str(error)

            results.append(
                ScanResult(
                    source=item,
                    category=category,
                    proposed_name=proposed_name,
                    confidence=confidence,
                    ai_reason=ai_reason,
                    ai_error=ai_error,
                )
            )
            processed += 1
            if progress is not None:
                progress(processed, total, item)

        for folder in folders:
            results.append(
                ScanResult(
                    source=folder,
                    category=Category.OTHER_FOLDERS,
                )
            )
            processed += 1
            if progress is not None:
                progress(processed, total, folder)
        return results

    def _get_category_directory(self, category: str) -> Path:
        """Return the directory for a category key."""

        folder_name = self.config.categories.get(category, category)
        return self.source_directory / folder_name

    @staticmethod
    def _ensure_directory(directory: Path) -> None:
        """Create a directory if it does not already exist."""
        directory.mkdir(exist_ok=True)

    def _get_destination_path(self, result: ScanResult) -> Path:
        destination = self._get_category_directory(result.category)
        candidate = destination / (result.proposed_name or result.source.name)

        if not candidate.exists():
            return candidate

        # If both paths are files with identical bytes, retain the existing
        # destination and mark the incoming copy as a duplicate.
        if (
            result.source.is_file()
            and candidate.is_file()
            and filecmp.cmp(result.source, candidate, shallow=False)
        ):
            return candidate

        stem = Path(candidate.name).stem
        suffix = Path(candidate.name).suffix

        counter = 1

        while True:
            candidate = destination / f"{stem} ({counter}){suffix}"

            if not candidate.exists():
                return candidate

            counter += 1

    def plan_moves(
        self,
        *,
        only: str | None = None,
        ai: bool = False,
        ai_all: bool = False,
        progress: Callable[[int, int, Path], None] | None = None,
    ) -> list[MoveResult]:
        """
        Work out where each file and folder would end up, without moving anything.

        Useful for previewing a run (e.g. a --dry-run flag) before committing
        to it. Pass `only` to preview a single category in isolation.
        """

        results = self.scan(ai=ai, ai_all=ai_all, progress=progress)

        move_results: list[MoveResult] = []

        for result in results:
            if only is not None and result.category != only:
                continue
            destination_path = self._get_destination_path(result)

            move_results.append(
                MoveResult(
                    source=result.source,
                    destination=destination_path,
                    category=result.category,
                    duplicate=(
                        destination_path.exists()
                        and result.source.is_file()
                        and destination_path.is_file()
                        and filecmp.cmp(result.source, destination_path, shallow=False)
                    ),
                    ai_reason=None,
                    confidence=result.confidence,
                    ai_error=result.ai_error,
                )
            )

        return move_results

    def organize(
        self,
        only: str | None = None,
        *,
        clean_empty: bool = False,
        ai: bool = False,
        ai_all: bool = False,
        progress: Callable[[int, int, Path], None] | None = None,
    ) -> list[MoveResult]:
        """
        Move files and folders into their category directories.

        Plans the moves the same way plan_moves() does, then actually performs
        them on disk, creating destination folders as needed. Pass `only` to
        organize a single category and leave everything else untouched.
        """

        move_results = self.plan_moves(
            only=only, ai=ai, ai_all=ai_all, progress=progress
        )

        for move in move_results:
            if move.duplicate:
                move.source.unlink()
                continue
            self._ensure_directory(move.destination.parent)
            shutil.move(
                move.source,
                move.destination,
            )

        if clean_empty:
            self.clean_empty_category_directories(only=only)

        return move_results
