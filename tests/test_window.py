"""Exercise the optional pf backend without requiring a display or pf."""
import json
import subprocess
from unittest.mock import Mock

import pytest

from proton import window


def info(native="wm-id", **kwargs):
    return dict({"ID": 42, "NativeID": native, "Title": "proton_123",
                 "PID": 17, "Class": "Chromium", "AppID": "chrome"}, **kwargs)


@pytest.fixture
def process():
    proc = Mock()
    proc.pid = 17
    proc.poll.return_value = None
    return proc


@pytest.fixture
def linux(monkeypatch):
    monkeypatch.setattr(window.sys, "platform", "linux")
    monkeypatch.setenv("DISPLAY", ":99")
    monkeypatch.setattr(window.shutil, "which", lambda name: "/test/" + name)


def completed(args, data="", code=0, error=""):
    return subprocess.CompletedProcess(args, code, data, error)


def mock_cli(monkeypatch, windows):
    calls = []

    def run(args, **kwargs):
        calls.append((args, kwargs))
        if args[1:3] == ["window", "list"]:
            return completed(args, json.dumps(windows))
        return completed(args)

    monkeypatch.setattr(window.subprocess, "run", run)
    return calls


@pytest.mark.parametrize("native,stable", [("compositor-handle", "compositor-handle"), ("", "42")])
def test_pf_discovery_and_operations(monkeypatch, linux, process, native, stable):
    windows = [info("unrelated", Title="another window"), info(native)]
    calls = mock_cli(monkeypatch, windows)
    target = window.find_window("proton_123", process)
    assert isinstance(target, window.PerfunctedWindow)
    assert target.window_id == stable
    windows[1]["Title"] = "Restored title"
    assert target.title == "Restored title"
    target.activate()
    target.move(-10, 50)
    target.resize(640, 480)
    target.maximize()
    target.minimize()
    assert all(args == ["/test/pf", "window", "list", "--json"]
               for args, _ in calls if args[2] == "list")
    mutations = [args for args, _ in calls if args[2] != "list"]
    assert mutations == [
        ["/test/pf", "window", "activate", "--id", stable],
        ["/test/pf", "window", "move", "--id", stable, "--x", "-10", "--y", "50"],
        ["/test/pf", "window", "resize", "--id", stable, "--w", "640", "--h", "480"],
        ["/test/pf", "window", "maximize", "--id", stable],
        ["/test/pf", "window", "minimize", "--id", stable],
    ]
    assert all(0 < kwargs["timeout"] <= window._PF_TIMEOUT for _, kwargs in calls)
    assert all(kwargs["timeout"] == 3.0 for args, kwargs in calls if args[2] != "list")
    target.close()
    process.terminate.assert_called_once()


@pytest.mark.parametrize("data", ["not JSON", "{}", "[{}]", "null"])
def test_bad_pf_output_falls_back(monkeypatch, linux, process, data):
    def run(args, **kwargs):
        if args[0] == "/test/pf":
            return completed(args, data)
        return completed(args, "123\n")

    monkeypatch.setattr(window.subprocess, "run", run)
    target = window.find_window("proton_123", process)
    assert isinstance(target, window.X11Window)
    assert target.window_id == "123"


@pytest.mark.parametrize("failure", [FileNotFoundError(), subprocess.TimeoutExpired("pf", 0.01)])
def test_missing_or_failed_pf_falls_back(monkeypatch, linux, process, failure):
    def run(args, **kwargs):
        if args[0] == "/test/pf":
            raise failure
        return completed(args, "7\n")

    monkeypatch.setattr(window.subprocess, "run", run)
    assert isinstance(window.find_window("proton_123", process), window.X11Window)


def test_no_optional_commands(monkeypatch, linux, process):
    monkeypatch.setattr(window.shutil, "which", lambda _: None)
    run = Mock(side_effect=AssertionError("no CLI should run"))
    monkeypatch.setattr(window.subprocess, "run", run)
    assert type(window.find_window("proton_123", process)) is window.ProcessWindow
    run.assert_not_called()


