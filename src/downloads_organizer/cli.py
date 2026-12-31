import argparse
import json
import shutil
import subprocess
import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from rich import box
from rich.console import Console
from rich.panel import Panel
from rich.progress import (
    BarColumn,
    Progress,
    SpinnerColumn,
    TextColumn,
    TimeRemainingColumn,
)
from rich.table import Table
from rich.text import Text

from downloads_organizer.config import (
    Config,
    default_config_path,
    edit_config,
    init_config,
    load_config,
)

from .apple_intelligence import AppleIntelligenceError, check_apple_intelligence
from .models import MoveResult
from .organizer import DownloadsOrganizer
from .schedule import ScheduleSpec
from .schedule import disable as schedule_disable
from .schedule import enable as schedule_enable
from .schedule import status as schedule_status


def get_organizer(directory: Path) -> DownloadsOrganizer:
    directory = directory.expanduser()
    if not directory.exists():
        raise FileNotFoundError(f"Directory '{directory}' does not exist.")

    if not directory.is_dir():
        raise NotADirectoryError(f"'{directory}' is not a directory.")

    config = load_config()
    return DownloadsOrganizer(directory, config=config)


def _nerd_font_icons() -> dict[str, str]:
    """Use Nerd Font glyphs when the terminal host reports one installed."""
    fc_list = shutil.which("fc-list")
    if fc_list:
        try:
            fonts = subprocess.run(
                [fc_list], capture_output=True, text=True, timeout=2, check=False
            ).stdout.casefold()
            if "nerd font" in fonts or "powerline" in fonts:
                return {
                    "folder": "\uf07b",
                    "compass": "\uf05b",
                    "spark": "\uf005",
                    "brain": "\uf4a3",
                    "gear": "\uf013",
                    "shield": "\uf132",
                    "chart": "\uf080",
                    "test": "\uf00c",
                }
        except (OSError, subprocess.TimeoutExpired):
            pass
    return {
        "folder": "[folder]",
        "compass": "[path]",
        "spark": "[examples]",
        "brain": "[ai]",
        "gear": "[config]",
        "shield": "[safe]",
        "chart": "[stats]",
        "test": "[preview]",
    }


def truncate_filename(name: str, max_length: int = 45) -> str:
    """Shorten a filename in the middle without changing its extension."""
    if max_length <= 0 or len(name) <= max_length:
        return name

    suffix = Path(name).suffix
    available = max_length - len(suffix) - 3

    if available <= 0:
        return name[:max_length]

    left_length = available // 2
    right_length = available - left_length

    return f"{name[:left_length]}...{name[-right_length - len(suffix) : -len(suffix)]}{suffix}"


def handle_stats(directory: Path, *, json_output: bool = False) -> None:
    """Display a summary of files in the selected directory."""
    organizer = get_organizer(directory)
    results = organizer.scan()

    category_counts: dict[str, int] = {}

    for result in results:
        category_counts[result.category] = category_counts.get(result.category, 0) + 1

    if json_output:
        print(
            json.dumps(
                {
                    "directory": str(directory.expanduser().resolve()),
                    "files": len(results),
                    "categories": category_counts,
                },
                sort_keys=True,
            )
        )
        return

    console = Console()
    icons = _nerd_font_icons()
    ai_status = check_apple_intelligence()
    count = len(results)
    noun = "file" if count == 1 else "files"
    resolved_directory = str(directory.expanduser().resolve())
    summary = f"{count} {noun} · SAFE · LOCAL · DETERMINISTIC"
    title = f"{icons['chart']} DLO · STATS"
    # Keep the summary panel comfortable to read.  Rich otherwise sizes it
    # only from the path, which makes short paths look cramped.
    panel_width = min(
        console.width - 2,
        max(44, len(resolved_directory) + 4, len(summary) + 4, len(title) + 4),
    )

    console.print(
        Panel(
            Text.assemble(
                (resolved_directory, "dim"),
                ("\n", ""),
                (summary, "dim"),
            ),
            title=f"[bold cyan]{icons['chart']} DLO[/bold cyan] [dim]·[/dim] [bold]STATS[/bold]",
            border_style="cyan",
            expand=False,
            width=panel_width,
        )
    )

    if not results:
        console.print("[green]Nothing to organize. Your folder is clean![/green]")
        return

    table = Table(
        title="Files by category",
        header_style="bold cyan",
        box=box.SIMPLE_HEAVY,
    )
    table.add_column("Category")
    table.add_column("Files", justify="right", style="bold")
    table.add_column("Share")

    for category, count in sorted(category_counts.items()):
        folder = organizer.config.categories.get(category, category)
        share = count / len(results)
        filled = max(1, round(share * 8))
        bar = Text.assemble(
            ("━" * filled, "cyan"),
            ("─" * (8 - filled), "dim"),
            (f"  {share:.0%}", "dim"),
        )
        table.add_row(Text(folder, style="bold"), str(count), bar)

    console.print(table)
    console.print(
        "\n[dim]Preview changes with[/dim] [bold]dlo organize --preview[/bold]"
    )
    if ai_status.available:
        console.print(
            "[cyan]Offline AI available:[/cyan] use [bold]dlo organize --ai[/bold] "
            "for Apple Intelligence suggestions."
        )


