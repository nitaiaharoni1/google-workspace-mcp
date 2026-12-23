"""All five Workspace servers in one process -> gworkspace-mcp.

Each server is its own Python process, and almost all of a process's memory is
the shared stack (mcp SDK, googleapiclient, google-auth-core), not the tools:
five servers cost ~450MB, one process with every tool ~130MB. Clients start a
full set per window, so this is the entry point to configure when you want
Gmail, Calendar, Sheets, Docs and Drive together.

Tools are taken from the five server modules as they are, so behavior, the
read-only gate and the toolset filter stay identical. Names that two servers
share (list_changes, add_comment, batch_update, ...) get the service as prefix,
e.g. ``drive_list_changes``; unique names are kept. The common account tools
are registered once.
"""
from __future__ import annotations

import argparse
import os
from collections import Counter

from ..calendar import server as calendar
from ..core import build_server
from ..core.runtime import DISABLED_TOOLS, KNOWN_TOOLS
from ..docs import server as docs
from ..drive import server as drive
from ..gmail import server as gmail
from ..sheets import server as sheets

_SERVICES = {"gmail": gmail, "calendar": calendar, "sheets": sheets, "docs": docs, "drive": drive}

mcp = build_server(
    "gworkspace-mcp",
    "Google Workspace (Gmail, Calendar, Sheets, Docs, Drive) for one or more Google accounts.\n\n"
    + "\n\n".join(m.mcp.instructions for m in _SERVICES.values() if m.mcp.instructions),
)

# A typo here would silently leave a tool on.
if _unknown := DISABLED_TOOLS - KNOWN_TOOLS:
    raise SystemExit(f"GOOGLE_MCP_DISABLED_TOOLS names unknown tools: {', '.join(sorted(_unknown))}")

_common = {t.name for t in mcp._tool_manager.list_tools()}
_counts = Counter(
    t.name for m in _SERVICES.values() for t in m.mcp._tool_manager.list_tools() if t.name not in _common
)

for _service, _module in _SERVICES.items():
    for _tool in _module.mcp._tool_manager.list_tools():
        if _tool.name in _common:
            continue
        mcp.add_tool(
            _tool.fn,
            name=f"{_service}_{_tool.name}" if _counts[_tool.name] > 1 else _tool.name,
            title=_tool.title,
            description=_tool.description,
            annotations=_tool.annotations,
        )


def main():
    parser = argparse.ArgumentParser(prog="gworkspace-mcp")
    parser.add_argument("--transport", choices=("stdio", "http"), default="stdio")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    if args.transport == "stdio":
        mcp.run()
        return
    # No auth of its own: keep it on loopback, behind a proxy that has some.
    os.environ["GOOGLE_MCP_NO_LOCAL_FILES"] = "1"
    mcp.run("streamable-http", host=args.host, port=args.port, stateless_http=True)
