import asyncio
from typing import Any

import pytest

from evolab import Problem

pytest.importorskip("mcp")

from mcp import Client

from evolab.mcp_server import mcp

EXPECTED_TOOLS = {"problems", "problem", "sample_parents", "evaluate", "submit", "leaderboard", "candidate"}


async def call(client: Client, tool: str, **arguments: Any) -> Any:
    result = await client.call_tool(tool, arguments)
    assert not result.is_error, result.content
    return result.structured_content


def test_agent_loop_through_mcp(toy_problem: Problem) -> None:
    async def scenario() -> None:
        async with Client(mcp) as client:
            names = {t.name for t in (await client.list_tools()).tools}
            assert names >= EXPECTED_TOOLS
            assert "holdout" not in " ".join(names)

            listed = await call(client, "problems")
            assert "toy" in str(listed)

            statement = await call(client, "problem", name="toy")
            assert statement["direction"] == "maximize"

            dry_run = await call(client, "evaluate", name="toy", code="def f(x):\n    return x * x\n")
            assert dry_run["score"] == 9

            first = await call(
                client, "submit", name="toy", code="def f(x):\n    return x\n", note="identity"
            )
            second = await call(
                client, "submit", name="toy", code="def f(x):\n    return x * x\n", parent_id=first["id"]
            )
            assert second["is_best"]

            board = await call(client, "leaderboard", name="toy")
            assert [c["id"] for c in board["top"]] == [second["id"], first["id"]]

            parents = await call(client, "sample_parents", name="toy", k=2)
            assert parents["result"][0]["id"] == second["id"]

            stored = await call(client, "candidate", candidate_id=first["id"])
            assert stored["note"] == "identity"

    asyncio.run(scenario())