def handle_ai_status() -> None:
    """Display local AI availability without making a model request."""
    status = check_apple_intelligence()
    if status.available:
        Console().print("[green]Apple offline AI is available.[/green]")
    else:
        Console().print(
            f"[yellow]Apple offline AI is unavailable:[/yellow] "
            f"{status.reason or 'unknown reason'}"
        )


def resolve_category(value: str, categories: dict[str, str]) -> str:
    """Resolve a user-provided category name to its internal category key."""
    normalized = value.strip().casefold()

    if normalized in categories:
        return normalized

    for key, folder in categories.items():
        if folder.casefold() == normalized:
            return key

    available = ", ".join(f"{key} ({folder})" for key, folder in categories.items())

    raise ValueError(
        f"Unknown category '{value}'. Available categories: {available}",
    )


def handle_organize(
    directory: Path,
    *,
    dry_run: bool,
    verbose: bool,
    only: str | None = None,
    clean_empty: bool = False,
    ai: bool = False,
    ai_all: bool = False,
    json_output: bool = False,
) -> None:
    organizer = get_organizer(directory)
    console = Console()
    icons = _nerd_font_icons()

    ai_status = check_apple_intelligence()
    ai = ai or ai_all
    if ai:
        if not ai_status.available:
            reason = ai_status.reason or "Apple Intelligence is unavailable"
            raise AppleIntelligenceError(reason)
    elif ai_status.available and not json_output:
        console.print(
            "[cyan]Offline AI available:[/cyan] use [bold]dlo organize --ai[/bold] "
            "for local AI suggestions."
        )

    def run_organization(progress_callback=None):
        if dry_run:
            moves = organizer.plan_moves(
                only=only, ai=ai, ai_all=ai_all, progress=progress_callback
            )
        else:
            moves = organizer.organize(
                only=only, ai=ai, ai_all=ai_all, progress=progress_callback
            )
        removed = organizer.empty_category_directories(only=only) if clean_empty else []
        if not dry_run and clean_empty:
            removed = organizer.clean_empty_category_directories(only=only)
        return moves, removed

    if ai and console.is_terminal:
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TextColumn("{task.completed}/{task.total}"),
            TimeRemainingColumn(),
            console=console,
        ) as progress:
            task_id = progress.add_task("Preparing AI suggestions", total=None)

            def update_progress(done: int, total: int, path: Path) -> None:
                progress.update(
                    task_id,
                    total=total,
                    completed=done,
                    description=f"AI: {path.name}",
                )

            move_results, empty_directories = run_organization(update_progress)
    else:
        move_results, empty_directories = run_organization()

    if not move_results and not empty_directories:
        console.print(
            Panel(
                "No files or folders to organize.",
                title=f"[bold green]{icons['test']} All clear[/bold green]",
                border_style="green",
                expand=False,
            )
        )
        return

    if not json_output:
        for move in move_results:
            if not move.ai_error:
                continue
            console.print(
                f"[yellow]AI skipped {move.source.name}:[/yellow] "
                f"{move.ai_error}; using existing rules."
            )

    ai_used = sum(move.confidence is not None for move in move_results)
    ai_fallbacks = sum(move.ai_error is not None for move in move_results)

    duplicate_count = sum(move.duplicate for move in move_results)
    move_count = len(move_results) - duplicate_count
    title = (
        "[bold yellow]DRY RUN[/bold yellow] [dim]· NO CHANGES WILL BE MADE[/dim]"
        if dry_run
        else "[bold green]ORGANIZE[/bold green] [dim]· COMPLETE[/dim]"
    )
    summary_parts = []
    if move_count:
        noun = "file" if move_count == 1 else "files"
        verb = "to move" if dry_run else "moved"
        summary_parts.append(f"{move_count} {noun} {verb}")
    if duplicate_count:
        noun = "duplicate" if duplicate_count == 1 else "duplicates"
        verb = "to skip" if dry_run else "skipped"
        summary_parts.append(f"{duplicate_count} {noun} {verb}")
    if empty_directories:
        count = len(empty_directories)
        noun = "folder" if count == 1 else "folders"
        verb = "to remove" if dry_run else "removed"
        summary_parts.append(f"{count} empty {noun} {verb}")
    if ai:
        summary_parts.append(f"AI analyzed {ai_used}, fallback {ai_fallbacks}")

    if json_output:
        print(
            json.dumps(
                {
                    "directory": str(directory.expanduser().resolve()),
                    "dry_run": dry_run,
                    "moves": [
                        {
                            "source": str(move.source),
                            "destination": str(move.destination),
                            "duplicate": move.duplicate,
                            "confidence": move.confidence,
                            "ai_error": move.ai_error,
                        }
                        for move in move_results
                    ],
                    "empty_directories": [str(path) for path in empty_directories],
                },
                sort_keys=True,
            )
        )
        return

    console.print(
        Panel(
            Text(str(directory.expanduser().resolve()), style="dim"),
            title=title,
            subtitle=" · ".join(summary_parts),
            border_style="cyan",
            expand=False,
        )
    )

    if dry_run or verbose:
        grouped_moves: dict[Path, list[MoveResult]] = {}
        for move in move_results:
            folder = move.destination.parent.relative_to(directory)
            grouped_moves.setdefault(folder, []).append(move)

        table = Table(
            title="Files by destination",
            header_style="bold cyan",
            box=box.SIMPLE,
        )
        table.add_column("Destination folder", no_wrap=True)
        table.add_column("Actions")
        group_colors = ("cyan", "blue", "magenta", "green", "yellow")

        for index, (folder, moves) in enumerate(sorted(grouped_moves.items())):
            group_color = group_colors[index % len(group_colors)]
            folder_label = Text(str(folder), style=f"bold {group_color}")
            folder_label.append(f"  ({len(moves)})", style="dim")
            actions = Text()

            for move in moves:
                if actions.plain:
                    actions.append("\n")

                source_name = truncate_filename(
                    move.source.name, organizer.config.truncate_length
                )
                if move.duplicate:
                    status = "↷ SKIP DUPLICATE"
                    status_style = "yellow"
                elif dry_run:
                    status = "→ MOVE"
                    status_style = "green"
                else:
                    status = "✓ MOVED"
                    status_style = "green"

                actions.append(status, style=f"bold {status_style}")
                actions.append("  ")
                actions.append(source_name, style=group_color)
                if move.destination.name != move.source.name:
                    destination_name = truncate_filename(
                        move.destination.name, organizer.config.truncate_length
                    )
                    actions.append(" → ", style="dim")
                    actions.append(destination_name, style=group_color)
                if move.confidence is not None:
                    actions.append(f"  [AI {move.confidence:.0%}]", style="dim")

            table.add_row(folder_label, actions)

        if grouped_moves:
            console.print(table)

        for empty_directory in empty_directories:
            action = "REMOVE" if dry_run else "REMOVED"
            console.print(
                f"[red]− {action} EMPTY[/red]  {empty_directory.relative_to(directory)}"
            )

    if dry_run:
        console.print("[dim]Preview only · no files were changed[/dim]")


