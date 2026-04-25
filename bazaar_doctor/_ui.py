"""Terminal UI helpers for the Bazaar Doctor CLI.

All animations and colors render to stderr so stdout stays machine-readable.
They no-op when stdout output is not text, when the user requests --quiet,
when stderr is not a TTY (CI), or when ``NO_COLOR`` is set.
"""

from __future__ import annotations

import itertools
import os
import sys
import threading
import time
from contextlib import AbstractContextManager
from types import TracebackType
from typing import IO

from bazaar_doctor import __version__

ANSI_RESET = "\033[0m"
ANSI_BOLD = "\033[1m"
ANSI_DIM = "\033[2m"
ANSI_GREEN = "\033[32m"
ANSI_CYAN = "\033[36m"
ANSI_YELLOW = "\033[33m"
ANSI_MAGENTA = "\033[35m"
ANSI_RED = "\033[31m"
ANSI_BLUE = "\033[34m"
ANSI_BRIGHT_CYAN = "\033[96m"
ANSI_BRIGHT_BLUE = "\033[94m"
ANSI_BRIGHT_MAGENTA = "\033[95m"
ANSI_BRIGHT_GREEN = "\033[92m"

# ANSI Shadow style ASCII logo for "BAZAAR DOCTOR".
LOGO_LINES: tuple[str, ...] = (
    "██████╗  █████╗ ███████╗ █████╗  █████╗ ██████╗     "
    "██████╗  ██████╗  ██████╗████████╗ ██████╗ ██████╗ ",
    "██╔══██╗██╔══██╗╚══███╔╝██╔══██╗██╔══██╗██╔══██╗    "
    "██╔══██╗██╔═══██╗██╔════╝╚══██╔══╝██╔═══██╗██╔══██╗",
    "██████╔╝███████║  ███╔╝ ███████║███████║██████╔╝    "
    "██║  ██║██║   ██║██║        ██║   ██║   ██║██████╔╝",
    "██╔══██╗██╔══██║ ███╔╝  ██╔══██║██╔══██║██╔══██╗    "
    "██║  ██║██║   ██║██║        ██║   ██║   ██║██╔══██╗",
    "██████╔╝██║  ██║███████╗██║  ██║██║  ██║██║  ██║    "
    "██████╔╝╚██████╔╝╚██████╗   ██║   ╚██████╔╝██║  ██║",
    "╚═════╝ ╚═╝  ╚═╝╚══════╝╚═╝  ╚═╝╚═╝  ╚═╝╚═╝  ╚═╝    "
    " ╚═════╝  ╚═════╝  ╚═════╝   ╚═╝    ╚═════╝ ╚═╝  ╚═╝",
)

# Cyan→blue gradient applied row by row (top of the logo brightest).
LOGO_GRADIENT: tuple[str, ...] = (
    ANSI_BRIGHT_CYAN,
    ANSI_BRIGHT_CYAN,
    ANSI_CYAN,
    ANSI_CYAN,
    ANSI_BRIGHT_BLUE,
    ANSI_BLUE,
)

TAGLINE = "x402 service quality auditor for the agent economy."
CREDIT = "Created by Esteban  ·  x402 quality auditor"

GRADE_COLORS: dict[str, str] = {
    "A": ANSI_BRIGHT_GREEN,
    "B": ANSI_CYAN,
    "C": ANSI_YELLOW,
    "D": ANSI_BRIGHT_MAGENTA,
    "F": ANSI_RED,
}

REVEAL_LINE_DELAY_S = 0.04
TYPEWRITER_DELAY_S = 0.012


def supports_color(stream: IO[str] | None = None) -> bool:
    """Return True when ANSI color is safe to write to ``stream`` (default stderr)."""
    if os.environ.get("NO_COLOR"):
        return False
    if os.environ.get("BAZAAR_DOCTOR_NO_ANIMATE"):
        return False
    target = stream if stream is not None else sys.stderr
    if not hasattr(target, "isatty") or not target.isatty():
        return False
    term = os.environ.get("TERM", "")
    return term != "dumb"


def should_animate(output_format: str = "text", *, quiet: bool = False) -> bool:
    """Return True when banners and spinners are appropriate for this run."""
    if quiet:
        return False
    if output_format != "text":
        return False
    return supports_color()


def colorize(text: str, color: str, *, bold: bool = False) -> str:
    if not supports_color():
        return text
    prefix = (ANSI_BOLD if bold else "") + color
    return f"{prefix}{text}{ANSI_RESET}"


def grade_color(grade: str) -> str:
    return GRADE_COLORS.get(grade, "")


def render_grade(grade: str) -> str:
    color = grade_color(grade)
    if not color or not supports_color():
        return f"[{grade}]"
    return colorize(f"[{grade}]", color, bold=True)


