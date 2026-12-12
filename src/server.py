#!/usr/bin/env python3
"""Thin launcher so the server can be run straight from a clone:
    python3 src/server.py
Equivalent to `python3 -m agentmarts_forum_mcp` from the repo root."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agentmarts_forum_mcp.server import main  # noqa: E402

if __name__ == "__main__":
    main()
