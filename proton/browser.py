"""Locate a Chromium-based browser and launch it in app mode (Windows, Linux, macOS)."""

import logging
import os
import shutil
import subprocess
import sys
from typing import List, Optional, Sequence, Tuple

from .server import Redacted

log = logging.getLogger("proton.browser")

#: Environment variable that overrides automatic browser discovery.
BROWSER_ENV = "PROTON_BROWSER"

# Windows: (directory relative to a Program Files/LocalAppData root, executable name)
_WINDOWS_BROWSERS: Sequence[Tuple[str, str]] = (
    ("Google\\Chrome\\Application", "chrome.exe"),
    ("Microsoft\\Edge\\Application", "msedge.exe"),
    ("Chromium\\Application", "chromium.exe"),
    ("BraveSoftware\\Brave-Browser\\Application", "brave.exe"),
    ("CCleaner Browser\\Application", "CCleanerBrowser.exe"),
)

# Linux: executable names looked up on PATH
_LINUX_BINARIES: Sequence[str] = (
    "google-chrome",
    "google-chrome-stable",
    "chromium",
    "chromium-browser",
    "brave-browser",
    "brave",
    "microsoft-edge",
    "microsoft-edge-stable",
    "vivaldi",
)

_MACOS_PATHS: Sequence[str] = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
)


class BrowserNotFoundError(RuntimeError):
    """Raised when no supported browser can be located."""


def _windows_roots() -> List[str]:
    roots: List[str] = []
    for var in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
        value = os.environ.get(var)
        if value and value not in roots:
            roots.append(value)
    return roots


def find_browser() -> Optional[str]:
    """Return the path of the first supported browser found, or ``None``.

    ``$PROTON_BROWSER`` (a path or a command name) always wins.
    """
    override = os.environ.get(BROWSER_ENV)
    if override:
        resolved = shutil.which(override)
        if resolved:
            return resolved
        log.warning("%s=%r was not found, falling back to auto-detection", BROWSER_ENV, override)

    if sys.platform == "win32":
        for directory, exe in _WINDOWS_BROWSERS:
            for root in _windows_roots():
                candidate = os.path.join(root, directory, exe)
                if os.path.exists(candidate):
                    return candidate
        return None

    if sys.platform == "darwin":
        for candidate in _MACOS_PATHS:
            if os.path.exists(candidate):
                return candidate

    for name in _LINUX_BINARIES:
        resolved = shutil.which(name)
        if resolved:
            return resolved
    return None


def build_command(
    executable: str,
    url: str,
    size: Tuple[int, int],
    position: Tuple[int, int],
    user_data_dir: str,
) -> List[str]:
    """Build the argument list that opens ``url`` as a standalone app window."""
    command = [
        executable,
        "--app=" + url,
        "--window-size=%d,%d" % tuple(size),
        "--window-position=%d,%d" % tuple(position),
        "--user-data-dir=" + user_data_dir,
        "--incognito",
        "--disable-extensions",
        "--disable-restore-session-state",
        "--no-first-run",
        "--no-default-browser-check",
    ]
    # Chromium refuses to start as root (e.g. inside containers) without this.
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        log.warning("running as root: adding --no-sandbox")
        command.append("--no-sandbox")
    return command


def launch(
    url: str,
    size: Tuple[int, int],
    position: Tuple[int, int],
    user_data_dir: str,
) -> "subprocess.Popen":
    """Start the browser and return its process handle."""
    executable = find_browser()
    if executable is None:
        raise BrowserNotFoundError(
            "No Chromium-based browser found. Install Chrome, Chromium, Edge or Brave, "
            "or set the %s environment variable." % BROWSER_ENV
        )
    command = build_command(executable, url, size, position, user_data_dir)
    log.debug("launching browser: %s", Redacted(command))
    return subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
