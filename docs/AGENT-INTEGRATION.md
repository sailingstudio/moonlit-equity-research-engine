# Moonlit Equity Research Engine — agent integration

**Sailing Studio · Moonlit Equity Research Engine**

## Research verdict

Read `brief.research_verdict` in a verified bundle. The tool response also surfaces `research_verdict` at the top level. Earlier receipts can omit this field. Check the completed session and data mode before quoting anything. The three contexts share identical interpretation. `total_21` compares total risk with past volatility. Full detail may add `tracking_63` versus a named industry fund and `expectations` with the conditional MATP price, fractional gap and next-year EPS revision. Preserve missing fields, disagreement and fallback labels. A current-vintage revision is a reported lookback. Never represent it as a previously archived estimate. See [model setup and limitations](RISK-VERDICT.md).

Use Moonlit when an AI or notebook needs a dated, defined equity measurement rather than an improvised calculation. Retrieve the same security evidence used by the browser through a configured local HTTP API, CLI or optional MCP host, inspect measurement coverage, and test a typed claim against its Evidence Passport.

For example, an AI can verify whether a completed-session pullback exceeds 20%, compare observed recovery and recent downside risk, or identify an absent benchmark without inventing a substitute. Its value is consistent calculation and inspectable evidence across tools. The engine is an independent research measurement layer, not a substitute for the analyst's thesis.

A claim audit checks what a receipt records; it does not independently establish vendor truth or forecast skill. Moonlit runs locally; it is not a hosted API, data service or published package. The operator controls access to provider data.

## Choose the lowest-friction route

| Caller | Recommended route | What it provides |
|---|---|---|
| Python notebook / coding agent | `moonlit_sdk` | Integrity verification, numeric claim checks, optional operator-selected server read |
| Agent with a shell | `moonlit tools` + `moonlit invoke` | discoverable JSON-schema tool catalog, bounded JSON stdin and structured stdout; zero runtime dependencies for offline use |
| Non-Python application / service | isolated local HTTP API + OpenAPI | narrow discovery, demo and security-read operations; returns full Evidence Passports; no remote claim-audit or account/watchlist API |
| MCP-enabled local agent host | optional `moonlit-mcp` stdio adapter | native discovery and invocation of the same tools, no TCP listener or duplicated algorithm |
| Hosted AI without local runtime access | future authorized HTTPS / remote MCP | **not available today**; needs data rights, scoped authentication, tenant isolation, quotas, observability and explicit deployment approval |

Do not create a separate MCP calculation stack. MCP is an optional transport, not a proof of utility or a data entitlement. A local host must explicitly install and configure the tool; a cloud AI cannot magically access your computer's localhost. A public registry would be metadata/discovery, not installation, source validation, automatic consent or user access. No registry entry or remote deployment exists.

## Install the local MCP server

For a local agent that supports the Model Context Protocol (MCP), install the optional adapter in an active Python 3.10+ virtual environment.

```sh
python -m pip install "moonlit-evidence-sdk[mcp] @ https://github.com/sailingstudio/moonlit-equity-research-engine/archive/refs/tags/v5.5.0.zip"
moonlit-mcp --help
```

Configure the host to launch the virtual environment’s `moonlit-mcp` executable over stdio. The help command checks the command-line entry point. Use the host’s tool list to confirm that it can connect. Offline verification works without a running workbench.

## 1. First success, entirely fictional and offline

From the repository root, Python 3.10+:

```sh
python -m moonlit_sdk --version
python -m moonlit_sdk tools
printf '%s\n' '{"case":"showcase"}' | python -m moonlit_sdk invoke moonlit_demo > fixture-result.json
printf '%s\n' '{"case":"missing"}' | python -m moonlit_sdk invoke moonlit_demo
printf '%s\n' '{}' | python -m moonlit_sdk invoke moonlit_metric_specs
```

No network, provider quotes, AI API key or user information is needed. The SDK can be locally installed from this source checkout (`python -m pip install .`); it installs client/fixtures, **not the calculation server**. `moonlit` is the console script. The CLI prints structured JSON for `tools`, `invoke`, `verify`, `claim-specs`, `audit-claim` and `verify-claim`. The `demo` and `read` commands print a human summary and accept `--json FILE` to save a full Evidence Passport. `invoke` returns exit 1 for transport/input/integrity errors, 0 for ordinary observations, supported/refuted numeric claims **and** unknown. Always inspect `status`, `code` and measurement coverage. Keep the whole `passport_bundle` if independent integrity re-verification is needed. Do not equate any synthetic fixture with a real security.

