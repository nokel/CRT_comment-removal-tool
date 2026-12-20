"""For hosts that control when their model is invoked."""
from policy import generation_policy


async def generate_with_crt(session, generate, *, allow=()):
    """Only call generate(policy_text) after a valid MCP response for this task."""
    choices = list(allow)
    expected = generation_policy(choices)
    result = await session.call_tool("get_generation_policy", {"allow": choices})
    if result.isError or result.structuredContent != {"policy": expected}:
        raise RuntimeError("Missing or mismatched crt policy. Generation did not start.")
    return await generate(result.structuredContent["policy"])