def print_banner(stream: IO[str] | None = None, *, animate: bool = True) -> None:
    """Print the BAZAAR DOCTOR ASCII logo with reveal + typewriter animations.

    No-op when output is not text TTY (or when ``NO_COLOR`` / ``BAZAAR_DOCTOR_NO_ANIMATE``).
    """
    target = stream if stream is not None else sys.stderr
    if not should_animate(quiet=False):
        return

    delay = REVEAL_LINE_DELAY_S if animate else 0.0
    for line, color in zip(LOGO_LINES, LOGO_GRADIENT, strict=True):
        target.write(colorize(line, color, bold=True) + "\n")
        target.flush()
        if delay:
            time.sleep(delay)

    version_line = f"v{__version__}"
    target.write("\n  " + colorize(version_line, ANSI_BRIGHT_MAGENTA, bold=True) + "  ")
    target.flush()
    _typewriter(target, TAGLINE, color=ANSI_DIM, delay=TYPEWRITER_DELAY_S if animate else 0.0)
    target.write("\n  " + colorize(CREDIT, ANSI_DIM) + "\n\n")
    target.flush()


def print_credit(stream: IO[str] | None = None) -> None:
    """Print just the short credit line (used at the end of a successful run)."""
    target = stream if stream is not None else sys.stderr
    if not should_animate(quiet=False):
        return
    target.write("\n" + colorize(CREDIT, ANSI_DIM) + "\n")
    target.flush()


def _typewriter(stream: IO[str], text: str, *, color: str = "", delay: float = 0.0) -> None:
    if delay <= 0:
        stream.write(colorize(text, color))
        stream.flush()
        return
    color_prefix = color if supports_color() else ""
    reset = ANSI_RESET if supports_color() else ""
    stream.write(color_prefix)
    stream.flush()
    for char in text:
        stream.write(char)
        stream.flush()
        time.sleep(delay)
    stream.write(reset)
    stream.flush()


class Spinner(AbstractContextManager["Spinner"]):
    """A tiny braille spinner that runs in a background thread.

    The spinner only animates when ``should_animate`` is True; otherwise the
    context manager is a no-op so it is safe to wrap any code path.
    """

    FRAMES: tuple[str, ...] = ("⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏")
    INTERVAL_SECONDS = 0.08

    def __init__(
        self,
        message: str,
        *,
        stream: IO[str] | None = None,
        active: bool = True,
    ) -> None:
        self._message = message
        self._stream = stream if stream is not None else sys.stderr
        self._active = active and should_animate()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def __enter__(self) -> Spinner:
        if not self._active:
            return self
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        if not self._active or self._thread is None:
            return
        self._stop_event.set()
        self._thread.join(timeout=1)
        self._stream.write("\r\033[K")
        self._stream.flush()

    def update(self, message: str) -> None:
        self._message = message

    def _run(self) -> None:
        for frame in itertools.cycle(self.FRAMES):
            if self._stop_event.is_set():
                return
            colored = colorize(frame, ANSI_BRIGHT_CYAN, bold=True)
            self._stream.write(f"\r{colored} {self._message}")
            self._stream.flush()
            time.sleep(self.INTERVAL_SECONDS)


def print_done(message: str, *, stream: IO[str] | None = None) -> None:
    """Print a completion checkmark (TTY only)."""
    target = stream if stream is not None else sys.stderr
    if not should_animate():
        return
    check = colorize("✓", ANSI_BRIGHT_GREEN, bold=True)
    target.write(f"{check} {message}\n")
    target.flush()


def animate_count_up(
    label: str,
    *,
    target_value: int,
    duration_s: float = 0.6,
    stream: IO[str] | None = None,
) -> None:
    """Animate a count-up next to a label (TTY only)."""
    out = stream if stream is not None else sys.stderr
    if not should_animate() or target_value <= 0:
        return
    steps = min(target_value, 18)
    step_delay = max(duration_s / steps, 0.01)
    for index in range(1, steps + 1):
        value = int(target_value * index / steps)
        out.write(f"\r  {label}: {colorize(str(value), ANSI_BRIGHT_CYAN, bold=True)}")
        out.flush()
        time.sleep(step_delay)
    out.write(f"\r  {label}: {colorize(str(target_value), ANSI_BRIGHT_CYAN, bold=True)}\n")
    out.flush()


__all__ = [
    "ANSI_BOLD",
    "ANSI_BRIGHT_BLUE",
    "ANSI_BRIGHT_CYAN",
    "ANSI_BRIGHT_GREEN",
    "ANSI_BRIGHT_MAGENTA",
    "ANSI_CYAN",
    "ANSI_DIM",
    "ANSI_GREEN",
    "ANSI_MAGENTA",
    "ANSI_RED",
    "ANSI_RESET",
    "ANSI_YELLOW",
    "CREDIT",
    "LOGO_LINES",
    "TAGLINE",
    "Spinner",
    "animate_count_up",
    "colorize",
    "grade_color",
    "print_banner",
    "print_credit",
    "print_done",
    "render_grade",
    "should_animate",
    "supports_color",
]
