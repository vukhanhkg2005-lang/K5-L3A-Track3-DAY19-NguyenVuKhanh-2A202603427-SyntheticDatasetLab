"""Generate 12 verified solvable tasks (4 easy, 4 medium, 4 hard) and log rejected candidates."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.env import ClassroomSchedulingEnv
from src.solver import solve_task


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate solvable classroom scheduling tasks.")
    parser.add_argument("--version", choices=["v1", "v2"], default="v2", help="Generator version (default: v2)")
    parser.add_argument("--per-difficulty", type=int, default=4, help="Tasks per difficulty (default: 4)")
    parser.add_argument("--tasks-out", type=Path, default=None)
    parser.add_argument("--prompts-out", type=Path, default=None)
    parser.add_argument("--report-out", type=Path, default=None)
    args = parser.parse_args()

    out_dir = ROOT / "data" / args.version
    tasks_out = args.tasks_out or (out_dir / "tasks.jsonl")
    prompts_out = args.prompts_out or (out_dir / "prompts.jsonl")
    report_out = args.report_out or (ROOT / "reports" / f"task_generation_{args.version}.md")

    env = ClassroomSchedulingEnv(version=args.version)
    base_seeds = {"easy": 1000, "medium": 2000, "hard": 3000}

    accepted_tasks = []
    prompt_records = []
    rejected_candidates = []

    for difficulty in ("easy", "medium", "hard"):
        found = 0
        seed = base_seeds[difficulty]
        while found < args.per_difficulty:
            candidate_id = f"{difficulty}_{found + 1:02d}"
            task = env.reset(seed=seed, difficulty=difficulty, task_id=candidate_id, version=args.version)
            sol, reason = solve_task(task)
            if sol is not None:
                accepted_tasks.append((task, len(sol)))
                prompt_records.append(
                    {
                        "task_id": task.task_id,
                        "seed": task.seed,
                        "difficulty": task.difficulty,
                        "generator_version": args.version,
                        "prompt": env.format_prompt(task),
                    }
                )
                found += 1
            else:
                rejected_candidates.append(
                    {
                        "difficulty": difficulty,
                        "seed": seed,
                        "reason": reason,
                    }
                )
            seed += 1

    tasks_out.parent.mkdir(parents=True, exist_ok=True)
    with tasks_out.open("w", encoding="utf-8") as f:
        for task, _ in accepted_tasks:
            f.write(json.dumps(task.to_dict(), ensure_ascii=False) + "\n")

    prompts_out.parent.mkdir(parents=True, exist_ok=True)
    with prompts_out.open("w", encoding="utf-8") as f:
        for p in prompt_records:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")

    report_lines = [
        f"# Báo cáo Sinh bộ đề & Lọc đề vô nghiệm (Generator `{args.version}`)",
        "",
        f"- **Phiên bản bộ sinh đề:** `{args.version}`",
        "- **Kiểm chứng nghiệm:** Quay lui độc lập `solve_task()` (nghiệm tham chiếu KHÔNG đưa vào `tasks.jsonl` hay `prompts.jsonl`).",
        "",
        "## 1. Bộ đề được giữ lại",
        "",
        "| `task_id` | Độ khó | `seed` | Số buổi | Số phòng | Số ca | Trạng thái solver |",
        "|---|---|---:|---:|---:|---:|---|",
    ]
    for task, _ in accepted_tasks:
        report_lines.append(
            f"| `{task.task_id}` | {task.difficulty} | {task.seed} | "
            f"{len(task.sessions)} | {len(task.rooms)} | {len(task.slots)} | `SOLVED` |"
        )

    report_lines.extend(
        [
            "",
            f"**Tổng đề giữ lại:** {len(accepted_tasks)} đề ({args.per_difficulty} đề mỗi mức).",
            "",
            "## 2. Đề ứng viên bị loại và lý do",
            "",
        ]
    )
    if rejected_candidates:
        report_lines.extend(
            [
                "| Độ khó | `seed` | Lý do loại |",
                "|---|---:|---|",
            ]
        )
        for rc in rejected_candidates:
            report_lines.append(f"| {rc['difficulty']} | {rc['seed']} | `{rc['reason']}` |")
    else:
        report_lines.append("Không có đề ứng viên nào bị loại trong đợt sinh này.")

    report_out.parent.mkdir(parents=True, exist_ok=True)
    report_out.write_text("\n".join(report_lines) + "\n", encoding="utf-8")
    print(
        f"[{args.version}] Generated {len(accepted_tasks)} tasks -> {tasks_out}; "
        f"rejected {len(rejected_candidates)} unsolvable candidates."
    )


if __name__ == "__main__":
    main()
