from pathlib import Path

DEFAULT_DOWNLOADS_DIR = Path.home() / "Downloads"

DEFAULT_IGNORED_FILES: set[str] = {
    ".DS_Store",
    ".localized",
    "desktop.ini",
    "Thumbs.db",
}

# Browser and download-manager suffixes for downloads that may still be in
# progress or resumable. Match these against the end of the full filename.
DEFAULT_IGNORED_FILE_SUFFIXES: tuple[str, ...] = (
    ".crdownload",
    ".download",
    ".opdownload",
    ".part",
)
