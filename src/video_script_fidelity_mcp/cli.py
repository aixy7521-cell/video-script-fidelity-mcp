"""Command-line parsing shared by the console script and ``python -m``."""

from __future__ import annotations

import argparse
import os
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

TRANSPORTS = ("stdio", "streamable-http")
DEFAULT_TRANSPORT = "stdio"
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8000


@dataclass(frozen=True)
class ServerOptions:
    transport: str
    host: str
    port: int


def _first_env(environ: Mapping[str, str], *names: str) -> tuple[str, str] | None:
    for name in names:
        value = environ.get(name)
        if value is not None and value.strip():
            return name, value.strip()
    return None


def _parse_port(text: str, source: str) -> int:
    try:
        port = int(text)
    except ValueError:
        raise ValueError(f"{source} must be an integer port, got {text!r}") from None
    if not 1 <= port <= 65535:
        raise ValueError(f"{source} must be between 1 and 65535, got {port}")
    return port


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="video-script-fidelity-mcp",
        description=(
            "Run the script fidelity MCP server over stdio (default) "
            "or Streamable HTTP."
        ),
    )
    parser.add_argument(
        "--transport",
        choices=TRANSPORTS,
        default=DEFAULT_TRANSPORT,
        help="Transport to serve. Default: stdio.",
    )
    parser.add_argument(
        "--host",
        default=None,
        help="Bind address for streamable-http. Precedence: --host > MCP_HOST > 127.0.0.1.",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=None,
        help="Bind port for streamable-http. Precedence: --port > MCP_PORT > PORT > 8000.",
    )
    return parser


def resolve_options(
    argv: Sequence[str] | None = None,
    environ: Mapping[str, str] | None = None,
) -> ServerOptions:
    """Parse CLI arguments and apply the documented environment precedence."""
    env = os.environ if environ is None else environ
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.host is not None:
        host = args.host
    else:
        found = _first_env(env, "MCP_HOST")
        host = found[1] if found else DEFAULT_HOST
    if not host.strip():
        parser.error("--host must not be empty")

    if args.port is not None:
        if not 1 <= args.port <= 65535:
            parser.error(f"--port must be between 1 and 65535, got {args.port}")
        port = args.port
    else:
        found = _first_env(env, "MCP_PORT", "PORT")
        if found is None:
            port = DEFAULT_PORT
        else:
            try:
                port = _parse_port(found[1], found[0])
            except ValueError as exc:
                parser.error(str(exc))

    return ServerOptions(transport=args.transport, host=host, port=port)
