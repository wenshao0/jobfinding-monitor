from __future__ import annotations

import argparse
import json
from pathlib import Path

from jobfinding.pipeline import run_pipeline, write_results
from jobfinding.storage import save_ranked_results


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Rank jobs and fellowships against a profile.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser("run", help="Run the local ranking pipeline.")
    run_parser.add_argument("--profile", required=True, help="Path to candidate profile JSON.")
    run_parser.add_argument(
        "--sources",
        required=True,
        nargs="+",
        help="One or more local opportunity JSON files.",
    )
    run_parser.add_argument("--output", help="Optional JSON output path.")
    run_parser.add_argument("--database", help="Optional SQLite output path.")
    run_parser.add_argument("--top", type=int, default=10, help="How many rows to print.")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    if args.command != "run":
        raise ValueError(f"Unsupported command: {args.command}")

    ranked = run_pipeline(args.profile, args.sources)
    if args.output:
        write_results(args.output, ranked)
    if args.database:
        save_ranked_results(args.database, ranked)

    preview = [item.to_dict() for item in ranked[: args.top]]
    print(json.dumps(preview, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