def test_ambiguous_title_does_not_select(monkeypatch, linux, process):
    calls = mock_cli(monkeypatch, [info("a"), info("b")])
    target = window.find_window("proton_123", process, timeout=0.01)
    assert type(target) is window.ProcessWindow
    assert all(args[:3] == ["/test/pf", "window", "list"] for args, _ in calls)


def test_visibility_throttle_and_window_disappearance(monkeypatch, linux, process):
    windows = [info()]
    calls = mock_cli(monkeypatch, windows)
    target = window.find_window("proton_123", process)
    start = len(calls)
    for _ in range(20):
        assert target.visible
    assert len(calls) == start
    windows.clear()
    target._last_check -= window._PF_VISIBILITY_INTERVAL
    assert target.visible
    target._last_check -= window._PF_VISIBILITY_INTERVAL
    assert not target.visible
    assert len(calls) == start + 2


def test_transient_query_failure_does_not_close_browser(monkeypatch, linux, process):
    mock_cli(monkeypatch, [info()])
    target = window.find_window("proton_123", process)
    monkeypatch.setattr(window.subprocess, "run", lambda args, **kw: completed(args, code=1))
    target._last_check -= window._PF_VISIBILITY_INTERVAL
    assert target.visible
    process.terminate.assert_not_called()
    process.poll.return_value = 0
    target._last_check -= target._visibility_interval
    assert not target.visible


def test_refuses_reused_id_and_reports_failure(monkeypatch, linux, process, caplog):
    windows = [info()]
    calls = mock_cli(monkeypatch, windows)
    target = window.find_window("proton_123", process)
    windows[0]["PID"] = 99
    target.resize(400, 300)
    assert all(args[2] == "list" for args, _ in calls)
    assert "could not be identified" in caplog.text


def test_failed_mutation_is_logged_not_retried(monkeypatch, linux, process, caplog):
    calls = mock_cli(monkeypatch, [info()])
    target = window.find_window("proton_123", process)

    def run(args, **kwargs):
        calls.append((args, kwargs))
        if args[2] == "list":
            return completed(args, json.dumps([info()]))
        return completed(args, code=1, error="unsupported")

    monkeypatch.setattr(window.subprocess, "run", run)
    target.maximize()
    assert sum(args[2] == "maximize" for args, _ in calls) == 1
    assert "unsupported" in caplog.text


def test_linux_offscreen_default_unchanged(linux):
    assert not window.can_move_windows()


def test_pf_no_match_does_not_starve_x11(monkeypatch, linux, process):
    calls = []

    def run(args, **kwargs):
        calls.append(args)
        if args[0] == "/test/pf":
            return completed(args, "[]")
        return completed(args, "123\n")

    monkeypatch.setattr(window.subprocess, "run", run)
    target = window.find_window("proton_123", process)
    assert isinstance(target, window.X11Window)
    assert [args[0] for args in calls] == ["/test/pf", "/test/xdotool"]


def test_pf_title_prefix_is_not_another_window(monkeypatch, linux, process):
    calls = mock_cli(monkeypatch, [info("wrong", Title="proton_1234"),
                                 info("right", Title="proton_123 - Chrome")])
    target = window.find_window("proton_123", process)
    assert target.window_id == "right"
    assert len(calls) == 1


def test_pf_duplicate_native_id_not_selected(monkeypatch, linux, process):
    calls = mock_cli(monkeypatch, [info("same"), info("same", Title="unrelated")])
    assert type(window.find_window("proton_123", process, timeout=0.01)) is window.ProcessWindow
    assert all(args[:3] == ["/test/pf", "window", "list"] for args, _ in calls)


def test_pf_invalid_utf8_falls_back(monkeypatch, linux, process):
    def run(args, **kwargs):
        if args[0] == "/test/pf":
            raise UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid")
        return completed(args, "123\n")

    monkeypatch.setattr(window.subprocess, "run", run)
    assert isinstance(window.find_window("proton_123", process), window.X11Window)


