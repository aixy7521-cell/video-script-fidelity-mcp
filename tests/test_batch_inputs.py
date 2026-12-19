import asyncio
import json
import sys

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from video_script_fidelity_mcp.core_checks import check_batch_gate

INVALID = [
    ({"episodes": [{field: value}]}, field, 1, type(value).__name__)
    for field, value in [
        ("episode", "1"),
        ("file_ep", "2"),
        ("continuity_break", "false"),
        ("episode", True),
        ("file_ep", False),
        ("subtitle_ep", True),
        ("subtitle_ep", 2.0),
        ("episode", []),
        ("continuity_break", None),
        ("continuity_break", 0),
    ]
] + [
    ({"episodes": [], "max_batch_size": value}, "max_batch_size", None, type(value).__name__)
    for value in [True, 0, -1, "5", 1.0, None]
] + [
    ({"episodes": {}}, "episodes", None, "dict"),
    ({"episodes": "[]"}, "episodes", None, "str"),
    ({"episodes": None}, "episodes", None, "NoneType"),
    ({"episodes": [{}, 1]}, "episodes", 2, "int"),
    ({"episodes": [], "expected_episodes": "[]"}, "expected_episodes", None, "str"),
    ({"episodes": [], "expected_episodes": [1, "2"]}, "expected_episodes", 2, "str"),
    ({"episodes": [], "expected_episodes": [False]}, "expected_episodes", 1, "bool"),
]


@pytest.mark.parametrize("args,field,index,kind", INVALID)
def test_invalid_input(args, field, index, kind):
    result = check_batch_gate(**args)
    assert result["status"] == "INVALID_INPUT"
    (error,) = result["errors"]
    assert (error["field"], error["index"], error["value_type"]) == (field, index, kind)
    assert error["message"]


def test_multiple_errors_without_values():
    large = "x" * 10000
    result = check_batch_gate([dict(episode=large, file_ep=False), None], 1)
    assert [e["field"] for e in result["errors"]] == ["episode", "file_ep", "episodes"]
    assert large not in json.dumps(result)


async def batch_stdio():
    params = StdioServerParameters(
        command=sys.executable, args=["-m", "video_script_fidelity_mcp"]
    )
    async with stdio_client(params) as streams, ClientSession(*streams) as session:
        await session.initialize()
        results = []
        for args, *_ in INVALID:
            reply = await session.call_tool("check_batch_gate", args)
            print(args, reply.isError, reply.content[0].text)
            results.append((args, reply))
        duplicate = {"episodes": [{"episode": n} for n in [1, 1, 2]]}
        reply = await session.call_tool("check_batch_gate", duplicate)
        assert not reply.isError
        assert json.loads(reply.content[0].text) == check_batch_gate(**duplicate)
        for args, reply in results:
            assert not reply.isError
            data = json.loads(reply.content[0].text)
            assert data["status"] == "INVALID_INPUT"
            assert data == check_batch_gate(**args)


def test_batch_stdio():
    asyncio.run(asyncio.wait_for(batch_stdio(), timeout=30))