def _insert_default_command(argv: list[str], commands: set[str]) -> list[str]:
    """Allow 'stats' to be omitted: bare dir/no-arg invocations imply 'stats'."""
    global_options = {"-h", "--help", "--version"}

    if argv and (argv[0] in commands or argv[0] in global_options):
        return argv

    return ["stats", *argv]


def _print_schedule_status(status) -> None:
    """Render the current schedule status with Rich panels."""
    console = Console()
    if not status.installed:
        console.print(
            Panel(
                Text.assemble(
                    ("Backend: ", "dim"),
                    (status.backend, "bold"),
                    ("\n", ""),
                    (status.details or "No schedule installed.", ""),
                ),
                title="[bold yellow]Schedule · inactive[/bold yellow]",
                border_style="yellow",
                expand=False,
            )
        )
        console.print(
            "\n[dim]Enable with[/dim] [bold]dlo schedule enable --daily 09:00[/bold]"
            " [dim]or[/dim] [bold]dlo schedule enable --on-login[/bold]"
        )
        return

    body = Text.assemble(
        ("Backend:  ", "dim"),
        (status.backend, "bold"),
        ("\nMode:     ", "dim"),
        (status.mode or "unknown", "bold"),
    )
    if status.time:
        body.append_text(Text.assemble(("\nTime:     ", "dim"), (status.time, "bold")))
    if status.command:
        body.append_text(Text.assemble(("\nCommand:  ", "dim"), (status.command, "")))
    if status.details:
        body.append_text(
            Text.assemble(("\nDetails:  ", "dim"), (status.details, "dim"))
        )

    console.print(
        Panel(
            body,
            title="[bold green]Schedule · active[/bold green]",
            border_style="green",
            expand=False,
        )
    )