def test_fresh_title_and_mutation_coalesce_visibility_probe(monkeypatch, linux, process):
    calls = mock_cli(monkeypatch, [info()])
    target = window.find_window("proton_123", process)
    target._last_check -= target._visibility_interval
    assert target.title == "proton_123"
    assert target.visible
    assert len(calls) == 2
    target.resize(640, 480)
    assert target.visible
    assert [args[2] for args, _ in calls] == ["list", "list", "list", "resize"]


def test_already_satisfied_actions_are_not_dispatched(monkeypatch, linux, process):
    calls = mock_cli(monkeypatch, [info(Active=True, Minimized=False, Maximized=True)])
    target = window.find_window("proton_123", process)
    target.activate()
    target.maximize()
    assert [args[2] for args, _ in calls] == ["list", "list", "list"]
    target.minimize()
    assert calls[-1][0][2] == "minimize"


def test_watcher_does_not_duplicate_in_flight_observation(monkeypatch, linux, process):
    calls = mock_cli(monkeypatch, [info()])
    target = window.find_window("proton_123", process)
    target._last_check -= target._visibility_interval
    with target._lock:
        assert target.visible
    assert len(calls) == 1
    assert target.visible
    assert len(calls) == 2


def test_failed_visibility_queries_back_off_and_recover(monkeypatch, linux, process):
    calls = mock_cli(monkeypatch, [info()])
    target = window.find_window("proton_123", process)
    failed = Mock(side_effect=lambda args, **kw: completed(args, code=1))
    monkeypatch.setattr(window.subprocess, "run", failed)
    target._last_check -= target._visibility_interval
    assert target.visible
    assert target._visibility_interval == 1.0
    assert target.visible
    assert failed.call_count == 1
    target._last_check -= target._visibility_interval
    assert target.visible
    assert target._visibility_interval == 2.0
    mock_cli(monkeypatch, [info()])
    target._last_check -= target._visibility_interval
    assert target.visible
    assert target._visibility_interval == window._PF_VISIBILITY_INTERVAL


def test_wrapper_exit_and_incomplete_identity_do_not_imply_closure(monkeypatch, linux, process):
    process.pid = 555
    windows = [info()]
    calls = mock_cli(monkeypatch, windows)
    target = window.find_window("proton_123", process)
    process.poll.return_value = 0
    windows[0]["PID"] = 0
    target._last_check -= target._visibility_interval
    assert target.visible
    target.move(10, 20)
    assert all(args[2] == "list" for args, _ in calls)
    windows.clear()
    target._last_check -= target._visibility_interval
    assert target.visible
    target._last_check -= target._visibility_interval
    assert not target.visible


def test_pure_wayland_skips_xdotool(monkeypatch, linux, process):
    monkeypatch.delenv("DISPLAY", raising=False)
    calls = mock_cli(monkeypatch, [])
    target = window.find_window("proton_123", process, timeout=0.01)
    assert type(target) is window.ProcessWindow
    assert calls and all(args[0] == "/test/pf" for args, _ in calls)


def test_disappearance_requires_consecutive_authoritative_samples(monkeypatch, linux, process):
    windows = [info()]
    mock_cli(monkeypatch, windows)
    target = window.find_window("proton_123", process)
    windows.clear()
    target._last_check -= target._visibility_interval
    assert target.visible
    windows.append(info())
    target._last_check -= target._visibility_interval
    assert target.visible
    windows.clear()
    target._last_check -= target._visibility_interval
    assert target.visible
    # An unavailable compositor must not count as another missing sample.
    monkeypatch.setattr(window.subprocess, "run", lambda args, **kw: completed(args, code=1))
    target._last_check -= target._visibility_interval
    assert target.visible
    mock_cli(monkeypatch, windows)
    target._last_check -= target._visibility_interval
    assert target.visible
    target._last_check -= target._visibility_interval
    assert not target.visible


