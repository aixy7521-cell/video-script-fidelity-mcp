import pytest

from video_script_fidelity_mcp.cli import resolve_options


def test_defaults():
    options = resolve_options([], {})
    assert options.transport == "stdio"
    assert options.host == "127.0.0.1"
    assert options.port == 8000


def test_explicit_stdio_matches_default():
    assert resolve_options(["--transport", "stdio"], {}) == resolve_options([], {})


def test_streamable_http_selected():
    assert resolve_options(["--transport", "streamable-http"], {}).transport == (
        "streamable-http"
    )


def test_unknown_transport_rejected():
    with pytest.raises(SystemExit):
        resolve_options(["--transport", "sse"], {})


def test_host_env_and_cli_precedence():
    assert resolve_options([], {"MCP_HOST": "0.0.0.0"}).host == "0.0.0.0"
    assert (
        resolve_options(["--host", "localhost"], {"MCP_HOST": "0.0.0.0"}).host
        == "localhost"
    )
    assert resolve_options([], {"MCP_HOST": "  "}).host == "127.0.0.1"


def test_port_env_precedence():
    assert resolve_options([], {"PORT": "10000"}).port == 10000
    assert resolve_options([], {"MCP_PORT": "9001", "PORT": "10000"}).port == 9001
    assert (
        resolve_options(
            ["--port", "9100"], {"MCP_PORT": "9001", "PORT": "10000"}
        ).port
        == 9100
    )
    assert resolve_options([], {"MCP_PORT": "", "PORT": "10000"}).port == 10000


@pytest.mark.parametrize(
    "argv, env",
    [
        (["--port", "0"], {}),
        (["--port", "70000"], {}),
        (["--port", "abc"], {}),
        ([], {"PORT": "http"}),
        ([], {"MCP_PORT": "-1"}),
    ],
)
def test_invalid_ports_rejected(argv, env):
    with pytest.raises(SystemExit):
        resolve_options(argv, env)


def test_no_args_uses_process_argv(monkeypatch):
    monkeypatch.setattr("sys.argv", ["video-script-fidelity-mcp"])
    monkeypatch.delenv("MCP_HOST", raising=False)
    monkeypatch.delenv("MCP_PORT", raising=False)
    monkeypatch.delenv("PORT", raising=False)
    options = resolve_options()
    assert (options.transport, options.host, options.port) == (
        "stdio",
        "127.0.0.1",
        8000,
    )
