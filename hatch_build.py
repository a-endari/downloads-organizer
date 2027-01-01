"""Hatchling build hook for the optional Apple Foundation Models helper."""

from __future__ import annotations

import os
import platform
import subprocess
from pathlib import Path

from hatchling.builders.hooks.plugin.interface import BuildHookInterface


class CustomBuildHook(BuildHookInterface):
    """Build the native helper only when explicitly requested."""

    def initialize(self, version: str, build_data: dict[str, object]) -> None:
        if self.target_name != "wheel":
            return

        if os.environ.get("DLO_BUILD_NATIVE") != "1":
            build_data["tag"] = "py3-none-any"
            build_data["pure_python"] = True
            return

        if platform.system() != "Darwin" or platform.machine() not in {
            "arm64",
            "aarch64",
        }:
            raise RuntimeError(
                "DLO_BUILD_NATIVE=1 requires an Apple Silicon macOS runner"
            )
        if _macos_major() < 26:
            raise RuntimeError("DLO_BUILD_NATIVE=1 requires macOS 26 or later")

        project_root = Path(self.root)
        native_root = project_root / "native" / "dlo-foundation-model"
        subprocess.run(
            ["swift", "build", "-c", "release", "--package-path", str(native_root)],
            cwd=project_root,
            check=True,
        )
        executable = native_root / ".build" / "release" / "dlo-foundation-model"
        if not executable.is_file():
            raise RuntimeError(f"Swift build did not produce {executable}")
        executable.chmod(executable.stat().st_mode | 0o111)

        build_data["tag"] = "py3-none-macosx_26_0_arm64"
        build_data["pure_python"] = False
        force_include = build_data.setdefault("force_include", {})
        assert isinstance(force_include, dict)
        force_include[str(executable)] = "downloads_organizer/dlo-foundation-model"


def _macos_major() -> int:
    result = subprocess.run(
        ["sw_vers", "-productVersion"], capture_output=True, text=True, check=True
    )
    return int(result.stdout.strip().split(".", 1)[0])
