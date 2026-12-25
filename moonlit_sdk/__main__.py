from __future__ import annotations
import argparse, json, sys
from pathlib import Path
from urllib.error import URLError
from .client import CASES, MAX_BUNDLE_BYTES, load_demo, read_security, summarize
from .passport import verify_bundle, verify_source, CONTEXTS, VerificationError
from .claims import audit_claim, Claim, metric_specs, verify_claim_card
from .agent_tools import tool_manifest, invoke_tool, VERSION as TOOL_VERSION
from . import __version__


def _load_bounded(path: Path):
    with path.open('rb') as f:raw=f.read(MAX_BUNDLE_BYTES+1)
    if len(raw)>MAX_BUNDLE_BYTES:raise VerificationError('File exceeds the 16 MiB evidence bound.')
    return json.loads(raw)

def main(argv=None):
    parser = argparse.ArgumentParser(prog='moonlit', description='Read and verify Moonlit Equity Research Engine evidence, by Sailing Studio. No trading or holdings.')
    parser.add_argument('--version',action='version',version=__version__)
    sub = parser.add_subparsers(dest='command', required=True)
    demo = sub.add_parser('demo', help='Offline fictional case; no account or internet required')
    demo.add_argument('case', choices=CASES, default='entry', nargs='?')
    read = sub.add_parser('read', help='Read one security from your own running Moonlit API')
    read.add_argument('ticker'); read.add_argument('--base-url', default='http://127.0.0.1:8765'); read.add_argument('--context', choices=CONTEXTS, default='entry'); read.add_argument('--detail', choices=('core','full'), default='core'); read.add_argument('--generation')
    verify = sub.add_parser('verify', help='Verify exact bundle hashes and context consistency'); verify.add_argument('file', type=Path); verify.add_argument('--source-root', type=Path, help='Also compare selected source digests against your local engine checkout')
    tools = sub.add_parser('tools', help='List protocol-neutral agent tools as JSON')
    tools.add_argument('--allow-provider-read', action='store_true', help='Advertise operator-authorized provider read tool')
    tools.add_argument('--allow-full-detail',action='store_true',help='Advertise separately authorized additional evidence')
    invoke = sub.add_parser('invoke', help='Invoke one agent tool from a bounded stdin JSON object, output JSON only')
    invoke.add_argument('tool'); invoke.add_argument('--allow-provider-read', action='store_true', help='Operator opt-in to a provider read')
    invoke.add_argument('--allow-full-detail',action='store_true',help='Operator opt-in to additional provider evidence')
    invoke.add_argument('--base-url', default='http://127.0.0.1:8765', help='Operator-selected local/research server, never a tool argument')
    invoke.add_argument('--timeout', type=float, default=90, help='Operator read timeout seconds (1–180)')
    sub.add_parser('claim-specs', help='List supported exact numeric assertion metric/unit/basis tokens')
    audit = sub.add_parser('audit-claim', help='Compare a typed numeric threshold with an existing Evidence Passport (no source or prediction verification)')
    audit.add_argument('file',type=Path);audit.add_argument('--ticker',required=True);audit.add_argument('--as-of',required=True)
    audit.add_argument('--metric',required=True);audit.add_argument('--op',required=True);audit.add_argument('--threshold',required=True)
    audit.add_argument('--unit',required=True);audit.add_argument('--basis',required=True);audit.add_argument('--reference')
    audit.add_argument('--json',type=Path,help='Save compact claim card JSON')
    verifycard = sub.add_parser('verify-claim',help='Reconstruct an existing claim card against its original integrity-checked Evidence Passport')
    verifycard.add_argument('file',type=Path);verifycard.add_argument('card',type=Path)
    for p in (demo,read):
        p.add_argument('--json', type=Path, help='Save the complete Evidence Passport as JSON')
    args = parser.parse_args(argv)
    try:
        if args.command=='tools':
            print(json.dumps(tool_manifest(allow_provider_read=args.allow_provider_read,allow_full_detail=args.allow_full_detail),indent=2,ensure_ascii=False));return 0
        if args.command=='invoke':
            def strict_pairs(pairs):
                obj={}
                for key,value in pairs:
                    if key in obj:raise ValueError('Duplicate JSON member')
                    obj[key]=value
                return obj
            try:
                raw=sys.stdin.buffer.read(MAX_BUNDLE_BYTES+1)
                if len(raw)>MAX_BUNDLE_BYTES or not 1<=args.timeout<=180:raise ValueError('Tool input bound exceeded')
                value=json.loads(raw,object_pairs_hook=strict_pairs,parse_constant=lambda _:(_ for _ in ()).throw(ValueError('Nonfinite JSON')))
                result=invoke_tool(args.tool,value,allow_provider_read=args.allow_provider_read,base_url=args.base_url,timeout=args.timeout,allow_full_detail=args.allow_full_detail)
            except (ValueError,TypeError,RecursionError):
                result={'version':TOOL_VERSION,'status':'error','code':'invalid_json_or_bound','message':'Provide a bounded finite JSON object and valid operator timeout.'}
            print(json.dumps(result,ensure_ascii=False,allow_nan=False,separators=(',',':')));return 1 if result['status']=='error' else 0
        if args.command=='claim-specs':
            print(json.dumps(metric_specs(),indent=2,ensure_ascii=False));return 0
        if args.command=='audit-claim':
            if args.json and (args.json.resolve()==args.file.resolve() or (args.json.exists() and args.file.exists() and args.json.samefile(args.file))):
                raise ValueError('Claim output must not overwrite the original Evidence Passport.')
            claim=Claim(args.ticker.strip().upper(),args.as_of,args.metric,args.op,args.threshold,args.unit,args.basis,args.reference.strip().upper() if args.reference else None)
            result=audit_claim(_load_bounded(args.file),claim)
            encoded=json.dumps(result,indent=2,ensure_ascii=False,allow_nan=False)+'\n'
            if args.json:args.json.write_text(encoded,encoding='utf-8')
            print(encoded,end='');return 0
        if args.command=='verify-claim':
            result=verify_claim_card(_load_bounded(args.card),_load_bounded(args.file))
            print(json.dumps(result,indent=2,ensure_ascii=False));return 0
        if args.command=='verify':
            bundle=_load_bounded(args.file);result=verify_bundle(bundle)
            if args.source_root:result['source_check']=verify_source(bundle,args.source_root)
            print(json.dumps(result, indent=2, ensure_ascii=False)); return 1 if args.source_root and result['source_check']['status']!='selected_source_matches' else 0
        bundle = load_demo(args.case) if args.command=='demo' else read_security(args.ticker,base_url=args.base_url,context=args.context,detail=args.detail,generation=args.generation)
        if args.json:
            args.json.write_text(json.dumps(bundle, indent=2, ensure_ascii=False, allow_nan=False)+'\n', encoding='utf-8')
        print(summarize(bundle)); return 0
    except (VerificationError, OSError, URLError, ValueError, RecursionError) as exc:
        print(f'Moonlit: {exc}', file=sys.stderr); return 1

if __name__ == '__main__':
    raise SystemExit(main())