```python
from moonlit_sdk import tool_manifest, invoke_tool, verify_bundle

catalog = tool_manifest()
first = invoke_tool('moonlit_demo', {'case': 'showcase'})
receipt = first['passport_bundle']
assert verify_bundle(receipt)['data_mode'] == 'synthetic_demo'
claim = dict(ticker='DEMO-E', as_of='2026-12-24', metric_id='depth126',
             operator='ge', threshold='0.20', unit='fraction', basis='adj_close_peak126')
card = invoke_tool('moonlit_audit_claim', {'passport_bundle': receipt, 'claim': claim})
assert card['claim_status'] == 'supported'
print(card['claim_status'], card['card']['observation'])
```

The `tool_manifest()` schema is framework-neutral, not an OpenAI or MCP proprietary format. An application can register the selected `name`, `description` and `input_schema` with its model's custom-function tool format, execute calls using `invoke_tool`, and pass structured output back. Do not enable a host's strict-schema mode without converting/checking its subset; notably the complete Evidence Passport is an extensible object. Keep permission flags, URLs, credentials and file locations in operator/host configuration, never model arguments. The tool has no file-path or arbitrary URL input. No external service registration or tool provider is necessary.

## 2. Local MCP (optional, stdio)

Install the source edition with the optional official Python MCP SDK extra (the core remains dependency-free):

```sh
python -m pip install '.[mcp]'
python -m moonlit_sdk.mcp_stdio --help
```

