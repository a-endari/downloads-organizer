# 📂 Downloads Organizer: Comprehensive User Manual

Welcome to the official manual for **Downloads Organizer**, a lightweight, high-performance, privacy-first command-line utility designed to clean up and structure your `Downloads` directory automatically.

---

## 1. Architecture & Design Principles

Downloads Organizer is engineered around absolute reliability, transparency, and speed:

- **Small, deliberate dependency footprint:** Rich formats terminal output. File classification and file operations use Python’s standard library (`shutil`, `pathlib`, `argparse`, `tomllib`, etc.); Rich does not make file decisions.
- **Deterministic Rules:** Uses explicit rules (extensions, exact names, glob patterns, and regular expressions) rather than unpredictable heuristics.
- **100% Offline & Private:** Zero network telemetry or cloud API dependencies; all file operations execute locally on your machine.
- **Optional Apple Intelligence:** On supported Macs, `--ai` can use Apple’s on-device Foundation Model locally. It is free, requires no API key, and is never invoked unless explicitly enabled.
- **Bundle-Aware:** Automatically treats system directory packages (such as macOS `.app`, `.bundle`, or `.framework`) as single files rather than treating them as folders to be unpacked or sorted internally.

---

## 2. Installation & Requirements

### Requirements

- **Python Version:** Python 3.13 or higher.
- **Operating Systems:** macOS, Linux, and Windows.

### Installation Steps

Clone the repository and install it locally in editable mode:

```bash
git clone [https://github.com/a-endari/downloads-organizer.git](https://github.com/a-endari/downloads-organizer.git)
cd downloads-organizer
pip install -e .

```

---

## 3. Command-Line Interface (CLI) Reference

The core command structure follows:

```bash
downloads-organizer [command] [directory] [options]

```

(Note: If you run `downloads-organizer` with a directory path or no arguments at all, it implicitly defaults to the `stats` command).

### Commands

#### `stats [directory]`

Analyzes the target directory, aggregates file counts by category, and prints a summary breakdown without making any disk modifications.

- **Default Directory:** `~/Downloads` (or whatever `downloads_directory` is set to in your config).

#### `organize [directory] [options]`

Scans the target directory, evaluates rules, calculates destination paths, handles filename collision increments, and executes the file moves.

**Available Flags & Options:**

- `--dry-run`: Shows a full action table under a clear **DRY RUN — NO CHANGES WILL BE MADE** header. It never alters files or folders and is always detailed, so do not combine it with `--verbose`.

The stats command and organize preview show Rich panels and tables. A normal
organize run shows a concise summary; use `--verbose` to include the per-file
actions grouped by destination folder. Files going to the same folder share a
color, with status markers for moves and duplicate skips. `--verbose` applies
only to actual organize runs.

- `-v`, `--verbose`: Displays a compact, destination-grouped list of completed actions. Long filenames are shortened according to `truncate_length`.

- `--only <category>`: Limits the operation or empty directory cleanup to a single specified category (accepts either the stable internal category key like `ebook` or the display folder name like `Ebooks`).

- `--clean-empty`: Cleans up empty category directories post-organization (or during a dry-run preview) while respecting `--only` filters.

- `--ai`: Uses the available local Apple Foundation Model only for ambiguous or generic files. It can use safe local metadata and optional first-page PDF text to suggest a category and meaningful filename.

- `--ai-all`: Sends every file through the local model. This is slower and is intended for explicit experimentation.

AI suggestions are always validated. Existing rules are the fallback; invalid,
unsafe, low-confidence, or conflicting suggestions are skipped. Extensions are
preserved, files are not overwritten, and `--dry-run` previews all proposed
changes.

#### `ai status`

Checks whether Apple’s on-device Foundation Model is available without making a
generation request:

```bash
dlo ai status
```

The Apple AI provider is macOS-only. Windows and Linux continue to support the
normal deterministic organizer.

#### `config [options]`

Manages configuration file generation and editing.

Configuration status, paths, and effective settings are displayed with the
same terminal panels and tables.

- `-I`, `--init`: Copies the default template configuration into your system's appropriate config directory.

- `-e`, `--edit`: Automatically locates or initializes your `config.toml` and opens it in your preferred editor (`EDITOR` environment variable, falling back to `nvim`, `vim`, `nano`, `code`, or `notepad`).

#### `schedule enable|status|show|disable`

