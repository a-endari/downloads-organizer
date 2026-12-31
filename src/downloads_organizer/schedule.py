"""Manage OS-level schedules that run Downloads Organizer automatically."""

from __future__ import annotations

import os
import platform
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

# Stable identifiers used by every backend so we can find / remove our jobs.
JOB_LABEL = "com.downloads-organizer.schedule"
CRON_MARKER = "# downloads-organizer schedule"
SYSTEMD_UNIT = "downloads-organizer"
WINDOWS_TASK_NAME = "DownloadsOrganizerSchedule"
LAUNCHD_LABEL = "com.downloads-organizer.schedule"


@dataclass(slots=True)
class ScheduleSpec:
    """Desired schedule configuration."""

    mode: str  # "daily" | "on_login"
    time: str | None = None  # "HH:MM" when mode == "daily"
    directory: Path | None = None
    clean_empty: bool = False
    ai: bool = False
    ai_all: bool = False

    def validate(self) -> None:
        if self.mode not in {"daily", "on_login"}:
            raise ValueError(f"Unknown schedule mode: {self.mode!r}")
        if self.mode == "daily" and (
            not self.time or not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", self.time)
        ):
            raise ValueError(
                "Daily schedule requires --daily HH:MM with a 24-hour time format."
            )


@dataclass(slots=True)
class ScheduleStatus:
    """Current state of the installed schedule, if any."""

    installed: bool
    backend: str
    mode: str | None = None
    time: str | None = None
    command: str | None = None
    details: str | None = None
    unit_path: Path | None = None


def _resolve_dlo_command() -> list[str]:
    """Return the preferred command used to invoke this package."""
    # Prefer the installed console script when available.
    for name in ("dlo", "downloads-organizer", "ae-dlo"):
        path = shutil.which(name)
        if path:
            return [path]
    # Fall back to running the module with the current interpreter.
    return [sys.executable, "-m", "downloads_organizer"]


def _organize_argv(spec: ScheduleSpec) -> list[str]:
    """Build the argv fragment that performs the organize action."""
    cmd = _resolve_dlo_command()
    cmd.append("organize")
    if spec.directory is not None:
        cmd.append(str(spec.directory.expanduser()))
    if spec.clean_empty:
        cmd.append("--clean-empty")
    if spec.ai:
        cmd.append("--ai")
    if spec.ai_all:
        cmd.append("--ai-all")
    return cmd


def _shell_join(parts: list[str]) -> str:
    """Quote argv for a POSIX shell."""
    return " ".join(shlex_quote(p) for p in parts)


def _windows_join(parts: list[str]) -> str:
    """Quote argv for schtasks' Windows command-line value."""
    quoted = []
    for part in parts:
        if not part or re.search(r'[\s"]', part):
            quoted.append('"' + part.replace('"', '\\"') + '"')
        else:
            quoted.append(part)
    return " ".join(quoted)


def shlex_quote(s: str) -> str:
    """Minimal POSIX shell quoting (stdlib shlex.quote equivalent)."""
    if not s:
        return "''"
    if re.fullmatch(r"[A-Za-z0-9_./:=@%+-]+", s):
        return s
    return "'" + s.replace("'", "'\"'\"'") + "'"


# ---------------------------------------------------------------------------
# Backend detection
# ---------------------------------------------------------------------------


def detect_backend() -> str:
    """Return the preferred scheduler backend for this platform."""
    system = platform.system()
    if system == "Darwin":
        return "launchd"
    if system == "Windows":
        return "windows"
    # Linux / other Unix
    if shutil.which("systemctl") and _systemd_user_available():
        return "systemd"
    if shutil.which("crontab"):
        return "cron"
    if shutil.which("systemctl"):
        return "systemd"
    return "cron"


