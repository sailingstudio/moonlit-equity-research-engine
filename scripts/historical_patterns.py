"""Build, query, or simulate a local conditional-event dataset without provider requests."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from src.historical_patterns import build_file, local_study, HORIZONS, STATE_NAMES
from src.strategy_lab import local_experiment


def study_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument('dataset', type=Path)
    parser.add_argument('ticker')
    parser.add_argument('--as-of', required=True)
    parser.add_argument('--horizon', type=int, choices=HORIZONS, default=63)
    parser.add_argument('--depth', type=int, default=40)
    parser.add_argument('--state', choices=['any', *list(STATE_NAMES.values())[1:]], default='retest')
    parser.add_argument('--risk', choices=['any', 'R1', 'R2', 'R3', 'R4'], default='R4')
    parser.add_argument('--scope', choices=['all', 'same_industry', 'own'], default='all')
    parser.add_argument('--weak-rebound', action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument('--negative-industry', action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument('--page', type=int, default=0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='operation', required=True)
    build = commands.add_parser('build')
    build.add_argument('csv', type=Path)
    build.add_argument('dataset', type=Path)
    build.add_argument('--source-label', required=True)
    build.add_argument('--as-of', required=True)
    build.add_argument('--signal-start', required=True)
    build.add_argument('--acknowledge-data-rights', action='store_true', required=True)
    study_arguments(commands.add_parser('query'))
    experiment = commands.add_parser('experiment')
    study_arguments(experiment)
    experiment.add_argument('--cost-bps', type=int, default=25)
    args = parser.parse_args()
    if args.operation == 'build':
        result = build_file(args.csv, args.dataset, source_label=args.source_label,
                            cutoff=args.as_of, signal_start=args.signal_start)
    else:
        params = dict(ticker=args.ticker, as_of=args.as_of, horizon=args.horizon,
                      depth=args.depth, state=args.state, risk=args.risk, scope=args.scope,
                      weak_rebound=args.weak_rebound, negative_industry=args.negative_industry,
                      page=args.page)
        if args.operation == 'experiment':
            result = local_experiment(str(args.dataset), cost_bps=args.cost_bps, **params)
        else:
            result = local_study(str(args.dataset), **params)
    print(json.dumps(result, indent=2, allow_nan=False))
    if result.get('status') == 'unavailable':
        raise SystemExit(2)


if __name__ == '__main__':
    main()
