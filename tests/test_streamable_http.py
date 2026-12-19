import asyncio
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest
from mcp import ClientSession

from video_script_fidelity_mcp import __version__
from video_script_fidelity_mcp import server as server_module

streamable_http = pytest.importorskip("mcp.client.streamable_http")
streamablehttp_client = getattr(streamable_http, "streamable_http_client", None) or (
    streamable_http.streamable_http_client
)

ROOT = Path(__file__).resolve().parents[1]
SPECS = {p.stem: p.read_bytes().decode() for p in sorted((ROOT / "spec").glob("*.md"))}


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def wait_until_up(port: int, proc: subprocess.Popen, timeout: float = 20) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise AssertionError(f"server exited early: {proc.returncode}")
        try:
            with urllib.request.urlopen(
                f"http://127.0.0.1:{port}/healthz", timeout=1
            ) as resp:
                if resp.status == 200:
                    return
        except OSError:
            time.sleep(0.1)
    raise AssertionError("server did not start in time")


def stop(proc: subprocess.Popen) -> None:
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=10)
    assert proc.poll() is not None


async def exercise(port: int) -> dict:
    url = f"http://127.0.0.1:{port}/mcp"
    report = {}
    async with streamablehttp_client(url) as (read, write, _):
        async with ClientSession(read, write) as session:
            info = await session.initialize()
            report["initialize"] = {
                "name": info.serverInfo.name,
                "version": info.serverInfo.version,
            }
            assert info.serverInfo.name == "video-script-fidelity-mcp"
            assert info.serverInfo.version == __version__
            names = sorted(t.name for t in (await session.list_tools()).tools)
            report["list_tools"] = names
            assert names == sorted(
                [
                    "get_fidelity_spec",
                    "check_script_fidelity",
                    "strip_engineering_artifacts",
                    "check_batch_gate",
                    "check_dialogue_line_diff",
                ]
            )
            result = await session.call_tool(
                "check_script_fidelity", {"script_text": "△ 他心想。"}
            )
            assert not result.isError, result
            data = json.loads(result.content[0].text)
            report["call_tool check_script_fidelity"] = data
            assert data["violations"][0]["rule_id"] == "R1"
            gate = await session.call_tool(
                "check_batch_gate", {"episodes": [{"episode": 1, "file_ep": 1}]}
            )
            gate_data = json.loads(gate.content[0].text)
            report["call_tool check_batch_gate"] = gate_data
            assert gate_data["status"] == "PASS"
            spec = await session.call_tool("get_fidelity_spec", {})
            assert spec.content[0].text == (
                SPECS["fidelity_rules"] + "\n" + SPECS["batch_gate_policy"]
            )
            report["call_tool get_fidelity_spec"] = "both texts OK"
    return report


def start_server(args, env_extra):
    env = {k: v for k, v in os.environ.items() if k not in {"MCP_HOST", "MCP_PORT", "PORT"}}
    env.update(env_extra)
    return subprocess.Popen(
        [sys.executable, "-m", "video_script_fidelity_mcp", *args],
        cwd=ROOT,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )


def test_streamable_http_end_to_end_cli_port():
    port = free_port()
    proc = start_server(
        ["--transport", "streamable-http", "--port", str(port)], {}
    )
    try:
        wait_until_up(port, proc)
        report = asyncio.run(asyncio.wait_for(exercise(port), timeout=30))
        print("streamable-http", json.dumps(report, ensure_ascii=False))
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=3) as resp:
            assert resp.status == 200
    finally:
        stop(proc)


def test_streamable_http_port_from_environment():
    port = free_port()
    proc = start_server(
        ["--transport", "streamable-http"], {"PORT": str(port), "MCP_HOST": "127.0.0.1"}
    )
    try:
        wait_until_up(port, proc)
        report = asyncio.run(asyncio.wait_for(exercise(port), timeout=30))
        assert report["initialize"]["version"] == __version__
    finally:
        stop(proc)


def test_stateless_requests_need_no_session_header():
    """Stateless mode accepts a JSON-RPC initialize without prior session state."""
    port = free_port()
    proc = start_server(
        ["--transport", "streamable-http", "--port", str(port)], {}
    )
    try:
        wait_until_up(port, proc)
        body = json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-06-18",
                    "capabilities": {},
                    "clientInfo": {"name": "raw", "version": "1"},
                },
            }
        ).encode()
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/mcp",
            data=body,
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json, text/event-stream",
            },
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            assert resp.status == 200
            text = resp.read().decode()
        assert "video-script-fidelity-mcp" in text
    finally:
        stop(proc)


def test_configure_sets_host_port_and_stateless():
    if not server_module.supports_streamable_http():
        pytest.skip("installed MCP SDK has no Streamable HTTP support")
    settings = server_module.mcp.settings
    before = (settings.host, settings.port, settings.stateless_http)
    try:
        server_module.configure_streamable_http("0.0.0.0", 8123, stateless=True)
        assert settings.host == "0.0.0.0"
        assert settings.port == 8123
        assert settings.stateless_http is True
    finally:
        settings.host, settings.port, settings.stateless_http = before
