"""Offline re-scoring and dataset filtering CLI."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.pipeline import atomic_write_text, process_logs, render_stats_markdown, validate_distinct_paths


def main() -> None:
    parser = argparse.ArgumentParser(description="Re-verify raw.jsonl offline and rebuild dataset/stats.")
    parser.add_argument("--tasks", type=Path, default=ROOT / "data" / "tasks.jsonl")
    parser.add_argument("--raw", type=Path, default=ROOT / "data" / "raw.jsonl")
    parser.add_argument("--accepted", type=Path, default=ROOT / "data" / "accepted.jsonl")
    parser.add_argument("--rejected", type=Path, default=ROOT / "data" / "rejected.jsonl")
    parser.add_argument("--report", type=Path, default=ROOT / "reports" / "dataset_stats.md")
    parser.add_argument("--expected-trials", type=int, default=3)
    parser.add_argument("--run-id", default=None, help="Optional run_id filter")
    args = parser.parse_args()

    validate_distinct_paths([args.tasks, args.raw, args.accepted, args.rejected, args.report])

    stats = process_logs(
        tasks_path=args.tasks,
        raw_path=args.raw,
        accepted_out=args.accepted,
        rejected_out=args.rejected,
        expected_trials=args.expected_trials,
        run_id=args.run_id,
    )
    md = render_stats_markdown(stats)
    atomic_write_text(args.report, md)

    print(json.dumps(stats, indent=2, ensure_ascii=False))
    print(f"\nWrote {args.accepted}, {args.rejected}, and {args.report}")


if __name__ == "__main__":
    main()
