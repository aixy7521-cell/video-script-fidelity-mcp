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


STREAMABLE_HTTP_PATH = "/mcp"
_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


def supports_streamable_http(server: FastMCP = mcp) -> bool:
    """Return True when the installed MCP 1.x SDK can serve Streamable HTTP."""
    return hasattr(server, "run_streamable_http_async") and hasattr(
        server.settings, "stateless_http"
    )


def configure_streamable_http(
    host: str,
    port: int,
    *,
    stateless: bool = True,
    server: FastMCP = mcp,
) -> FastMCP:
    """Apply bind address and stateless mode to a FastMCP instance.

    The SDK reads ``settings.host``, ``settings.port`` and
    ``settings.stateless_http`` when the HTTP app starts, so the default
    module-level ``mcp`` object can be reconfigured before running.
    """
    if not supports_streamable_http(server):
        raise RuntimeError(
            "streamable-http requires an MCP Python SDK 1.x release with "
            "Streamable HTTP support (mcp>=1.8,<2). Upgrade with: "
            "pip install -U 'mcp>=1.8,<2'"
        )
    server.settings.host = host
    server.settings.port = port
    server.settings.stateless_http = stateless
    security = getattr(server.settings, "transport_security", None)
    if (
        host not in _LOOPBACK_HOSTS
        and security is not None
        and getattr(security, "enable_dns_rebinding_protection", False)
    ):
        # Binding a public interface (for example 0.0.0.0 in a container)
        # means clients send the public Host header, which the SDK's
        # localhost-only allow list would reject with HTTP 421.
        security.enable_dns_rebinding_protection = False
    return server


def run_streamable_http(
    host: str,
    port: int,
    *,
    stateless: bool = True,
    server: FastMCP = mcp,
) -> None:
    """Serve ``server`` over Streamable HTTP at ``http://host:port/mcp``."""
    configure_streamable_http(host, port, stateless=stateless, server=server)
    import uvicorn

    # Same app and settings the SDK uses in run(transport="streamable-http"),
    # plus GET / and GET /healthz so platform health checks get HTTP 200.
    app = with_health_routes(server.streamable_http_app())
    uvicorn.run(
        app,
        host=server.settings.host,
        port=server.settings.port,
        log_level=server.settings.log_level.lower(),
    )


def main(argv: list[str] | None = None) -> None:
    """Console entry point. Without arguments the stdio behaviour is unchanged."""
    from .cli import resolve_options

    options = resolve_options(argv)
    if options.transport == "stdio":
        mcp.run(transport="stdio")
        return
    try:
        run_streamable_http(options.host, options.port, stateless=True)
    except RuntimeError as exc:
        raise SystemExit(str(exc)) from None


HEALTH_PATHS = frozenset({"/", "/healthz"})


def with_health_routes(app):
    """Wrap the Streamable HTTP ASGI app with plain HTTP 200 health endpoints."""

    async def wrapped(scope, receive, send):
        if (
            scope["type"] == "http"
            and scope.get("path") in HEALTH_PATHS
            and scope.get("method") in ("GET", "HEAD")
        ):
            body = b"ok"
            await send(
                {
                    "type": "http.response.start",
                    "status": 200,
                    "headers": [
                        (b"content-type", b"text/plain; charset=utf-8"),
                        (b"content-length", str(len(body)).encode()),
                    ],
                }
            )
            await send(
                {
                    "type": "http.response.body",
                    "body": b"" if scope["method"] == "HEAD" else body,
                }
            )
            return
        await app(scope, receive, send)

    return wrapped
