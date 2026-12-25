"""Optional local MCP adapter for the same Moonlit protocol-neutral tools.

No network service or auto-installation. Operator-selected read permissions and
server URL are process arguments; never tool inputs. Uses the official MCP SDK.
"""
from __future__ import annotations

import argparse
import json
import sys
from .agent_tools import VERSION, invoke_tool, tool_manifest
from .client import summarize
from . import __version__


def make_server(*, allow_provider_read=False, base_url='http://127.0.0.1:8765', timeout=90, allow_full_detail=False):
    import anyio
    from mcp.server import Server
    from mcp import types
    manifest=tool_manifest(allow_provider_read=allow_provider_read,allow_full_detail=allow_full_detail)
    server=Server('Moonlit',version=__version__,instructions='Moonlit Equity Research Engine by Sailing Studio. '+manifest['use_when']+' '+manifest['do_not_use_when']+' '+manifest['trust_boundary'])
    lock=anyio.Lock()

    @server.list_tools()
    async def tools():
        return [types.Tool(name=t['name'],description=t['description'],inputSchema=t['input_schema'],
            annotations=types.ToolAnnotations(readOnlyHint=t['network']=='none',destructiveHint=False,
                idempotentHint=t['network']=='none',openWorldHint=t['network']!='none')) for t in manifest['tools']]

    @server.call_tool(validate_input=False)
    async def call(name, arguments):
        # One call at a time in this adapter; a shared operator server remains
        # responsible for global provider pacing. Do not retry on failure.
        async with lock:
            result=await anyio.to_thread.run_sync(lambda:invoke_tool(name,arguments,allow_provider_read=allow_provider_read,base_url=base_url,timeout=timeout,allow_full_detail=allow_full_detail))
        compact={k:v for k,v in result.items() if k!='passport_bundle'}
        if 'passport_bundle' in result:
            compact['summary']=summarize(result['passport_bundle'])[:8000]
            compact['receipt_note']='The complete integrity-checked Evidence Passport is in structuredContent.passport_bundle; preserve it privately. Text alone is not independently replayable.'
        return types.CallToolResult(content=[types.TextContent(type='text',text=json.dumps(compact,ensure_ascii=False,allow_nan=False,separators=(',',':')))],structuredContent=result,isError=result['status']=='error')
    return server


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--allow-provider-read',action='store_true')
    p.add_argument('--allow-full-detail',action='store_true')
    p.add_argument('--base-url',default='http://127.0.0.1:8765')
    p.add_argument('--timeout',type=float,default=90)
    args=p.parse_args(argv)
    if not 1<=args.timeout<=180:p.error('Timeout must be 1–180 seconds')
    try:
        import anyio
        from mcp.server.stdio import stdio_server
    except ImportError:
        print('Install the optional Moonlit MCP extra (pip install ".[mcp]") before using this adapter.',file=sys.stderr);return 1
    async def run():
        srv=make_server(allow_provider_read=args.allow_provider_read,base_url=args.base_url,timeout=args.timeout,allow_full_detail=args.allow_full_detail)
        async with stdio_server() as (r,w):
            await srv.run(r,w,srv.create_initialization_options())
    anyio.run(run);return 0

if __name__=='__main__':raise SystemExit(main())