def _systemd_user_available() -> bool:
    try:
        result = subprocess.run(
            ["systemctl", "--user", "is-system-running"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        state = (result.stdout or "").strip()
        # Only treat interactive user sessions as usable for timers.
        # "offline" means there is no user manager / D-Bus session.
        return state in {"running", "degraded"}
    except (OSError, subprocess.TimeoutExpired):
        return False


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def enable(spec: ScheduleSpec) -> ScheduleStatus:
    """Install or update the OS schedule for the given specification."""
    spec.validate()
    backend = detect_backend()
    if backend == "launchd":
        return _launchd_enable(spec)
    if backend == "systemd":
        try:
            return _systemd_enable(spec)
        except RuntimeError as error:
            # Fall back to cron when the user bus is missing (e.g. SSH without linger).
            if shutil.which("crontab") and "Failed to connect to bus" in str(error):
                return _cron_enable(spec)
            raise
    if backend == "windows":
        return _windows_enable(spec)
    return _cron_enable(spec)


def disable() -> ScheduleStatus:
    """Remove any installed schedule managed by this tool."""
    backend = detect_backend()
    if backend == "launchd":
        return _launchd_disable()
    if backend == "systemd":
        return _systemd_disable()
    if backend == "windows":
        return _windows_disable()
    return _cron_disable()


def status() -> ScheduleStatus:
    """Report whether a schedule is currently installed."""
    backend = detect_backend()
    if backend == "launchd":
        return _launchd_status()
    if backend == "systemd":
        return _systemd_status()
    if backend == "windows":
        return _windows_status()
    return _cron_status()


def show() -> ScheduleStatus:
    """Alias for status with an emphasis on showing job details."""
    return status()


# ---------------------------------------------------------------------------
# launchd (macOS)
# ---------------------------------------------------------------------------


def _launchd_plist_path() -> Path:
    return Path.home() / "Library" / "LaunchAgents" / f"{LAUNCHD_LABEL}.plist"


def _launchd_enable(spec: ScheduleSpec) -> ScheduleStatus:
    plist_path = _launchd_plist_path()
    plist_path.parent.mkdir(parents=True, exist_ok=True)

    argv = _organize_argv(spec)
    program_arguments = "\n".join(
        f"        <string>{_xml_escape(a)}</string>" for a in argv
    )

    if spec.mode == "on_login":
        trigger = "    <key>RunAtLoad</key>\n    <true/>"
        time_value = None
    else:
        assert spec.time is not None
        hour, minute = (int(x) for x in spec.time.split(":"))
        trigger = (
            "    <key>StartCalendarInterval</key>\n"
            "    <dict>\n"
            f"        <key>Hour</key>\n        <integer>{hour}</integer>\n"
            f"        <key>Minute</key>\n        <integer>{minute}</integer>\n"
            "    </dict>"
        )
        time_value = spec.time

    log_dir = Path.home() / "Library" / "Logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    stdout_log = log_dir / "downloads-organizer.out.log"
    stderr_log = log_dir / "downloads-organizer.err.log"

    plist = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>{LAUNCHD_LABEL}</string>
    <key>ProgramArguments</key>
    <array>
{program_arguments}
    </array>
{trigger}
    <key>StandardOutPath</key>
    <string>{_xml_escape(str(stdout_log))}</string>
    <key>StandardErrorPath</key>
    <string>{_xml_escape(str(stderr_log))}</string>
</dict>
</plist>
"""
    plist_path.write_text(plist, encoding="utf-8")

    # Unload first so an update replaces the previous definition cleanly.
    subprocess.run(
        ["launchctl", "unload", str(plist_path)],
        capture_output=True,
        check=False,
    )
    result = subprocess.run(
        ["launchctl", "load", str(plist_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"Failed to load launchd agent: {result.stderr.strip() or result.stdout.strip()}"
        )

    return ScheduleStatus(
        installed=True,
        backend="launchd",
        mode=spec.mode,
        time=time_value,
        command=_shell_join(argv),
        details=f"LaunchAgent: {plist_path}",
        unit_path=plist_path,
    )


def _launchd_disable() -> ScheduleStatus:
    plist_path = _launchd_plist_path()
    if plist_path.exists():
        subprocess.run(
            ["launchctl", "unload", str(plist_path)],
            capture_output=True,
            check=False,
        )
        plist_path.unlink(missing_ok=True)
    return ScheduleStatus(
        installed=False, backend="launchd", details="No LaunchAgent installed."
    )


def _launchd_status() -> ScheduleStatus:
    plist_path = _launchd_plist_path()
    if not plist_path.exists():
        return ScheduleStatus(
            installed=False, backend="launchd", details="No LaunchAgent installed."
        )

    text = plist_path.read_text(encoding="utf-8")
    mode = "on_login" if "RunAtLoad" in text else "daily"
    time_value = None
    hour_match = re.search(r"<key>Hour</key>\s*<integer>(\d+)</integer>", text)
    minute_match = re.search(r"<key>Minute</key>\s*<integer>(\d+)</integer>", text)
    if hour_match and minute_match:
        time_value = f"{int(hour_match.group(1)):02d}:{int(minute_match.group(1)):02d}"

    strings = re.findall(r"<string>(.*?)</string>", text)
    # First string is the label; remaining are ProgramArguments.
    command = _shell_join(strings[1:]) if len(strings) > 1 else None

    return ScheduleStatus(
        installed=True,
        backend="launchd",
        mode=mode,
        time=time_value,
        command=command,
        details=f"LaunchAgent: {plist_path}",
        unit_path=plist_path,
    )


def _xml_escape(value: str) -> str:
    return (
        value.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&apos;")
    )


# ---------------------------------------------------------------------------
# systemd (Linux user units)
# ---------------------------------------------------------------------------


def _systemd_dir() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME")
    root = Path(base) if base else Path.home() / ".config"
    return root / "systemd" / "user"


def _systemd_service_path() -> Path:
    return _systemd_dir() / f"{SYSTEMD_UNIT}.service"


def _systemd_timer_path() -> Path:
    return _systemd_dir() / f"{SYSTEMD_UNIT}.timer"


def _systemd_enable(spec: ScheduleSpec) -> ScheduleStatus:
    unit_dir = _systemd_dir()
    unit_dir.mkdir(parents=True, exist_ok=True)

    argv = _organize_argv(spec)
    exec_start = _shell_join(argv)

    service = f"""[Unit]
Description=Downloads Organizer scheduled run
Documentation=https://github.com/a-endari/downloads-organizer

[Service]
Type=oneshot
ExecStart={exec_start}
"""
    _systemd_service_path().write_text(service, encoding="utf-8")

    if spec.mode == "on_login":
        timer = f"""[Unit]
Description=Run Downloads Organizer at login
Documentation=https://github.com/a-endari/downloads-organizer

[Timer]
OnStartupSec=30
Persistent=true
Unit={SYSTEMD_UNIT}.service

[Install]
WantedBy=default.target
"""
        time_value = None
    else:
        assert spec.time is not None
        hour, minute = spec.time.split(":")
        timer = f"""[Unit]
Description=Run Downloads Organizer daily at {spec.time}
Documentation=https://github.com/a-endari/downloads-organizer

[Timer]
OnCalendar=*-*-* {hour}:{minute}:00
Persistent=true
Unit={SYSTEMD_UNIT}.service

[Install]
WantedBy=timers.target
"""
        time_value = spec.time

    timer_path = _systemd_timer_path()
    timer_path.write_text(timer, encoding="utf-8")

    commands = [
        ["systemctl", "--user", "daemon-reload"],
        ["systemctl", "--user", "enable", "--now", f"{SYSTEMD_UNIT}.timer"],
    ]
    for cmd in commands:
        result = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if result.returncode != 0:
            raise RuntimeError(
                f"systemd command failed ({' '.join(cmd)}): "
                f"{result.stderr.strip() or result.stdout.strip()}"
            )

    return ScheduleStatus(
        installed=True,
        backend="systemd",
        mode=spec.mode,
        time=time_value,
        command=exec_start,
        details=f"Timer: {timer_path}",
        unit_path=timer_path,
    )


def _systemd_disable() -> ScheduleStatus:
    subprocess.run(
        ["systemctl", "--user", "disable", "--now", f"{SYSTEMD_UNIT}.timer"],
        capture_output=True,
        check=False,
    )
    for path in (_systemd_timer_path(), _systemd_service_path()):
        path.unlink(missing_ok=True)
    subprocess.run(
        ["systemctl", "--user", "daemon-reload"],
        capture_output=True,
        check=False,
    )
    return ScheduleStatus(
        installed=False, backend="systemd", details="No systemd timer installed."
    )


def _systemd_status() -> ScheduleStatus:
    timer_path = _systemd_timer_path()
    service_path = _systemd_service_path()
    if not timer_path.exists():
        return ScheduleStatus(
            installed=False, backend="systemd", details="No systemd timer installed."
        )

    timer_text = timer_path.read_text(encoding="utf-8")
    service_text = (
        service_path.read_text(encoding="utf-8") if service_path.exists() else ""
    )

    mode = "on_login" if "OnStartupSec" in timer_text else "daily"
    time_value = None
    calendar = re.search(r"OnCalendar=\*-\*-\* (\d{2}):(\d{2}):\d{2}", timer_text)
    if calendar:
        time_value = f"{calendar.group(1)}:{calendar.group(2)}"

    exec_match = re.search(r"^ExecStart=(.+)$", service_text, re.MULTILINE)
    command = exec_match.group(1).strip() if exec_match else None

    active = ""
    result = subprocess.run(
        ["systemctl", "--user", "is-active", f"{SYSTEMD_UNIT}.timer"],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.stdout.strip():
        active = f" (timer: {result.stdout.strip()})"

    return ScheduleStatus(
        installed=True,
        backend="systemd",
        mode=mode,
        time=time_value,
        command=command,
        details=f"Timer: {timer_path}{active}",
        unit_path=timer_path,
    )


# ---------------------------------------------------------------------------
# cron (fallback POSIX)
# ---------------------------------------------------------------------------


def _cron_read() -> str:
    result = subprocess.run(
        ["crontab", "-l"],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        return ""
    return result.stdout


def _cron_write(content: str) -> None:
    result = subprocess.run(
        ["crontab", "-"],
        input=content,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"Failed to update crontab: {result.stderr.strip()}")


def _cron_enable(spec: ScheduleSpec) -> ScheduleStatus:
    argv = _organize_argv(spec)
    command = _shell_join(argv)

    if spec.mode == "on_login":
        # @reboot is the portable cron equivalent of "on login / boot".
        schedule_line = f"@reboot {command} {CRON_MARKER}"
        time_value = None
    else:
        assert spec.time is not None
        hour, minute = (int(x) for x in spec.time.split(":"))
        schedule_line = f"{minute} {hour} * * * {command} {CRON_MARKER}"
        time_value = spec.time

    existing = _cron_read()
    lines = [line for line in existing.splitlines() if CRON_MARKER not in line]
    lines.append(schedule_line)
    new_content = "\n".join(lines).rstrip() + "\n"
    _cron_write(new_content)

    return ScheduleStatus(
        installed=True,
        backend="cron",
        mode=spec.mode,
        time=time_value,
        command=command,
        details=schedule_line,
    )


def _cron_disable() -> ScheduleStatus:
    existing = _cron_read()
    if not existing:
        return ScheduleStatus(
            installed=False, backend="cron", details="No crontab entry installed."
        )

    lines = [line for line in existing.splitlines() if CRON_MARKER not in line]
    if lines == existing.splitlines():
        return ScheduleStatus(
            installed=False, backend="cron", details="No crontab entry installed."
        )

    new_content = ("\n".join(lines).rstrip() + "\n") if lines else ""
    if new_content:
        _cron_write(new_content)
    else:
        # Empty crontab — remove it entirely when supported.
        subprocess.run(["crontab", "-r"], capture_output=True, check=False)

    return ScheduleStatus(
        installed=False, backend="cron", details="Crontab entry removed."
    )


def _cron_status() -> ScheduleStatus:
    existing = _cron_read()
    for line in existing.splitlines():
        if CRON_MARKER not in line:
            continue
        mode = "on_login" if line.strip().startswith("@reboot") else "daily"
        time_value = None
        match = re.match(r"^(\d+)\s+(\d+)\s+", line)
        if match:
            time_value = f"{int(match.group(2)):02d}:{int(match.group(1)):02d}"
        command_part = line
        for token in (CRON_MARKER,):
            command_part = command_part.replace(token, "")
        command_part = re.sub(r"^@reboot\s+", "", command_part)
        command_part = re.sub(r"^\d+\s+\d+\s+\*\s+\*\s+\*\s+", "", command_part)
        return ScheduleStatus(
            installed=True,
            backend="cron",
            mode=mode,
            time=time_value,
            command=command_part.strip(),
            details=line.strip(),
        )
    return ScheduleStatus(
        installed=False, backend="cron", details="No crontab entry installed."
    )


# ---------------------------------------------------------------------------
# Windows Task Scheduler
# ---------------------------------------------------------------------------


def _windows_enable(spec: ScheduleSpec) -> ScheduleStatus:
    argv = _organize_argv(spec)
    # schtasks expects the executable and arguments separately for /TR.
    tr = _windows_join(argv)

    # Remove any previous definition first.
    subprocess.run(
        ["schtasks", "/Delete", "/TN", WINDOWS_TASK_NAME, "/F"],
        capture_output=True,
        check=False,
    )

    if spec.mode == "on_login":
        create_cmd = [
            "schtasks",
            "/Create",
            "/TN",
            WINDOWS_TASK_NAME,
            "/TR",
            tr,
            "/SC",
            "ONLOGON",
            "/RL",
            "LIMITED",
            "/F",
        ]
        time_value = None
    else:
        assert spec.time is not None
        create_cmd = [
            "schtasks",
            "/Create",
            "/TN",
            WINDOWS_TASK_NAME,
            "/TR",
            tr,
            "/SC",
            "DAILY",
            "/ST",
            spec.time,
            "/RL",
            "LIMITED",
            "/F",
        ]
        time_value = spec.time

    result = subprocess.run(create_cmd, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(
            f"Failed to create scheduled task: {result.stderr.strip() or result.stdout.strip()}"
        )

    return ScheduleStatus(
        installed=True,
        backend="windows",
        mode=spec.mode,
        time=time_value,
        command=tr,
        details=f"Task Scheduler: {WINDOWS_TASK_NAME}",
    )


def _windows_disable() -> ScheduleStatus:
    result = subprocess.run(
        ["schtasks", "/Delete", "/TN", WINDOWS_TASK_NAME, "/F"],
        capture_output=True,
        text=True,
        check=False,
    )
    installed_before = result.returncode == 0
    return ScheduleStatus(
        installed=False,
        backend="windows",
        details="Scheduled task removed."
        if installed_before
        else "No scheduled task installed.",
    )


def _windows_status() -> ScheduleStatus:
    result = subprocess.run(
        ["schtasks", "/Query", "/TN", WINDOWS_TASK_NAME, "/V", "/FO", "LIST"],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        return ScheduleStatus(
            installed=False,
            backend="windows",
            details="No scheduled task installed.",
        )

    output = result.stdout
    mode = (
        "on_login" if "ONLOGON" in output.upper() or "At log on" in output else "daily"
    )
    time_value = None
    time_match = re.search(
        r"Start Time:\s*(\d{1,2}:\d{2}:\d{2}\s*[AP]M|\d{2}:\d{2}:\d{2})", output
    )
    if time_match:
        time_value = time_match.group(1)
    tr_match = re.search(r"Task To Run:\s*(.+)", output)
    command = tr_match.group(1).strip() if tr_match else None

    return ScheduleStatus(
        installed=True,
        backend="windows",
        mode=mode,
        time=time_value,
        command=command,
        details=f"Task Scheduler: {WINDOWS_TASK_NAME}",
    )
