"""proc helper tests."""

from __future__ import annotations

import pytest

from dislocker_gui.util.proc import run


def test_run_echo() -> None:
    result = run(["python3", "-c", "import sys; print(sys.stdin.read())"], stdin_data="hello\n")
    assert result.ok
    assert "hello" in result.stdout


def test_refuse_shell_like_argv() -> None:
    with pytest.raises(ValueError):
        run(["echo hi | cat"])


def test_run_timeout_returns_result_not_raise() -> None:
    result = run(["sleep", "2"], timeout=0.1)
    assert not result.ok
    assert result.returncode == 124
    assert "timed out" in result.stderr.lower()