@pytest.mark.parametrize("fields", [{"PID": 0}, {"PID": True}, {"Class": "", "AppID": ""}])
def test_insufficient_pf_identity_not_used(monkeypatch, linux, process, fields):
    monkeypatch.delenv("DISPLAY", raising=False)
    mock_cli(monkeypatch, [info(**fields)])
    target = window.find_window("proton_123", process, timeout=0.01)
    assert type(target) is window.ProcessWindow


def test_transient_pf_discovery_failure_recovers(monkeypatch, linux, process):
    monkeypatch.delenv("DISPLAY", raising=False)
    calls = []

    def run(args, **kwargs):
        calls.append(args)
        if len(calls) == 1:
            return completed(args, code=1)
        return completed(args, json.dumps([info()]))

    monkeypatch.setattr(window.subprocess, "run", run)
    assert isinstance(window.find_window("proton_123", process, timeout=0.5),
                      window.PerfunctedWindow)
    assert len(calls) == 2


def test_ambiguous_pf_snapshot_survives_transient_failure(monkeypatch, linux, process):
    calls = []

    def run(args, **kwargs):
        calls.append(args)
        if len(calls) == 1:
            return completed(args, json.dumps([info("a"), info("b")]))
        assert args[0] == "/test/pf"
        return completed(args, code=1)

    monkeypatch.setattr(window.subprocess, "run", run)
    target = window.find_window("proton_123", process, timeout=0.2)
    assert type(target) is window.ProcessWindow
    assert len(calls) >= 2


def test_matching_process_exit_skips_even_due_visibility_probe(monkeypatch, linux, process):
    calls = mock_cli(monkeypatch, [info()])
    target = window.find_window("proton_123", process)
    process.poll.return_value = 0
    assert not target.visible
    assert target.title is None
    target.activate()
    assert len(calls) == 1


def test_lifecycle_query_budget_is_short(monkeypatch, linux, process, discovery_clock):
    calls = mock_cli(monkeypatch, [info()])
    target = window.find_window("proton_123", process)
    target._last_check -= target._visibility_interval
    assert target.visible
    assert calls[-1][1]["timeout"] == window._PF_READ_TIMEOUT
    assert target._title_with_timeout(0.05) == "proton_123"
    assert 0 < calls[-1][1]["timeout"] <= 0.05 + 1e-9
    before = len(calls)
    assert target._title_with_timeout(0) is None
    assert len(calls) == before


def test_temporary_title_matches_complete_token(monkeypatch, linux, process):
    mock_cli(monkeypatch, [info("a", Title="otherproton_123"),
                         info("b", Title="proton_123extra"),
                         info("c", Title="proton_123 - Chrome")])
    assert window.find_window("proton_123", process).window_id == "c"


@pytest.mark.parametrize("with_x11", [True, False])
def test_hanging_pf_does_not_delay_fallback(monkeypatch, linux, process, discovery_clock, with_x11):
    if not with_x11:
        monkeypatch.delenv("DISPLAY")
    start = discovery_clock[0]
    attempts = []

    def run(args, **kwargs):
        if args[0] == "/test/pf":
            attempts.append(kwargs["timeout"])
            window.time.sleep(kwargs["timeout"])
            raise subprocess.TimeoutExpired(args, kwargs["timeout"])
        return completed(args, "123\n")

    monkeypatch.setattr(window.subprocess, "run", run)
    target = window.find_window("proton_123", process)
    assert type(target) is (window.X11Window if with_x11 else window.ProcessWindow)
    assert len(attempts) == (1 if with_x11 else 3)
    assert discovery_clock[0] - start <= (0.5 if with_x11 else 1.8) + 1e-9