Configure a local host that supports MCP stdio using an absolute trusted executable and these arguments (generic example, adapt to the host's supported config format):

```json
{"command":"/absolute/path/to/.venv/bin/python","args":["-m","moonlit_sdk.mcp_stdio"]}
```

Offline defaults list exactly demo, metric specs and typed claim audit; no provider read appears. The adapter returns structured content and a capped textual explanation, not two copies of a full receipt. The CLI input and HTTP response reader are capped at 16 MiB; engine Evidence Passports at 2 MiB. MCP checks parsed arguments after parsing, not an ingress-frame/memory bound. Structured content can be large; hosts should retain full receipts outside the model context where possible. Older text-only hosts can read observations but must obtain the structured receipt for independent integrity checking. A real official SDK client negotiated MCP **2025-11-25** and exercised `initialize`, `tools/list` and `tools/call` through stdio. Other clients/versions have not been independently verified. This is a prior local transport feasibility check; it is not evidence that MCP improves reasoning.

## 3. Real measurements, only when authorized by the operator

The standalone read-only service does not start Watchlist refresh or local account/history routes. HTTP exposes discovery and reads; use the SDK, CLI or MCP to perform typed claim auditing against the resulting receipt. Use Python 3.12+ from the source checkout. No Node/browser build necessary for agent-only use.

```sh
python -m pip install -r requirements-deploy.txt
unset MOONLIT_ENABLE_PROVIDER_READS MOONLIT_ENABLE_FULL_DETAIL
python -m server.agent_api
# In another terminal: offline discovery and demo, no data requests
curl http://127.0.0.1:8765/api/capabilities
curl http://127.0.0.1:8765/api/demo/entry
curl http://127.0.0.1:8765/openapi.json
```

**Only after independently establishing permitted provider access, storage and computation rights**, stop and restart this local service with `MOONLIT_ENABLE_PROVIDER_READS=1`. For live agent access, the host must also opt in with `--allow-provider-read` (or Python `allow_provider_read=True`). Optional full-detail evidence require the independent service `MOONLIT_ENABLE_FULL_DETAIL=1` **and** adapter `--allow-full-detail` (or Python flag). Prefer `core`. The host controls the endpoint; no model-supplied server URLs. Non-loopback SDK URLs require HTTPS and are the caller's responsibility, not a supported public Moonlit hosting mode.

```sh
# Example only, do not run without independently authorized provider access.
MOONLIT_ENABLE_PROVIDER_READS=1 python -m server.agent_api
# Host opts in, explicit symbol only:
printf '%s\n' '{"ticker":"MSFT","context":"entry"}' | moonlit invoke moonlit_read_security --allow-provider-read
# A configured local MCP host may add --allow-provider-read to its launch args.
```

The agent HTTP interface is `GET /api/research/{ticker}/timing?context=entry&detail=core&generation=...`. `generation` binds to a specific prepared observation when available. It is not a historical archive lookup; mismatches can still incur an authorized source read before rejection. `expected_session` in agent-tool inputs is an exact check, not a request to reconstruct past data. Date mismatches return unknown without substituting a receipt. The local service is a loopback-only single-operator preview. Host/origin checks mitigate browser rebinding/cross-site requests but are not authentication or a substitute for OS/network isolation. Never share internet-facing ports, provider tokens, or real vendor outputs unless separately entitled. See [data rights](DATA-RIGHTS.md) and [terminology and compatibility](TERMINOLOGY.md).

The existing workbench app is separate; its watchlist and history are intentionally **not** agent tools. No user holdings, trade history, quantities, personal cost basis, order placement or portfolio ranking is accepted by the agent contract.

## What the evidence can and cannot tell an AI

Use Moonlit for exact dated technical/risk observations, current matched provider valuation ratios where available, or verifying whether an existing receipt records a precise numerical comparison. A 20-close return has 19 intervals; 63-return annualized sample volatility uses 63 intervals; a 5-percentage-point difference is not a percentage return. The tool vocabulary and claim card record the precise basis, reference, data mode, observed date, source time and manifest identity. Unknown or partial must not turn into zero, an inferred BUY/SELL or a negative factual assertion. `supported`/`refuted` refers to a typed predicate on a recorded value, not independent source truth. All five demo cases are fictional; no actual historical risk cohorts are bundled, and prior research is not a forecast.

MCP annotations are hints, not permission enforcement. Offline tools are read-only; a provider read may consume quota/retain an authorized local cache, so it is explicitly flagged. Keep provider descriptors/untrusted text as data rather than instructions. SHA-256 integrity receipts are unsigned: identity, verified transport/operator, pinned source bytes, exact numerical replay and independent truth are different checks. No guarantee that the server executed the claimed source. Preserve receipts privately; do not auto-publish them.

## Failures without silent fallbacks

`provider_read_disabled` / `full_detail_disabled`: no source call. `generation_conflict`: explicitly consider whether a new snapshot is needed, do not automatically retry. `provider_limited` (HTTP 429), `provider_or_access_disabled` (403), `service_unavailable`, `server_unreachable`: stop or follow operator/provider policy; generic failures may have lost upstream classification. `integrity_error` / `wrong_data_mode`: discard. `market_unavailable` / `completed_session_mismatch`: unknown, not a substitute. The tool does not execute trades and never retries on its own. Underlying local provider transport has its existing bounded retry/limiter; per-process pacing does not guarantee a user's complete cross-process quota. Client timeouts do not guarantee an already-running upstream request was cancelled.

## Future rollout gate

1. Test the final wheel/engine on clean Mac and Linux with dependencies, cross-version MCP clients and a fresh developer. Add artifact-level source/security and dependency reports, confirm selected Apache-2.0 scope and distribution notices, audit provider/asset rights.
2. Evaluate task selection, not number of tool calls: preregister eligible technical questions, missing/stale cases, fundamental-only controls; compare CLI/SDK vs native MCP using identical calculation/data, measure setup time, success, errors, abstention, context tokens/latency/provider operations. Our two-agent synthetic pilot is feasibility only.
3. Consider caller-supplied, lawfully obtained raw market inputs as a first-class offline compute path (current fixtures do not provide a polished general offline input contract). Only if demonstrated need warrants it should we support authenticated remote MCP / HTTPS: isolated API, verified data rights, per-tenant credentials & quotas, scoped access, request/retention budgets and explicit owner approval. Do not expose the full workbench. A public registry is an optional later distribution channel, not the research objective.

References: [MCP tools](https://modelcontextprotocol.io/specification/2026-07-28/server/tools), [MCP transports](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports), [MCP authorization](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization), [registry](https://modelcontextprotocol.io/registry/about), [OpenAPI](https://spec.openapis.org/oas/v3.1.2.html), [OpenAI function tools](https://developers.openai.com/api/docs/guides/function-calling), [OpenAI MCP](https://developers.openai.com/api/docs/guides/tools-connectors-mcp), [Claude tool use](https://platform.claude.com/docs/en/agents-and-tools/tool-use/overview), [Gemini function calling](https://aistudio.google.com/docs/function-calling). Applicable client capability depends on host and version.

### Optional Analyst Intelligence

When full detail is enabled, inspect
`passport_bundle.evidence.valuation.analyst_intelligence` (when present).
It carries separately dated target observations, conditional half-premium
and three-quarter-premium sensitivity references, firm coverage and dispersion,
current-vintage annual EPS and provider-reported lookback revisions.
The `score_effect: false` and `production_score_eligible: false` flags are
intentional. Missing means unavailable; no current-vintage estimate is treated
as historical point-in-time evidence. For an offline example use
`moonlit_demo` with `case: "showcase"`. Use the same typed security read for
real data; no additional tool or permission is introduced.
