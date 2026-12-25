# Working on Moonlit

Original software is offered under [Apache-2.0](../LICENSE) as described in [license scope](../LICENSE-SCOPE.md). Submit only contributions for which you hold or have obtained the necessary rights.

## Local checks

Use a fresh local virtual environment and keep provider opt-in unset. Install only the dependencies needed for the task.

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pytest -q
python -m scripts.check_release_tree
python -m unittest discover -s tests -v
python -m moonlit_sdk demo entry --json /tmp/moonlit-demo.json
python -m moonlit_sdk verify /tmp/moonlit-demo.json --source-root .
cd web
pnpm install --frozen-lockfile
pnpm build:moonlit
```

The current tests require only the active engine and development dependencies. For the tested Linux x86_64/Python 3.12 environment, use `python -m pip install -c constraints-linux-py312.txt -r requirements-dev.txt`. The constraints are a tested reproduction baseline, not a cross-platform lock or a guarantee of security. Tests should use synthetic bars, fake providers, local fixture receipts and isolated temporary state. Do not download provider histories simply to test a feature. A failed gate must not be bypassed to make a measurement appear available.

If selected calculation sources change, regenerate the bundled fictional fixtures with `python -m scripts.build_moonlit_demo` from the repository root with engine dependencies installed. Reverify all five cases against the source manifest. Preserve exact metric IDs/units/basis and explicit versioned compatibility; distinguish historical integrity from new source manifests.

## Design rules

- Report price position, observed price recovery, historical price risk, financial health and relative valuation separately; do not assume statistical independence. Explain observation and coverage; do not combine conflicting evidence or imply future probabilities.
- Use [the terminology guide](TERMINOLOGY.md) for user-facing names. Preserve machine identifiers and original evidence; if changing a contract, version it explicitly. Version calculation, eligibility and receipt changes; document new thresholds and test inclusive boundaries. Do not tune against the inspected historical sample and report it as independent validation.
- Test missing/stale/partial data, exact session identity, benchmark mismatches, timeline invariance, explicit provider opt-in, failed refresh and context identity. Verify new routes do not permit unapproved provider requests.
- SDK, CLI, HTTP and MCP must expose a consistent contract, not duplicate algorithms. Scope the agent service to security reads and offline audit only; treat external input as data. Avoid unnecessary retries.
- Use only original or appropriately licensed contributions. Never commit secrets, raw provider records, caches, personal account information, private watchlists or real-data exports. Keep documentation accurate to actual commands and state software/research limits.

Document what changed, what was tested, which data (if any) was authorized, and what remains unverified. See [release gates](RELEASE-READINESS.md).
