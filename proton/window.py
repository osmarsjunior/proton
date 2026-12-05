"""Native window control.

Windows uses ``pygetwindow``; Linux can use Perfuncted (``pf``) on supported
Wayland and X11 desktops, or ``xdotool`` (and ``wmctrl`` to maximize) on X11.
Without a native backend, ``ProcessWindow`` can still close the browser.
"""

import json
import logging
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from typing import Optional

log = logging.getLogger("proton.window")


def hide_console() -> None:
    """Hide the console window that started the script (Windows only)."""
    if sys.platform != "win32":
        return
    import ctypes

    hwnd = ctypes.WinDLL("kernel32").GetConsoleWindow()
    if hwnd:
        ctypes.WinDLL("user32").ShowWindow(hwnd, 0)


def can_move_windows() -> bool:
    """Whether off-screen startup and repositioning are reliable by default.

    Only Windows enables hide_until_ready by default. Linux compositors may
    constrain off-screen placement even when pf supports window movement.
    """
    if sys.platform != "win32":
        return False
    try:
        import pygetwindow  # noqa: F401
    except ImportError:
        return False
    return True


class Window:
    """Interface shared by all window backends."""

    @property
    def visible(self) -> bool:
        return True

    @property
    def title(self) -> Optional[str]:
        """Current window title, or ``None`` when the backend can't tell."""
        return None

    def _title_with_timeout(self, timeout: float) -> Optional[str]:
        """Read the title, bounding an external query where supported."""
        return self.title

    def close(self) -> None:
        pass

    def activate(self) -> None:
        log.warning("activate() is not supported by this window backend")

    def resize(self, width: int, height: int) -> None:
        log.warning("resize() is not supported by this window backend")

    def move(self, x: int, y: int) -> None:
        log.warning("move() is not supported by this window backend")

    def maximize(self) -> None:
        log.warning("maximize() is not supported by this window backend")

    def minimize(self) -> None:
        log.warning("minimize() is not supported by this window backend")


class ProcessWindow(Window):
    """Fallback backend: only knows the browser process."""

    def __init__(self, process: "subprocess.Popen"):
        self._process = process

    @property
    def visible(self) -> bool:
        return self._process.poll() is None

    def activate(self) -> None:  # nothing to focus without a native handle
        pass

    def close(self) -> None:
        if self._process.poll() is None:
            self._process.terminate()


class WindowsWindow(Window):
    """Wraps a ``pygetwindow`` window."""

    def __init__(self, native):
        self.native = native

    @property
    def title(self) -> Optional[str]:
        try:
            return self.native.title
        except Exception:
            return None

    @property
    def visible(self) -> bool:
        try:
            return bool(self.native.visible)
        except Exception:  # the window no longer exists
            return False

    def close(self) -> None:
        if self.visible:
            try:
                self.native.close()
            except Exception:
                log.debug("error closing window", exc_info=True)

    def activate(self) -> None:
        try:
            self.native.activate()
        except Exception:
            log.debug("could not activate window", exc_info=True)

    def resize(self, width: int, height: int) -> None:
        self.native.resizeTo(width, height)

    def move(self, x: int, y: int) -> None:
        self.native.moveTo(x, y)

    def maximize(self) -> None:
        self.native.maximize()

    def minimize(self) -> None:
        self.native.minimize()