Installs an operating-system scheduler entry that runs `organize` without a
background daemon. The command uses a macOS LaunchAgent, a Linux systemd user
timer (with cron fallback), or Windows Task Scheduler. The installed command
uses the active package's console script, so schedules continue to work after
installation from PyPI.

```bash
downloads-organizer schedule enable --daily 09:00
downloads-organizer schedule enable --on-login --directory ~/Downloads
downloads-organizer schedule status
downloads-organizer schedule disable
```

Use `--clean-empty` with `enable` to remove empty category directories after a
scheduled organize run. Daily times use 24-hour `HH:MM` notation.
Use `--ai` to opt into local Apple AI, or `--ai-all` for every file. AI schedule
installation is rejected when Apple Intelligence is unavailable.

---

## 4. Default Categories & File Classification

Files and directories found directly inside your download root are classified into standard categories:

| Internal Category Key | Default Folder Name | Handled File Types / Descriptions                                           |
| --------------------- | ------------------- | --------------------------------------------------------------------------- |
| `documents`           | `Documents`         | `.pdf`, `.doc`, `.docx`, `.txt`, `.xlsx`, `.pptx`, `.md`, `.csv`, etc.      |
| `pictures`            | `Pictures`          | `.jpg`, `.png`, `.webp`, `.gif`, `.heic`, `.avif`, `.svg`, etc.             |
| `audio`               | `Music`             | `.mp3`, `.wav`, `.flac`, `.aac`, `.m4a`, `.ogg`, etc.                       |
| `video`               | `Video`             | `.mp4`, `.mkv`, `.mov`, `.webm`, `.avi`, `.m4v`, etc.                       |
| `code`                | `Code`              | `.py`, `.js`, `.ts`, `.html`, `.css`, `.json`, `.toml`, `.cpp`, `.rs`, etc. |
| `programs`            | `Programs`          | `.exe`, `.dmg`, `.pkg`, `.deb`, `.app`, `.msi`, `.apk`, etc.                |
| `archives`            | `Compressed`        | `.zip`, `.tar`, `.gz`, `.7z`, `.rar`, `.bz2`, `.iso`, etc.                  |
| `ebooks`              | `Ebooks`            | `.epub`, `.mobi`, `.azw`, `.azw3`, `.fb2`, etc.                             |
| `other_files`         | `Other Files`       | Fallback category for loose files matching no specific rules                |
| `other_folders`       | `Other Folders`     | Fallback category for unexpected subdirectories                             |

---

## 5. Configuration, Custom Rules, & Precedence

You can fully customize categories, rules, and ignore lists by editing your local `config.toml` file.

### Configuration Paths

- **macOS / Linux:** `~/.config/downloads-organizer/config.toml`

- **Windows:** `%APPDATA%\downloads-organizer\config.toml`

### Rule Evaluation Precedence

When multiple matching rules conflict, the engine evaluates them in strict order of specificity (highest priority first):

1. **Exact Filename Rules** (`[rules.filenames]`)

2. **Regular Expression Rules** (`[rules.regex]`)

3. **Glob / Pattern Rules** (`[rules.patterns]`)

4. **File Extension Rules** (`[rules.extensions]`)

5. **Fallback Default** (`other_files` / `other_folders`)

### Collision Handling

If a destination file already exists with the same name and identical contents, the incoming copy is skipped as a duplicate. If the contents differ, Downloads Organizer avoids overwriting the existing file by appending an incremental numeric suffix (e.g., `document (1).pdf`, `document (2).pdf`).

### Default Ignored Files & Directories

Certain operating system artifacts are ignored automatically to prevent cluttering or corruption:

- **macOS:** `.DS_Store`, `.localized`

- **Windows:** `desktop.ini`, `Thumbs.db`

You can add custom files or directories to skip inside the `[ignore]` block of your configuration.

```toml
[ignore]
files = [".DS_Store", "custom-lock.lock"]
directories = ["ActiveProjects", "DoNotTouch"]

```

---

## 6. Example Configuration File (`config.toml`)

```toml
[general]
downloads_directory = "~/Downloads"
truncate_length = 45

[categories.games]
folder = "Games"

[ignore]
files = [".DS_Store", "desktop.ini"]
directories = ["KeepSafe"]

[rules.extensions]
".game" = "games"

[rules.filenames]
"README" = "code"

[rules.patterns]
"invoice-*.pdf" = "documents"

[rules.regex]
"^IMG_[0-9]{4,6}\\.jpg$" = "pictures"

```