def handle_schedule(args: argparse.Namespace) -> None:
    """Install, inspect, or remove the OS-level organize schedule."""
    console = Console()
    action = args.schedule_action

    try:
        if action == "enable":
            if args.ai or args.ai_all:
                ai_status = check_apple_intelligence()
                if not ai_status.available:
                    raise ValueError(
                        "Cannot enable an AI schedule: "
                        f"{ai_status.reason or 'Apple Intelligence is unavailable'}."
                    )
            if args.daily and args.on_login:
                raise ValueError("Use either --daily HH:MM or --on-login, not both.")
            if not args.daily and not args.on_login:
                raise ValueError(
                    "Specify when to run: --daily HH:MM (e.g. --daily 09:00) "
                    "or --on-login."
                )

            directory = Path(args.directory).expanduser() if args.directory else None
            if args.daily:
                spec = ScheduleSpec(
                    mode="daily",
                    time=args.daily,
                    directory=directory,
                    clean_empty=args.clean_empty,
                    ai=args.ai,
                    ai_all=args.ai_all,
                )
            else:
                spec = ScheduleSpec(
                    mode="on_login",
                    directory=directory,
                    clean_empty=args.clean_empty,
                    ai=args.ai,
                    ai_all=args.ai_all,
                )

            result = schedule_enable(spec)
            _print_schedule_status(result)
            console.print("\n[green]Schedule installed.[/green]")

        elif action == "disable":
            result = schedule_disable()
            _print_schedule_status(result)
            console.print("\n[green]Schedule removed.[/green]")

        elif action in {"status", "show"}:
            result = schedule_status()
            _print_schedule_status(result)

        else:
            raise ValueError(f"Unknown schedule action: {action}")

    except (ValueError, RuntimeError, OSError) as error:
        console.print(
            Panel(
                Text(str(error)),
                title="[bold red]Schedule error[/bold red]",
                border_style="red",
                expand=False,
            )
        )
        raise SystemExit(1) from error


