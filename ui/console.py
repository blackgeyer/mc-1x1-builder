"""Console output: bright white text on black, ASCII frames that work in every terminal."""
import os
import sys
import textwrap


class Console:
    WIDTH = 72

    def __init__(self):
        if os.name == "nt":
            os.system("")  # enables ANSI escape handling in Windows terminals
        sys.stdout.write("\x1b[97m\x1b[40m")  # bright white on black
        sys.stdout.flush()

    def clear(self) -> None:
        sys.stdout.write("\x1b[2J\x1b[H")
        sys.stdout.flush()

    def line(self, text: str = "") -> None:
        print(text)

    def window(self, title: str, body: str) -> None:
        """Draw a framed box. Does not clear the screen, so it can appear under an open list."""
        inner = self.WIDTH - 4
        edge = "+" + "-" * (self.WIDTH - 2) + "+"
        self.line(edge)
        self.line("| " + title[:inner].ljust(inner) + " |")
        self.line("+" + "-" * (self.WIDTH - 2) + "+")
        for paragraph in (body or "").splitlines() or [""]:
            for row in textwrap.wrap(paragraph, inner) or [""]:
                self.line("| " + row.ljust(inner) + " |")
        self.line(edge)

    def wait(self, text: str = "Press Enter to continue...") -> None:
        input(text)
