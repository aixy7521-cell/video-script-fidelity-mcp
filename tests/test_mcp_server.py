import asyncio
import json
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from video_script_fidelity_mcp import __version__

ROOT = Path(__file__).resolve().parents[1]
SPECS = {p.stem: p.read_bytes().decode() for p in sorted((ROOT / "spec").glob("*.md"))}


async def smoke():
    params = StdioServerParameters(
        command=sys.executable, args=["-m", "video_script_fidelity_mcp"]
    )
    calls = {
        "get_fidelity_spec": {},
        "check_script_fidelity": {"script_text": "△ 他心想。"},
        "strip_engineering_artifacts": {"script_text": "[00:12] 店员：请进。"},
        "check_batch_gate": {"episodes": [{"episode": 1, "file_ep": 1}]},
        "check_dialogue_line_diff": {"before_text": "店员：请进。", "after_text": ""},
    }
    async with stdio_client(params) as streams, ClientSession(*streams) as session:
        info = await session.initialize()
        print("initialize", info.serverInfo)
        assert info.serverInfo.version == __version__
        names = {t.name for t in (await session.list_tools()).tools}
        print("list_tools", sorted(names))
        assert names == set(calls)
        uris = {str(r.uri) for r in (await session.list_resources()).resources}
        print("list_resources", sorted(uris))
        assert uris == {"spec://fidelity_rules", "spec://batch_gate_policy"}
        for name, original in SPECS.items():
            resource = await session.read_resource("spec://" + name)
            assert resource.contents[0].text == original
            print("read_resource", name, len(original.encode()), "bytes OK")
        for name, args in calls.items():
            result = await session.call_tool(name, args)
            assert not result.isError, result
            body = result.content[0].text
            if name == "get_fidelity_spec":
                assert (
                    body == SPECS["fidelity_rules"] + "\n" + SPECS["batch_gate_policy"]
                )
                print(name, "both texts OK")
                continue
            data = json.loads(body)
            print(name, data)
            if name == "check_script_fidelity":
                assert data["violations"][0]["rule_id"] == "R1"
            elif name == "strip_engineering_artifacts":
                assert data["cleaned_text"] == "店员：请进。"
            elif name == "check_batch_gate":
                assert data["status"] == "PASS"
            else:
                assert data["diff"] == 1
        for section, original in SPECS.items():
            result = await session.call_tool("get_fidelity_spec", {"section": section})
            assert result.content[0].text == original


def test_stdio():
    asyncio.run(asyncio.wait_for(smoke(), timeout=30))