def handle_config(args: argparse.Namespace) -> None:
    """Handle configuration management commands."""
    config_path = default_config_path()
    console = Console()

    if args.init:
        try:
            created_path = init_config()
        except FileExistsError as error:
            console.print(
                Panel(
                    Text(str(error)),
                    title="[yellow]Already exists[/yellow]",
                    border_style="yellow",
                    expand=False,
                )
            )
            return

        console.print(
            Panel(
                Text(str(created_path)),
                title="[bold green]Configuration created[/bold green]",
                border_style="green",
                expand=False,
            )
        )
        return

    if args.edit:
        if not config_path.exists():
            try:
                init_config()
            except FileExistsError:
                pass

        console.print(
            Panel(
                Text(str(config_path)),
                title="[bold cyan]Opening configuration[/bold cyan]",
                border_style="cyan",
                expand=False,
            )
        )
        edit_config(config_path)
        return

    if args.path:
        console.print(Text(str(config_path)))
        return

    if args.show:
        config = load_config(config_path)
        _print_config(config, config_path)
        return

    console.print(
        Panel(
            Text(str(config_path)),
            title="[bold cyan]Configuration file[/bold cyan]",
            border_style="cyan",
            expand=False,
        )
    )


def _format_category_name(key: str, categories: dict[str, str]) -> str:
    """Return the configured folder name for a category key."""
    return categories.get(key, key.replace("_", " ").title())


def _print_config(config: Config, config_path: Path) -> None:
    """Print the effective configuration in a human-readable format."""
    config_path = config_path.expanduser()
    config_exists = config_path.exists()
    console = Console()
    source = (
        "Built-in defaults + user overrides"
        if config_exists
        else "Built-in defaults (no config file found)"
    )
    console.print(
        Panel(
            Text.assemble(
                ("Config file:        ", "dim"),
                (str(config_path), ""),
                ("\nConfig file exists: ", "dim"),
                ("Yes" if config_exists else "No", "bold"),
                ("\nConfiguration:     ", "dim"),
                (source, ""),
            ),
            title="[bold cyan]Downloads Organizer - Effective Configuration[/bold cyan]",
            border_style="cyan",
            expand=False,
        )
    )

    general = Text.assemble(
        (f"Downloads directory: {config.downloads_directory}\n", ""),
        (f"Filename truncation: {config.truncate_length} characters", ""),
        (f"AI confidence threshold: {config.ai_confidence_threshold:.2f}", ""),
    )
    console.print(
        Panel(general, title="General Settings", border_style="blue", expand=False)
    )

    categories = Table(box=box.SIMPLE_HEAVY, show_header=True, header_style="bold cyan")
    categories.add_column("Category")
    categories.add_column("Folder")
    for key, folder in sorted(config.categories.items()):
        categories.add_row(Text(key.replace("_", " ").title()), Text(folder))
    console.print(
        Panel(categories, title="Categories", border_style="blue", expand=False)
    )

    for title, values in (
        ("Ignored Files", sorted(config.ignored_files)),
        ("Ignored Directories", sorted(config.ignored_directories)),
    ):
        body = Text("\n".join(values) if values else "None configured.")
        console.print(Panel(body, title=title, border_style="blue", expand=False))

    rules = Table(box=box.SIMPLE_HEAVY, show_header=True, header_style="bold cyan")
    rules.add_column("Rule type")
    rules.add_column("Match")
    rules.add_column("Destination")
    for title, mapping in (
        ("File Extensions", config.rules.extensions),
        ("Exact Filenames", config.rules.filenames),
        ("Glob Patterns", config.rules.patterns),
        ("Regular Expressions", config.rules.regex),
    ):
        if not mapping:
            rules.add_row(f"{title}:", "None configured.", "")
            continue
        for source, category in sorted(mapping.items()):
            folder = _format_category_name(category, config.categories)
            rules.add_row(f"{title}:", Text(source), Text(f"→  {folder}"))
    console.print(
        Panel(rules, title="Classification Rules", border_style="blue", expand=False)
    )


