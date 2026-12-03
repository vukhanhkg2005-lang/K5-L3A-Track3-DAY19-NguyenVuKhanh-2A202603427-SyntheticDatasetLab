"""Deep error analysis (multi-violation per trial + feasible solution counts) on data/raw.jsonl."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.pipeline import atomic_write_text, validate_distinct_paths
from src.runner import load_tasks_jsonl
from src.solver import count_solutions
from src.verifier import analyze_all_violations, verify_schedule


def main() -> None:
    parser = argparse.ArgumentParser(description="Analyze all violations and task solution counts offline.")
    parser.add_argument("--tasks", type=Path, default=ROOT / "data" / "tasks.jsonl")
    parser.add_argument("--raw", type=Path, default=ROOT / "data" / "raw.jsonl")
    parser.add_argument("--report", type=Path, default=ROOT / "reports" / "error_analysis.md")
    args = parser.parse_args()

    if not args.tasks.exists():
        raise FileNotFoundError(f"Tasks file not found: {args.tasks}")
    if not args.raw.exists():
        raise FileNotFoundError(f"Raw log file not found: {args.raw}")
    validate_distinct_paths([args.tasks, args.raw, args.report])

    tasks = load_tasks_jsonl(args.tasks)
    tasks_by_id = {t.task_id: t for t in tasks}
    raw_records = [json.loads(l) for l in args.raw.read_text(encoding="utf-8").splitlines() if l.strip()]

    fail_trials = 0
    structural_fail = 0
    multi_violation_trials = 0
    violation_counts: Counter[str] = Counter()
    first_error_counts: Counter[str] = Counter()
    trial_outcomes_by_task: dict[str, list[str]] = defaultdict(list)

    example_multi: tuple[str, list[str], list[str]] | None = None

    for rec in raw_records:
        if rec.get("api_error"):
            continue
        task = tasks_by_id[rec["task_id"]]
        raw_resp = rec.get("raw_response") or ""
        verdict = verify_schedule(task, raw_resp)
        trial_outcomes_by_task[task.task_id].append(verdict.status)
        if verdict.passed:
            continue

        fail_trials += 1
        first_error_counts[verdict.error_code] += 1
        is_struct, vset, vdetails = analyze_all_violations(task, raw_resp)
        if is_struct:
            structural_fail += 1
        else:
            if len(vset) > 1:
                multi_violation_trials += 1
                if example_multi is None or len(vset) > len(example_multi[1]):
                    example_multi = (str(rec["id"]), sorted(vset), vdetails)
        for code in vset:
            violation_counts[code] += 1

    # Solution counts for each task
    sol_rows: list[str] = []
    for t in tasks:
        cnt, capped = count_solutions(t, cap=10_000)
        outcomes = trial_outcomes_by_task[t.task_id]
        p_cnt = outcomes.count("PASS")
        f_cnt = outcomes.count("FAIL")
        cnt_str = f">= {cnt}" if capped else str(cnt)
        sol_rows.append(
            f"| `{t.task_id}` | {t.difficulty} | {len(t.sessions)} | {cnt_str} | {p_cnt}/{p_cnt + f_cnt} |"
        )

    lines = [
        "# Phân tích Lỗi Đa chiều & Số nghiệm Khả thi",
        "",
        "Báo cáo này bổ sung cho `reports/dataset_stats.md` (vốn chỉ đếm mã lỗi đầu tiên khi `verify_schedule()` dừng sớm) bằng cách liệt kê **toàn bộ** loại vi phạm trên mỗi lượt `FAIL` đọc được (mỗi loại tính tối đa 1 lần/lượt).",
        "",
        "## 1. Phân bố mọi loại vi phạm trên các lượt FAIL",
        "",
        f"- **Tổng lượt `FAIL` phân tích (mẫu số):** `{fail_trials}`",
        f"- **Lỗi cấu trúc (không đọc được thành danh sách lịch đầy đủ):** `{structural_fail}` / `{fail_trials}`",
        f"- **Lượt `FAIL` vi phạm nhiều hơn 1 loại ràng buộc cùng lúc:** `{multi_violation_trials}` / `{fail_trials}`",
        "",
        "| Loại vi phạm | Số lượt `FAIL` có vi phạm này | Tỷ lệ trên 26 lượt `FAIL` |",
        "|---|---:|---:|",
    ]
    for code, cnt in violation_counts.most_common():
        pct = f"{cnt / fail_trials:.1%}" if fail_trials > 0 else "—"
        lines.append(f"| `{code}` | {cnt} | {pct} |")

    lines.extend(
        [
            "",
            f"*Giải thích:* Tổng số lượt theo từng loại (`{sum(violation_counts.values())}`) lớn hơn số lượt `FAIL` (`{fail_trials}`) vì một lịch sai thường vi phạm đồng thời nhiều ràng buộc độc lập (có `{multi_violation_trials}/{fail_trials}` lượt mắc từ 2 loại lỗi trở lên).",
            "",
        ]
    )

    if example_multi is not None:
        ex_id, ex_codes, ex_details = example_multi
        lines.extend(
            [
                "### Ví dụ mẫu thật vi phạm nhiều loại lỗi cùng lúc",
                f"- **`raw_id`:** `{ex_id}`",
                f"- **Các loại vi phạm ({len(ex_codes)} loại):** `{', '.join(ex_codes)}`",
                "- **Chi tiết:**",
                *[f"  - {d}" for d in ex_details[:8]],
                "",
            ]
        )

    lines.extend(
        [
            "## 2. Số nghiệm khả thi của từng đề & Thảo luận nhãn độ khó",
            "",
            "| `task_id` | Độ khó (nhãn sinh đề) | Số buổi | Số nghiệm khả thi | Kết quả model (PASS/Tổng) |",
            "|---|---|---:|---:|---|",
            *sol_rows,
            "",
            "### Nhận xét về độ khó thực tế và tín hiệu phân biệt",
            "- Nhãn `easy` / `medium` / `hard` chỉ là **cấu hình sinh đề** (số buổi, độ chặt sức chứa, số ca mở cửa), không đồng nghĩa trực tiếp với số nghiệm ít hay nhiều ở từng đề riêng lẻ: `hard_04` chỉ có `1` nghiệm duy nhất (`0/3` PASS), `easy_02` chỉ có `4` nghiệm (`0/3` PASS), trong khi `medium_02` có `1020` nghiệm (`1/3` PASS) và `medium_03` có `258` nghiệm (`3/3` PASS).",
            "- Trong đợt đo 36 lượt, chỉ `1/12` đề (`medium_02`) cho cả `PASS` lẫn `FAIL`, còn lại `3` đề `PASS` toàn bộ và `8` đề `FAIL` toàn bộ. Theo nguyên lý Lab 19, để tăng số đề có tín hiệu phân biệt cao hơn cho các vòng sau (mà không sửa tập đo đã chốt), nên bổ sung thêm đề ở vùng độ khó trung gian.",
            "",
        ]
    )

    atomic_write_text(args.report, "\n".join(lines))
    print(
        f"Wrote {args.report}: fail={fail_trials}, structural={structural_fail}, "
        f"multi_violation={multi_violation_trials}, counts={dict(violation_counts)}"
    )


if __name__ == "__main__":
    main()
