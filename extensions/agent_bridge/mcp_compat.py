# SPDX-License-Identifier: GPL-3.0-or-later
"""Owned boundary between Agent Bridge and the MCP Python SDK.

The pinned blender-mcp dependency still imports MCP SDK 1.x's FastMCP API, so
Agent Bridge intentionally supports MCP 1.x only. Keep SDK-specific imports in
this module; the eventual 2.x migration should change this boundary together
with a compatible blender-mcp pin, not add version fallbacks throughout the
bridge.
"""

from importlib.metadata import version

from mcp.server.fastmcp import FastMCP


MCP_SDK_VERSION = version("mcp")


def new_server(name: str, *, instructions: str) -> FastMCP:
    """Construct the supported MCP 1.x server with an explicit identity."""
    return FastMCP(name, instructions=instructions)