class X11Window(ProcessWindow):
    """Linux/X11 backend based on ``xdotool`` (+ ``wmctrl`` for maximize)."""

    def __init__(self, window_id: str, process: "subprocess.Popen"):
        super().__init__(process)
        self.window_id = window_id

    @staticmethod
    def _run(*args: str) -> "subprocess.CompletedProcess":
        return subprocess.run(
            list(args), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, universal_newlines=True
        )

    @property
    def visible(self) -> bool:
        return self._run("xdotool", "getwindowname", self.window_id).returncode == 0

    def activate(self) -> None:
        self._run("xdotool", "windowactivate", self.window_id)

    def resize(self, width: int, height: int) -> None:
        self._run("xdotool", "windowsize", self.window_id, str(width), str(height))

    def move(self, x: int, y: int) -> None:
        self._run("xdotool", "windowmove", self.window_id, str(x), str(y))

    def minimize(self) -> None:
        self._run("xdotool", "windowminimize", self.window_id)

    def maximize(self) -> None:
        if shutil.which("wmctrl"):
            self._run(
                "wmctrl", "-i", "-r", self.window_id, "-b", "add,maximized_vert,maximized_horz"
            )
        else:
            log.warning("maximize() needs 'wmctrl' on Linux")


# The app's watcher runs every 50 ms. Avoid starting an external CLI on every
# tick; the WebSocket and browser process still detect shutdown promptly.
_PF_TIMEOUT = 3.0
_PF_DISCOVERY_FAILURE_LIMIT = 3
_PF_READ_TIMEOUT = 0.5
_PF_VISIBILITY_INTERVAL = 0.5
_PF_VISIBILITY_MAX_INTERVAL = 2.0


def _pf_run(executable: str, *args: str, timeout: float = _PF_TIMEOUT):
    """Run the optional CLI without a shell or an unbounded wait."""
    try:
        return subprocess.run(
            [executable, "window", *args], stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, encoding="utf-8", timeout=timeout,
        )
    except (OSError, UnicodeError, subprocess.TimeoutExpired) as exc:
        log.debug("pf window %s: %s", args[0], exc)
        return None


def _pf_id(info: dict) -> str:
    # NativeID is a string on Wayland, including non-numeric compositor IDs.
    # X11 also exposes a numeric ID, which pf accepts in decimal form.
    native = info.get("NativeID")
    if isinstance(native, str) and native:
        return native
    number = info.get("ID")
    return str(number) if type(number) is int and number > 0 else ""


def _pf_identity(info: dict) -> Optional[dict]:
    """Best-effort identity: require a positive PID and application metadata."""
    pid = info.get("PID")
    application = {
        key: info[key] for key in ("AppID", "Class")
        if isinstance(info.get(key), str) and info[key]
    }
    if type(pid) is not int or pid <= 0 or not application:
        return None
    return dict(application, PID=pid)


def _pf_windows(executable: str, timeout: float = _PF_TIMEOUT):
    """Return an authoritative window list, or None if discovery failed."""
    result = _pf_run(executable, "list", "--output", "json", timeout=timeout)
    if result is None or result.returncode != 0:
        return None
    try:
        windows = json.loads(result.stdout)
    except (ValueError, TypeError):
        return None
    if not isinstance(windows, list) or not all(
        isinstance(info, dict) and _pf_id(info)
        and isinstance(info.get("Title"), str) for info in windows
    ):
        return None
    return windows


