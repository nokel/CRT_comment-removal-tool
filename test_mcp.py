"""Integration test. Requires the official mcp package only for this test."""
import asyncio
from pathlib import Path
import sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from preflight import generate_with_crt

params = StdioServerParameters(command=sys.executable, args=[
    '-B', str(Path(__file__).resolve().with_name('crt.py')), 'mcp'])


async def exercise(language, code):
    async with stdio_client(params) as streams, ClientSession(*streams) as s:
        init = await s.initialize()
        assert init.serverInfo.name == 'crt'
        assert 'get_generation_policy' in init.instructions
        await s.send_ping()
        tools = await s.list_tools()
        assert {t.name for t in tools.tools} == {'get_generation_policy', 'detect_comments', 'remove_comments', 'restore_comments'}
        events = []
        async def fake_model(policy):
            assert 'without new comments' in policy
            events.append('model')
            return code
        class Observed:
            async def call_tool(self, name, args):
                assert name == 'get_generation_policy' and args == {'allow': []}
                result = await s.call_tool(name, args)
                events.append('policy')
                return result
        assert await generate_with_crt(Observed(), fake_model) == code
        assert events == ['policy', 'model']
        assert (await s.call_tool('get_generation_policy', {'code': code})).isError
        docs = await s.call_tool('get_generation_policy', {'allow': ['api_docs']})
        assert 'public API' in docs.structuredContent['policy']
        args = {'code': code, 'language': language}
        det = await s.call_tool('detect_comments', args)
        assert len(det.structuredContent['comments']) == 1
        res = await s.call_tool('remove_comments', args)
        assert not res.isError
        data = res.structuredContent
        assert data['removed'] == 1 and 'DROP' not in data['code']
        assert (await s.call_tool('remove_comments', dict(args, path='/tmp/x'))).isError
    # New agent, separate process, no session state.
    async with stdio_client(params) as streams, ClientSession(*streams) as s:
        await s.initialize()
        request = {'code': data['code'], 'undo': data['undo']}
        assert (await s.call_tool('restore_comments', request)).structuredContent['code'] == code
        assert (await s.call_tool('restore_comments', dict(request, code='changed'))).isError
    print(language, init.protocolVersion, 'passed')


async def main():
    await asyncio.gather(exercise('rust', 'fn main(){ let a=r#"//"#; } // DROP 🚲\n'),
                         exercise('cpp', 'int/** DROP */main(){return 0;}'),
                         exercise('c', 'const char *s="/*"; // DROP\r\n'))


if __name__ == '__main__':
    asyncio.run(main())