def run() -> int:
    try:
        package_version = version("ae-dlo")
    except PackageNotFoundError:
        package_version = "unknown"

    config = load_config()
    ai_available = check_apple_intelligence().available
    icons = _nerd_font_icons()
    command_name = Path(sys.argv[0]).name or "dlo"
    if command_name == "__main__.py":
        command_name = "dlo"
    parser = argparse.ArgumentParser(
        prog=command_name,
        description=(
            f"{icons['folder']} Organize files safely, locally, and predictably.\n\n"
            f"{icons['compass']} Use `stats` to inspect a folder, `organize` to plan or apply "
            "changes, and `config` to change defaults.\n"
            "An optional directory at the end of `stats` or `organize` overrides the "
            "configured default folder."
        ),
        epilog=(
            f"{icons['spark']} Quick start:\n"
            f"  {command_name} stats ~/Desktop/Incoming       # inspect; changes nothing\n"
            f"  {command_name} organize --preview ~/Desktop/Incoming\n"
            f"  {command_name} organize ~/Desktop/Incoming    # apply the rules\n"
            + (
                f"  {command_name} ai status                     # check offline AI\n"
                if ai_available
                else ""
            )
            + f"  {command_name} config -e                       # edit defaults\n"
            "\n"
            f"{icons['gear']} Default folder:\n"
            "  Set `downloads_directory` with `dlo config -e`; otherwise your Downloads\n"
            "  folder is used. Every command accepts an optional folder path.\n"
            "\n"
            f"{icons['shield']} Safety:\n"
            "  `--preview` never changes files. Normal organization is local and rule-based.\n"
            + (
                "  AI is optional, private, and runs offline on supported Apple Intelligence Macs."
                if ai_available
                else "  AI help is shown only when a supported local provider is available."
            )
            + "\n\n"
            "Run `<command> --help` for command-specific options."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {package_version}",
    )

    subparser = parser.add_subparsers(
        dest="command",
    )
    config_parser = subparser.add_parser(
        "config",
        help="Manage the Downloads Organizer configuration.",
    )

    config_parser.add_argument(
        "-I",
        "--init",
        action="store_true",
        help="Create the default configuration file.",
    )

    config_parser.add_argument(
        "-e",
        "--edit",
        action="store_true",
        help="Open the configuration file in your editor.",
    )

    config_parser.add_argument(
        "--path",
        action="store_true",
        help="Show the configuration file path.",
    )

    config_parser.add_argument(
        "--show",
        action="store_true",
        help="Show the effective configuration (merged with defaults).",
    )

    stat_parser = subparser.add_parser(
        "stats",
        help="Analyze a directory without changing anything.",
        description=(
            "Show information about the contents of a directory.\n"
            "This command never modifies files."
        ),
    )

    stat_parser.add_argument(
        "directory",
        nargs="?",
        type=Path,
        default=config.downloads_directory,
        help=(
            "Directory to analyze (default: downloads_directory from config.toml, "
            "which defaults to your Downloads folder.)"
        ),
    )
    stat_parser.add_argument(
        "--json",
        action="store_true",
        help="Write machine-readable JSON instead of formatted output.",
    )

    if ai_available:
        ai_parser = subparser.add_parser(
            "ai",
            help=f"{icons['brain']} Check availability of local AI providers.",
        )
        ai_subparser = ai_parser.add_subparsers(dest="ai_action", required=True)
        ai_subparser.add_parser("status", help="Check Apple offline AI availability.")

    organize_parser = subparser.add_parser(
        "organize",
        help="Organize files into category folders.",
        description=(
            f"{icons['folder']} Organize files and folders in any directory according to your "
            "configured rules. The optional directory path may appear at the "
            "end of the command and overrides the configured default.\n\n"
            f"{icons['test']} Use --preview to preview changes without modifying anything."
        ),
    )

    organize_parser.add_argument(
        "directory",
        nargs="?",
        type=Path,
        default=config.downloads_directory,
        help=(
            "Directory to organize (default: downloads_directory from config.toml, "
            "which defaults to your Downloads folder.)"
        ),
    )
    organize_parser.add_argument(
        "--json",
        action="store_true",
        help="Write machine-readable JSON instead of formatted output.",
    )

    organize_parser.add_argument(
        "--clean-empty",
        action="store_true",
        help="Remove empty category folders after organizing.",
    )

    organize_parser.add_argument(
        "--preview",
        "--dry-run",
        dest="preview",
        action="store_true",
        help="Preview every action without changing files or folders (--dry-run is an alias).",
    )

    organize_parser.add_argument(
        "--ai",
        action="store_true",
        help=(
            "Use an available local AI provider for ambiguous categories and names."
            if ai_available
            else argparse.SUPPRESS
        ),
    )

    organize_parser.add_argument(
        "--ai-all",
        action="store_true",
        help=(
            "Ask local AI about every file (slower; implies --ai)."
            if ai_available
            else argparse.SUPPRESS
        ),
    )

    organize_parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Show per-file results after organizing (not with --dry-run).",
    )

    organize_parser.add_argument(
        "--only",
        metavar="CATEGORY",
        help=(
            "Only organize files from a single category.\n"
            "Use either the category key or folder name. "
            "Available categories: "
            + ", ".join(
                f"{key} ({folder})" for key, folder in config.categories.items()
            )
        ),
    )

    schedule_parser = subparser.add_parser(
        "schedule",
        help="Manage automatic organize runs via the OS scheduler.",
        description=(
            "Install or remove a system schedule that runs `dlo organize` for you.\n"
            "Uses launchd on macOS, systemd user timers or cron on Linux, and\n"
            "Task Scheduler on Windows. No background daemon is started by dlo itself."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples:\n"
            "  dlo schedule enable --daily 09:00\n"
            "  dlo schedule enable --on-login\n"
            "  dlo schedule enable --daily 18:30 --directory ~/Downloads --clean-empty\n"
            "  dlo schedule status\n"
            "  dlo schedule show\n"
            "  dlo schedule disable\n"
        ),
    )
    schedule_sub = schedule_parser.add_subparsers(dest="schedule_action", required=True)

    schedule_enable_parser = schedule_sub.add_parser(
        "enable",
        help="Install or update the organize schedule.",
    )
    schedule_enable_mode = schedule_enable_parser.add_mutually_exclusive_group()
    schedule_enable_mode.add_argument(
        "--daily",
        metavar="HH:MM",
        help="Run once every day at this 24-hour time (e.g. 09:00).",
    )
    schedule_enable_mode.add_argument(
        "--on-login",
        action="store_true",
        help="Run shortly after you log in.",
    )
    schedule_enable_parser.add_argument(
        "--directory",
        type=Path,
        default=None,
        help="Directory to organize (defaults to downloads_directory from config).",
    )
    schedule_enable_parser.add_argument(
        "--clean-empty",
        action="store_true",
        help="Also remove empty category folders after each scheduled run.",
    )
    schedule_enable_parser.add_argument(
        "--ai",
        action="store_true",
        help=(
            "Use an available local AI provider during scheduled runs."
            if ai_available
            else argparse.SUPPRESS
        ),
    )
    schedule_enable_parser.add_argument(
        "--ai-all",
        action="store_true",
        help=(
            "Ask local AI about every file during scheduled runs."
            if ai_available
            else argparse.SUPPRESS
        ),
    )

    schedule_sub.add_parser("disable", help="Remove the installed schedule.")
    schedule_sub.add_parser("status", help="Show whether a schedule is installed.")
    schedule_sub.add_parser("show", help="Show schedule details (same as status).")

    commands = set(subparser.choices)
    raw_argv = sys.argv[1:]
    if not raw_argv:
        parser.print_help()
        return 0
    argv = _insert_default_command(raw_argv, commands)
    args = parser.parse_args(argv)

    try:
        if args.command == "stats":
            handle_stats(args.directory, json_output=args.json)

        elif args.command == "ai":
            if args.ai_action == "status":
                handle_ai_status()

        elif args.command == "organize":
            if args.preview and args.verbose:
                parser.error(
                    "--verbose is only for an actual organize run; "
                    "--preview already shows every planned action."
                )

            only: str | None = None

            if args.only is not None:
                try:
                    only = resolve_category(args.only, config.categories)
                except ValueError as error:
                    parser.error(str(error))

            handle_organize(
                args.directory,
                dry_run=args.preview,
                verbose=args.verbose,
                only=only,
                clean_empty=args.clean_empty,
                ai=args.ai or args.ai_all,
                ai_all=args.ai_all,
                json_output=args.json,
            )

        elif args.command == "config":
            handle_config(args)

        elif args.command == "schedule":
            handle_schedule(args)

    except (AppleIntelligenceError, FileNotFoundError, NotADirectoryError) as error:
        Console(stderr=True).print(
            Panel(
                Text(str(error)),
                title="[bold red]Error[/bold red]",
                border_style="red",
                expand=False,
            )
        )
        return 1

    return 0