class PerfunctedWindow(ProcessWindow):
    """Optional Linux backend using the native pf CLI and stable window IDs."""

    def __init__(self, executable: str, info: dict, process: "subprocess.Popen"):
        super().__init__(process)
        self._executable = executable
        self.window_id = _pf_id(info)
        self._identity = _pf_identity(info)
        self._visible = True
        self._missing_observations = 0
        self._last_check = time.monotonic()
        self._visibility_interval = _PF_VISIBILITY_INTERVAL
        self._lock = threading.Lock()

    def _owned_process_exited(self) -> bool:
        # A launcher/wrapper PID need not be the compositor's browser PID.
        return bool(
            self._identity and self._identity["PID"] == self._process.pid
            and self._process.poll() is not None
        )

    def _observe(self, timeout: float = _PF_TIMEOUT) -> Optional[dict]:
        """Refresh identity and visibility while holding the observation lock."""
        if self._owned_process_exited():
            self._visible = False
            return None

        windows = _pf_windows(self._executable, timeout=timeout)
        info = None
        missing = False
        if windows is not None:
            matches = [row for row in windows if _pf_id(row) == self.window_id]
            if not matches:
                missing = True
            elif len(matches) == 1 and self._identity:
                current = _pf_identity(matches[0])
                if current and all(
                    current.get(key) == value for key, value in self._identity.items()
                ):
                    info = matches[0]

        if info is not None:
            self._missing_observations = 0
            self._visible = True
            self._visibility_interval = _PF_VISIBILITY_INTERVAL
        elif missing:
            # A single incomplete enumeration must not terminate a healthy
            # browser during compositor state changes. The WebSocket also
            # detects ordinary browser shutdown without waiting for this.
            self._missing_observations += 1
            if self._missing_observations >= 2:
                self._visible = False
            self._visibility_interval = _PF_VISIBILITY_INTERVAL
        else:
            # Unknown observations break a run of confirmed disappearances.
            self._missing_observations = 0
            self._visibility_interval = min(
                _PF_VISIBILITY_MAX_INTERVAL, self._visibility_interval * 2
            )
        self._last_check = time.monotonic()
        return info

    @property
    def visible(self) -> bool:
        if self._owned_process_exited():
            return False
        if time.monotonic() - self._last_check >= self._visibility_interval:
            # Do not duplicate a query already in progress on another thread.
            if self._lock.acquire(blocking=False):
                try:
                    if time.monotonic() - self._last_check >= self._visibility_interval:
                        self._observe(timeout=_PF_READ_TIMEOUT)
                finally:
                    self._lock.release()
        return self._visible and not self._owned_process_exited()

    @property
    def title(self) -> Optional[str]:
        return self._title_with_timeout(_PF_READ_TIMEOUT)

    def _title_with_timeout(self, timeout: float) -> Optional[str]:
        budget = min(_PF_READ_TIMEOUT, timeout)
        if budget <= 0:
            return None
        deadline = time.monotonic() + budget
        if not self._lock.acquire(timeout=budget):
            return None
        try:
            remaining = deadline - time.monotonic()
            info = self._observe(timeout=remaining) if remaining > 0 else None
            return info["Title"] if info is not None else None
        finally:
            self._lock.release()

    def _action(self, command: str, *args: str) -> None:
        # Use a fresh identity check, never the watcher's cached snapshot.
        # Separate CLI invocations cannot make this check and mutation atomic;
        # same-process native-ID reuse is not fully distinguishable.
        with self._lock:
            info = self._observe()
            if info is None:
                log.warning("pf %s: browser window could not be identified", command)
                return
            # The most common startup action is already satisfied: Chrome
            # usually opens focused. Avoid redundant state-changing calls.
            if (
                command == "activate-id"
                and info.get("Active") is True and info.get("Minimized") is False
            ) or (
                command == "maximize" and info.get("Maximized") is True
                and info.get("Minimized") is False
            ) or (
                command == "minimize" and info.get("Minimized") is True
            ):
                return
            result = _pf_run(self._executable, command, *args)
            if result is None or result.returncode != 0:
                detail = result.stderr.strip() if result is not None else "CLI unavailable or timed out"
                log.warning("pf %s failed: %s", command, detail or "unsupported operation")

    def activate(self) -> None:
        self._action("activate-id", self.window_id)

    def resize(self, width: int, height: int) -> None:
        self._action("resize", "--id", self.window_id, "--w", str(width), "--h", str(height))

    def move(self, x: int, y: int) -> None:
        self._action("move", "--id", self.window_id, "--x", str(x), "--y", str(y))

    def maximize(self) -> None:
        self._action("maximize", "--id", self.window_id)

    def minimize(self) -> None:
        self._action("minimize", "--id", self.window_id)


def _find_windows_window(title: str, timeout: float) -> Optional[Window]:
    try:
        import pygetwindow
    except ImportError:
        log.warning("pygetwindow is not installed: window control is limited")
        return None
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        found = pygetwindow.getWindowsWithTitle(title)
        if found:
            return WindowsWindow(found[0])
        time.sleep(0.01)
    return None


