import asyncio
import json
import os
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]


async def main():
    config = json.loads(
        (ROOT / "factmesh/data/blackboard_config.json").read_text(
            encoding="utf-8"
        )
    )

    server = ROOT / "packages/blackboard-mcp/dist/index.js"

    params = StdioServerParameters(
        command="node",
        args=[str(server)],
        cwd=str(ROOT),
        env={
            **os.environ,
            "CLAUDE_PROJECT_DIR": str(ROOT),
            "BLACKBOARD_MCP_OUTPUT": "json",
        },
    )

    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            result = await session.call_tool(
                "bb_get_state",
                arguments={
                    "blackboard_id": config["blackboard_id"],
                    "entry_status": "active,disputed,superseded",
                    "max_entries": 200,
                },
            )

            if result.isError:
                raise RuntimeError(result.content)

            state = json.loads(result.content[0].text)

            print("DOCUMENTS:")
            print(json.dumps(state["documents"], indent=2))

            print("\nWARRANTY ENTRIES:")

            for entry in state["entries"]:
                if "warranty" in entry["content"].lower():
                    print(json.dumps(entry, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
