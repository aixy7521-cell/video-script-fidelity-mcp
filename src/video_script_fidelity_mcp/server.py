"""MCP interface for the local text checks."""

import json
from typing import Literal

from mcp.server.fastmcp import FastMCP
from mcp.types import CallToolResult, TextContent

from . import __version__, core_checks
from .specs import SECTIONS, read_spec


class FidelityServer(FastMCP):
    async def call_tool(self, name, arguments):
        if name != "check_batch_gate":
            return await super().call_tool(name, arguments)

        # FastMCP pre-parses JSON strings such as "[]" even for Any fields.
        # Validate the original protocol values before any such conversion.
        result = core_checks.check_batch_gate(
            episodes=arguments.get("episodes"),
            max_batch_size=arguments.get("max_batch_size", 5),
            expected_episodes=arguments.get("expected_episodes"),
        )
        if "structuredContent" in CallToolResult.model_fields:
            return result
        # Early MCP 1.x releases accept only a sequence of content blocks.
        return [TextContent(type="text", text=json.dumps(result, ensure_ascii=False))]


mcp = FidelityServer("video-script-fidelity-mcp")
mcp._mcp_server.version = __version__


@mcp.tool()
def get_fidelity_spec(
    section: Literal["all", "fidelity_rules", "batch_gate_policy"] = "all",
) -> str:
    """读取保真规范或批次门禁原文，默认依次返回两份。"""
    if section == "all":
        return "\n".join(map(read_spec, SECTIONS))
    return read_spec(section)


mcp.tool()(core_checks.check_script_fidelity)
mcp.tool()(core_checks.strip_engineering_artifacts)
mcp.tool()(core_checks.check_batch_gate)
mcp.tool(name="check_dialogue_line_diff")(core_checks.compute_dialogue_line_diff)


@mcp.resource("spec://fidelity_rules", mime_type="text/markdown")
def fidelity_rules() -> str:
    return read_spec("fidelity_rules")


@mcp.resource("spec://batch_gate_policy", mime_type="text/markdown")
def batch_gate_policy() -> str:
    return read_spec("batch_gate_policy")
