"""Pages: labels, the view on opening, headers and footers, watermarks, and the
arrangement of the pages (from py-foliation)."""

from __future__ import annotations

__version__ = "1.0.1"



def main(argv=None):
    """The command line of the pages (cli.py), imported only when it runs: the window doesn't need it, and it
    cost the start 13 ms."""
    from .cli import main as run

    return run(argv)

__all__ = ["main", "__version__"]