def test_pf_timeout_reserves_x11_discovery_budget(monkeypatch, linux, process, discovery_clock):
    calls = []

    def run(args, **kwargs):
        calls.append((args, kwargs))
        if args[0] == "/test/pf":
            window.time.sleep(kwargs["timeout"])
            raise subprocess.TimeoutExpired(args, kwargs["timeout"])
        return completed(args, "123\n")

    monkeypatch.setattr(window.subprocess, "run", run)
    assert isinstance(window.find_window("proton_123", process, timeout=0.12),
                      window.X11Window)
    assert calls[0][1]["timeout"] <= 0.06 + 1e-9


@pytest.fixture
def discovery_clock(monkeypatch):
    clock = Mock()
    now = [256.0]
    clock.monotonic.side_effect = lambda: now[0]

    def sleep(seconds):
        now[0] += seconds

    clock.sleep.side_effect = sleep
    monkeypatch.setattr(window, "time", clock)
    return now


@pytest.mark.parametrize("pf_result", [None, "[]", "invalid"])
def test_x11_multiple_matches_keep_first(monkeypatch, linux, process, pf_result):
    if pf_result is None:
        monkeypatch.setattr(window.shutil, "which",
                            lambda name: "/test/xdotool" if name == "xdotool" else None)

    def run(args, **kwargs):
        if args[0] == "/test/pf":
            return completed(args, pf_result)
        return completed(args, "123\n456\n")

    monkeypatch.setattr(window.subprocess, "run", run)
    target = window.find_window("proton_123", process)
    assert isinstance(target, window.X11Window)
    assert target.window_id == "123"


@pytest.mark.parametrize("failure", ["nonzero", "invalid", "missing"])
def test_persistent_pf_discovery_failure_stops_early(
        monkeypatch, linux, process, discovery_clock, failure):
    monkeypatch.delenv("DISPLAY", raising=False)

    def run(args, **kwargs):
        if failure == "missing":
            raise FileNotFoundError()
        return completed(args, "invalid", code=int(failure == "nonzero"))

    cli = Mock(side_effect=run)
    monkeypatch.setattr(window.subprocess, "run", cli)
    assert type(window.find_window("proton_123", process)) is window.ProcessWindow
    assert cli.call_count == 3
    assert discovery_clock[0] - 256.0 < 0.5


def test_successful_empty_pf_list_resets_failure_limit(
        monkeypatch, linux, process, discovery_clock):
    monkeypatch.delenv("DISPLAY", raising=False)
    failure = completed([], code=1)
    responses = [failure, failure, completed([], "[]"),
                 failure, failure, completed([], json.dumps([info()]))]
    cli = Mock(side_effect=responses)
    monkeypatch.setattr(window.subprocess, "run", cli)
    assert isinstance(window.find_window("proton_123", process), window.PerfunctedWindow)
    assert cli.call_count == len(responses)


def test_x11_keeps_searching_after_pf_failure_limit(
        monkeypatch, linux, process, discovery_clock):
    pf_calls = []
    x11_calls = []

    def run(args, **kwargs):
        if args[0] == "/test/pf":
            pf_calls.append(args)
            return completed(args, code=1)
        x11_calls.append(args)
        return completed(args, "123\n456\n" if len(x11_calls) == 5 else "",
                         code=0 if len(x11_calls) == 5 else 1)

    monkeypatch.setattr(window.subprocess, "run", run)
    target = window.find_window("proton_123", process)
    assert isinstance(target, window.X11Window)
    assert target.window_id == "123"
    assert len(pf_calls) == 3
    assert len(x11_calls) == 5


def test_pf_failure_limit_does_not_bypass_known_ambiguity(
        monkeypatch, linux, process, discovery_clock):
    first = completed([], json.dumps([info("a"), info("b")]))
    cli = Mock(side_effect=[first] + [completed([], code=1)] * 3)
    monkeypatch.setattr(window.subprocess, "run", cli)
    assert type(window.find_window("proton_123", process)) is window.ProcessWindow
    assert cli.call_count == 4
    assert all(call.args[0][0] == "/test/pf" for call in cli.call_args_list)
