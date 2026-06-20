#!/usr/bin/env python3
"""Entry point for the Polymarket trading bot."""

from __future__ import annotations

import sys

from bot.cli import main


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
