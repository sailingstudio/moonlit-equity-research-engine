#!/bin/sh
# Offline, from repository root with requirements-dev and locked Node dependencies installed.
set -eu
python -m pytest -q
python -m scripts.check_release_tree
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT HUP INT TERM
python -m moonlit_sdk demo entry --json "$out/entry.json"
python -m moonlit_sdk verify "$out/entry.json" --source-root .
python -m moonlit_sdk demo showcase --json "$out/showcase.json"
python -m moonlit_sdk verify "$out/showcase.json" --source-root .
# A successful command can legitimately return unknown; assert the advertised
# result, not only the process exit code. This is the README first-success gate.
for pair in '0.20 supported' '0.23 refuted'; do
    set -- $pair
    python -m moonlit_sdk audit-claim "$out/showcase.json" \
      --ticker DEMO-E --as-of 2026-12-24 --metric depth126 \
      --op ge --threshold "$1" --unit fraction --basis adj_close_peak126 \
      --json "$out/card.json"
    python -c 'import json,sys; card=json.load(open(sys.argv[1])); assert card["status"]==sys.argv[2], card' "$out/card.json" "$2"
    python -m moonlit_sdk verify-claim "$out/showcase.json" "$out/card.json"
done
python -m moonlit_sdk demo missing
(cd web && pnpm build:moonlit)
