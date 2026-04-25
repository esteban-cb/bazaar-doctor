from __future__ import annotations

import io
from unittest import mock

import pytest

from bazaar_doctor import _ui


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.delenv("BAZAAR_DOCTOR_NO_ANIMATE", raising=False)
    monkeypatch.setenv("TERM", "xterm-256color")


def _tty_stream():
    stream = io.StringIO()
    stream.isatty = lambda: True
    return stream


def _pipe_stream():
    stream = io.StringIO()
    stream.isatty = lambda: False
    return stream


def test_supports_color_false_for_pipe():
    assert _ui.supports_color(_pipe_stream()) is False


def test_supports_color_true_for_tty():
    assert _ui.supports_color(_tty_stream()) is True


def test_supports_color_false_when_no_color(monkeypatch):
    monkeypatch.setenv("NO_COLOR", "1")
    assert _ui.supports_color(_tty_stream()) is False


def test_supports_color_false_when_animation_disabled(monkeypatch):
    monkeypatch.setenv("BAZAAR_DOCTOR_NO_ANIMATE", "1")
    assert _ui.supports_color(_tty_stream()) is False


def test_should_animate_requires_text_format():
    with mock.patch.object(_ui, "supports_color", return_value=True):
        assert _ui.should_animate("text") is True
        assert _ui.should_animate("json") is False


def test_should_animate_respects_quiet():
    with mock.patch.object(_ui, "supports_color", return_value=True):
        assert _ui.should_animate("text", quiet=True) is False


def test_print_banner_writes_when_animating():
    stream = io.StringIO()
    with (
        mock.patch.object(_ui, "should_animate", return_value=True),
        mock.patch.object(_ui, "supports_color", return_value=True),
    ):
        _ui.print_banner(stream, animate=False)
    output = stream.getvalue()
    assert "Created by Esteban" in output
    assert "x402 service quality auditor" in output
    assert "v" in output  # version line


def test_print_banner_renders_logo_lines():
    stream = io.StringIO()
    with (
        mock.patch.object(_ui, "should_animate", return_value=True),
        mock.patch.object(_ui, "supports_color", return_value=True),
    ):
        _ui.print_banner(stream, animate=False)
    rendered_lines = [
        line for line in stream.getvalue().splitlines() if any(c in line for c in "█╚═╝")
    ]
    assert len(rendered_lines) == len(_ui.LOGO_LINES)


def test_animate_count_up_noop_when_not_animating():
    stream = io.StringIO()
    with mock.patch.object(_ui, "should_animate", return_value=False):
        _ui.animate_count_up("Services audited", target_value=5, stream=stream)
    assert stream.getvalue() == ""


def test_print_banner_noop_when_not_animating():
    stream = io.StringIO()
    with mock.patch.object(_ui, "should_animate", return_value=False):
        _ui.print_banner(stream)
    assert stream.getvalue() == ""


def test_render_grade_plain_when_no_color():
    with mock.patch.object(_ui, "supports_color", return_value=False):
        assert _ui.render_grade("A") == "[A]"


def test_render_grade_colored_when_color_enabled():
    with mock.patch.object(_ui, "supports_color", return_value=True):
        assert _ui.render_grade("A").startswith("\033[")
        assert _ui.render_grade("A").endswith(_ui.ANSI_RESET)


def test_spinner_does_nothing_when_inactive():
    stream = io.StringIO()
    with (
        mock.patch.object(_ui, "should_animate", return_value=False),
        _ui.Spinner("hello", stream=stream),
    ):
        pass
    assert stream.getvalue() == ""


def test_print_credit_noop_when_pipe(monkeypatch):
    stream = _pipe_stream()
    _ui.print_credit(stream)
    assert stream.getvalue() == ""
