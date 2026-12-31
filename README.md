<div align="center">

<p align="center">
  <img src="assets/github-header.svg" alt="Downloads Organizer — fast, private, offline file organization with quiet scheduling and optional Apple Intelligence" width="100%">
</p>

# Downloads Organizer

> **My lightweight, privacy-first file organizer for any folder.**

[![Python](https://img.shields.io/badge/Python-3.13+-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://python.org)
[![License](https://img.shields.io/badge/License-MIT-blue.svg?style=for-the-badge)](LICENSE)
[![Platform](https://img.shields.io/badge/Platform-macOS%20%7C%20Linux%20%7C%20Windows-lightgrey?style=for-the-badge)](#-quick-start)
[![Privacy](https://img.shields.io/badge/Privacy-100%25%20Offline-success?style=for-the-badge)](#-privacy-first-offline-only-design)
[![Stars](https://img.shields.io/github/stars/a-endari/downloads-organizer?style=for-the-badge)](https://github.com/a-endari/downloads-organizer/stargazers)
[![PyPI](https://img.shields.io/pypi/v/ae-dlo?style=for-the-badge&logo=pypi&logoColor=white)](https://pypi.org/project/ae-dlo/)
[![CI](https://img.shields.io/github/actions/workflow/status/a-endari/downloads-organizer/ci.yml?style=for-the-badge&logo=github-actions&logoColor=white)](https://github.com/a-endari/downloads-organizer/actions)

</div>


---

## Table of Contents

- [Demo](#demo)
- [Why Download This?](#why-download-this)
- [What Gets Sorted](#what-gets-sorted)
- [Installation](#-installation)
- [Quick Start](#-quick-start)
- [Scheduling](#scheduling)
- [Privacy-First, Offline-Only Design](#-privacy-first-offline-only-design)
- [Optional Apple Offline AI](#-optional-apple-offline-ai)
- [Configuration](#configuration)
- [License](#license)

---

## Demo

Here is `downloads-organizer` in action. It runs locally, stays quiet unless
you ask for output, and can be scheduled through the operating system without
leaving a background daemon running:

![Downloads Organizer demo](https://raw.githubusercontent.com/a-endari/downloads-organizer/main/demo/demo.gif)

_This demo terminal recording was created using [VHS](https://github.com/charmbracelet/vhs) by Charm._

---

## Why Download This?

I built this because my own Downloads folder was a mess — hundreds of PDFs, screenshots, installers, and code files all mixed together. I wanted something that:

- **Just works** — one command: `dlo organize`
- **Works anywhere** — organize Downloads, Desktop, project folders, or any path you provide
- **Feels at home in the terminal** — clear summaries and previews, with no background daemon
  - **Respects my privacy** — zero network calls, zero telemetry, and optional local AI only
- **Handles macOS apps correctly** — treats `.app` bundles as single files
- **Lets me customize** — simple TOML config when I want it, sensible defaults when I don't

The terminal UI uses [Rich](https://github.com/Textualize/rich) for readable
panels, tables, and status messages. This branch favors a small dependency
footprint over a strict zero-dependency rule: Rich is the sole runtime
presentation dependency, while file classification and file operations remain
independent, local, and deterministic.

No subscriptions, no cloud, no telemetry, and no hidden background service.
Just a clean folder under your control.

### At a glance

- **Private by default:** classification and file operations stay on your device.
- **Fast and quiet:** deterministic rules finish quickly and scheduled runs do not interrupt your workflow.
- **Offline AI is optional:** on supported Macs, Apple Intelligence can suggest names and categories locally; it is never required for normal organization.
- **Schedule when you want:** use the operating system scheduler while `dlo` itself remains a foreground command, not a daemon.

---

## What Gets Sorted

I included these 9 default categories and made them customizable through the config:

| Category      | Default Folder                  | Common Extensions                                                     |
| ------------- | ------------------------------- | --------------------------------------------------------------------- |
| 📄 Documents  | `Documents`                     | `.pdf`, `.doc`, `.docx`, `.xlsx`, `.pptx`, `.txt`, `.md`, `.csv`      |
| 🖼️ Pictures   | `Pictures`                      | `.jpg`, `.png`, `.webp`, `.gif`, `.heic`, `.avif`, `.svg`             |
| 🎵 Audio      | `Audio`                         | `.mp3`, `.wav`, `.flac`, `.aac`, `.m4a`, `.ogg`                       |
| 🎬 Video      | `Video`                         | `.mp4`, `.mkv`, `.mov`, `.webm`, `.avi`, `.m4v`                       |
| 💻 Code       | `Code`                          | `.py`, `.js`, `.ts`, `.html`, `.css`, `.json`, `.toml`, `.cpp`, `.rs` |
| ⚙️ Programs   | `Programs`                      | `.exe`, `.dmg`, `.pkg`, `.deb`, `.app`, `.msi`, `.apk`                |
| 📦 Compressed | `Compressed`                    | `.zip`, `.tar`, `.gz`, `.7z`, `.rar`, `.bz2`, `.iso`                  |
| 📚 Ebooks     | `Ebooks`                        | `.epub`, `.mobi`, `.azw`, `.azw3`, `.fb2`                             |
| 📁 Other      | `Other Files` / `Other Folders` | Everything else                                                       |

> 💡 **Customizable:** I made folder names, categories, and classification rules configurable. See [Configuration](#configuration).

---

## 🚀 Installation

I recommend [pipx](https://pipx.pypa.io/) because it installs the app in an
isolated environment. Copy and paste the block for the operating system in use.

### macOS

```bash
brew install pipx
pipx ensurepath
pipx install ae-dlo
```

### Linux (Ubuntu or Debian)

```bash
sudo apt update
sudo apt install -y pipx
pipx ensurepath
pipx install ae-dlo
```

For other Linux distributions, install `pipx` with the distribution's package
manager, then run `pipx ensurepath` and `pipx install ae-dlo`.

### Windows (PowerShell)

```powershell
py -m pip install --user pipx
py -m pipx ensurepath
py -m pipx install ae-dlo
```

The `ae-dlo` package installs three command names: `dlo`, `downloads-organizer`,
and `ae-dlo`. I use `dlo` below because it is the shortest. After
`pipx ensurepath`, restart the terminal if `dlo` is not recognized.

### Install from source (Development)

```bash
git clone https://github.com/a-endari/downloads-organizer.git
cd downloads-organizer
pip install -e .
```

---

## 📖 Quick Start

> **I built `dlo` to organize any folder**, not only the Downloads folder. Add a
> folder path after `dlo organize` to organize that location. With no path, the
> command uses `downloads_directory` from the config (default: `~/Downloads`).
> You can change that setting so plain `dlo organize` targets a different folder.

```bash
# Show a summary of the configured folder
dlo

# Preview organization of the configured folder
dlo organize --preview

# Organize the configured folder
dlo organize

# Organize a different folder (quote paths that contain spaces)
dlo organize "~/Desktop/Incoming Files"

# Organize specific categories only
dlo organize --only Documents
dlo organize --only Code
dlo organize --only Programs

# Get help and check the installed version
dlo --help
dlo --version
```

`dlo` presents summaries, previews, and configuration details as readable
terminal panels and tables. Preview mode is labeled clearly and always lists
every planned action before any file is changed. `--verbose` is for completed
organize runs and cannot be combined with `--preview` (or its `--dry-run`
compatibility alias).

### Organize Any Folder

DLO is not restricted to Downloads. An optional directory path at the end of
`stats` or `organize` overrides the configured default:

```bash
dlo organize --preview ~/Desktop/Incoming
dlo organize --preview "/Users/me/Work/Files To Sort"
```

When no path is supplied, DLO uses `downloads_directory` from your config:

```toml
[general]
downloads_directory = "~/Downloads"
```

---

## Scheduling

`dlo` does not run a background daemon. Instead, `dlo schedule` installs a job
in the OS scheduler so organize can run automatically:

| Platform | Backend used |
| -------- | ------------ |
| macOS | `launchd` LaunchAgent |
| Linux | systemd user timer (preferred) or `cron` |
| Windows | Task Scheduler (`schtasks`) |

```bash
# Run every day at 09:00
dlo schedule enable --daily 09:00

# Run shortly after login
dlo schedule enable --on-login

# Optional: target a specific folder and clean empty category dirs
dlo schedule enable --daily 18:30 --directory ~/Downloads --clean-empty

# Inspect or remove the job
dlo schedule status
dlo schedule show
dlo schedule disable
```

## 🔒 Privacy-First, Offline-Only Design

DLO is designed to keep your files and decisions on your device:

- no telemetry;
- no cloud uploads;
- no remote classification API;
- no API keys or subscriptions;
- no background daemon;
- no network requirement for normal organization.

The standard organizer is deterministic and rule-based. It moves files only
according to your local configuration.

## 🧠 Optional Apple Offline AI

On supported Apple Intelligence Macs, DLO can use Apple’s on-device Foundation
Model to improve ambiguous categorization and suggest meaningful filenames.

The feature is:

- **Optional:** normal organization never invokes AI.
- **Offline:** requests go to the on-device Apple Foundation Model through the
  local Swift helper; no cloud API is contacted.
- **Free:** there is no API key, subscription, usage meter, or third-party model
  service.
- **Private:** only local filenames, metadata, and optional extracted text are
  provided to the on-device model. Nothing is sent to DLO or a remote service.
- **Safe by design:** existing rules remain the fallback, preview mode is available,
  file extensions are protected, collisions do not overwrite files, and low-
  confidence or invalid suggestions are skipped.

Check availability:

```bash
dlo ai status
```

Preview selective AI assistance:

```bash
dlo organize --ai --preview
```

Use AI for every file explicitly (slower):

```bash
dlo organize --ai-all --preview
```

The default `--ai` mode asks AI only about ambiguous, generic, unknown, or
evidence-rich filenames. It may use local file metadata, file signatures, and
available first-page PDF text. It does not send content over the network.

Schedules can opt in as well:

```bash
dlo schedule enable --daily 09:00 --ai
```

Apple Foundation Models are not available on Windows or Linux. On unsupported
systems, normal rule-based organization remains available and AI is not
advertised or scheduled. If you do not explicitly use `--ai` or `--ai-all`, the
Apple model is never invoked, even on a supported Mac.

---

## Configuration

You can customize folder names, add ignore rules, or create categories in a TOML config file.

**Config file locations:**

- **macOS/Linux:** `~/.config/downloads-organizer/config.toml`
- **Windows:** `%APPDATA%\downloads-organizer\config.toml`

Open the config with `dlo config --edit`, then set the default directory under
`[general]`:

**Quick example:**

```toml
[general]
# This is the default target for `dlo organize` when no path is given.
downloads_directory = "~/Work/Incoming"

[ignore]
files = [".DS_Store", "desktop.ini", ".gitkeep"]
directories = ["In_Progress", "Keep_Here"]

[categories.documents]
folder = "My Documents"
```

📖 **Full documentation:** [Configuration Guide](docs/configuration.md)

---

## Privacy & Philosophy

- **A small, deliberate dependency footprint** — Rich improves terminal readability; it does not make decisions about files or handle file operations.
- **100% offline** — I make no network calls; filenames stay on the local machine.
- **Deterministic by default** — Without `--ai`, `tax_return_2024.pdf` is classified by local rules. No hallucinations, no surprises.
- **No telemetry** — No usage tracking, no analytics, no phone-home.
- **Safe by default** — Always preview with `--preview` first (`--dry-run` remains supported as an alias).
- **Open source** — I make the code available to read, audit, and fork.

I built this for myself because every other tool either phoned home, required a subscription, or tried to be "smart" with AI. My tool does one thing well.

---

## License

---

I release this project under the MIT License. See [LICENSE](LICENSE) for details.

---

<div align="center">

### Created by [A. Endari](https://github.com/a-endari)

[⭐ Star on GitHub](https://github.com/a-endari/downloads-organizer) • [🐛 Report Issue](https://github.com/a-endari/downloads-organizer/issues) • [💬 Start Discussion](https://github.com/a-endari/downloads-organizer/discussions)

</div>
