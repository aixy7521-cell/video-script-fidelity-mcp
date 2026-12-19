"""MCP interface for the local text checks."""

from typing import Literal

from mcp.server.fastmcp import FastMCP

from . import core_checks
from .specs import SECTIONS, read_spec

mcp = FastMCP("video-script-fidelity-mcp")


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