def _title_pattern(title: str) -> str:
    """Match the literal title, not another Proton port with the same prefix."""
    pattern = re.escape(title)
    if re.fullmatch(r"proton_[0-9]+", title):
        # xdotool uses POSIX ERE; match a complete temporary title token in
        # both regex dialects while permitting browser-added decorations.
        pattern = r"(^|[^A-Za-z0-9_])" + pattern + r"([^A-Za-z0-9_]|$)"
    return pattern


def _find_linux_window(title: str, timeout: float, process) -> Optional[Window]:
    """Try pf first and the X11 fallback within the same discovery deadline."""
    executable = shutil.which("pf")
    # xdotool cannot query anything without an X display.
    xdotool = shutil.which("xdotool") if os.environ.get("DISPLAY") else None
    if not executable and not xdotool:
        log.info("install 'pf' or, on X11, 'xdotool' to enable native window control")
        return None

    deadline = time.monotonic() + timeout
    pattern = _title_pattern(title)
    title_matches = re.compile(pattern).search
    ambiguous = False
    failures = 0
    delay = 0.05
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return None
        if executable:
            # Leave room for X11 even if the first pf invocation times out.
            budget = remaining / 2 if xdotool and not ambiguous else remaining
            windows = _pf_windows(executable, timeout=min(_PF_TIMEOUT, budget))
            if time.monotonic() >= deadline:
                return None
            if windows is None:
                # Retry transient failures, but stop probing an incompatible
                # executable or unavailable compositor after consecutive errors.
                failures += 1
                if failures >= _PF_DISCOVERY_FAILURE_LIMIT:
                    log.debug("pf window discovery disabled after %d consecutive failures", failures)
                    executable = None
                    delay = 0.05
                    # A failed query cannot resolve previously observed ambiguity.
                    if ambiguous:
                        return None
                else:
                    delay = min(0.5, delay * 2)
            else:
                failures = 0
                delay = 0.05
                matches = [info for info in windows if title_matches(info["Title"])]
                ambiguous = len(matches) > 1
                if len(matches) == 1:
                    candidate = matches[0]
                    candidate_id = _pf_id(candidate)
                    ambiguous = sum(_pf_id(info) == candidate_id for info in windows) != 1
                    if not ambiguous and _pf_identity(candidate):
                        return PerfunctedWindow(executable, candidate, process)

        # An ambiguous pf observation cannot be resolved by choosing an X11
        # subset. But no match is not a reason to starve the existing backend.
        remaining = deadline - time.monotonic()
        if xdotool and not ambiguous and remaining > 0:
            try:
                result = subprocess.run(
                    [xdotool, "search", "--name", pattern],
                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                    universal_newlines=True, timeout=min(_PF_TIMEOUT, remaining),
                )
            except (OSError, UnicodeError, subprocess.TimeoutExpired):
                xdotool = None
            else:
                ids = result.stdout.split()
                # Keep the legacy xdotool first-match behavior when pf has
                # not reported ambiguous ownership.
                if time.monotonic() < deadline and result.returncode == 0 and ids:
                    return X11Window(ids[0], process)

        if not executable and not xdotool:
            return None
        time.sleep(min(delay, max(0.0, deadline - time.monotonic())))


def find_window(title: str, process: "subprocess.Popen", timeout: float = 10.0) -> Window:
    """Locate the browser window whose title contains ``title``.

    Always returns a usable ``Window``: when the native window cannot be found the
    limited ``ProcessWindow`` fallback is returned.
    """
    found = None
    if sys.platform == "win32":
        found = _find_windows_window(title, timeout)
    elif sys.platform.startswith("linux"):
        found = _find_linux_window(title, timeout, process)
    return found or ProcessWindow(process)
