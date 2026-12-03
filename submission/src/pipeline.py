"""Offline log re-scoring, dataset filtering, and statistics pipeline."""

from __future__ import annotations

import json
import os
import tempfile
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from .models import Task
from .runner import load_tasks_jsonl
from .verifier import verify_schedule


def canonical_key(canonical_schedule: tuple[dict[str, str], ...]) -> str:
    """Serialize canonical schedule (already sorted by session_id) for intra-task dedup."""
    return json.dumps(list(canonical_schedule), sort_keys=True, ensure_ascii=False)


def validate_distinct_paths(paths: list[Path]) -> None:
    """Ensure all provided paths resolve to distinct filesystem locations."""
    resolved = [p.resolve() for p in paths]
    if len(set(resolved)) != len(resolved):
        raise ValueError(f"Input and output paths must all be distinct: {[str(p) for p in paths]}")


def atomic_write_text(target: Path, content: str) -> None:
    """Atomically write UTF-8 text to `target` using a temp file and os.replace."""
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=str(target.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(content)
        os.replace(tmp_path, target)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise


def _atomic_write_jsonl(target: Path, rows: list[dict[str, Any]]) -> None:
    content = "".join(json.dumps(item, ensure_ascii=False) + "\n" for item in rows)
    atomic_write_text(target, content)


def process_logs(
    tasks_path: Path,
    raw_path: Path,
    accepted_out: Path,
    rejected_out: Path,
    expected_trials: int = 3,
    run_id: str | None = None,
) -> dict[str, Any]:
    """Re-verify raw.jsonl offline, write accepted/rejected JSONL atomically, and return verified stats."""
    if not tasks_path.exists():
        raise FileNotFoundError(f"Tasks file not found: {tasks_path}")
    if not raw_path.exists():
        raise FileNotFoundError(f"Raw log file not found: {raw_path}")
    validate_distinct_paths([tasks_path, raw_path, accepted_out, rejected_out])

    tasks = load_tasks_jsonl(tasks_path)
    tasks_by_id: dict[str, Task] = {}
    for t in tasks:
        if t.task_id in tasks_by_id:
            raise ValueError(f"Duplicate task_id {t.task_id!r} in {tasks_path}")
        tasks_by_id[t.task_id] = t

    raw_records: list[dict[str, Any]] = []
    with raw_path.open("r", encoding="utf-8") as f:
        for line_no, line in enumerate(f, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Malformed JSON in {raw_path} at line {line_no}: {exc}") from exc
            if not isinstance(rec, dict):
                raise ValueError(f"Line {line_no} in {raw_path} must be a JSON object.")
            raw_records.append(rec)

    if run_id is not None:
        raw_records = [r for r in raw_records if r.get("run_id") == run_id]
        if not raw_records:
            raise ValueError(f"No records found for run_id={run_id!r} in {raw_path}")

    accepted_records: list[dict[str, Any]] = []
    rejected_records: list[dict[str, Any]] = []

    seen_pass_by_task: dict[str, set[str]] = defaultdict(set)
    task_outcomes: dict[str, list[str]] = defaultdict(list)
    seen_trials_by_task_run: dict[tuple[str, str], Counter[int]] = defaultdict(Counter)
    error_counts: Counter[str] = Counter()

    diff_stats: dict[str, dict[str, int]] = {
        d: {"calls": 0, "api_errors": 0, "pass": 0, "fail": 0, "duplicate_pass": 0, "accepted": 0}
        for d in ("easy", "medium", "hard")
    }

    total_calls = 0
    api_errors = 0
    pass_count = 0
    fail_count = 0
    duplicate_pass_count = 0
    accepted_count = 0
    raw_ids_seen: set[str] = set()

    for idx, rec in enumerate(raw_records, start=1):
        for req_field in ("id", "task_id", "trial"):
            if req_field not in rec:
                raise ValueError(f"Record #{idx} in {raw_path} is missing required field {req_field!r}.")
        if rec.get("raw_response") is None and not rec.get("api_error"):
            raise ValueError(f"Record {rec['id']!r} must have either 'raw_response' or 'api_error'.")

        raw_id = str(rec["id"])
        if raw_id in raw_ids_seen:
            raise ValueError(f"Duplicate raw record id {raw_id!r} in {raw_path}.")
        raw_ids_seen.add(raw_id)

        task_id = str(rec["task_id"])
        if task_id not in tasks_by_id:
            raise ValueError(f"Record {raw_id!r} references unknown task_id {task_id!r}.")
        task = tasks_by_id[task_id]

        if "seed" in rec and int(rec["seed"]) != task.seed:
            raise ValueError(f"Record {raw_id!r} seed={rec['seed']} mismatches task seed={task.seed}.")
        if "difficulty" in rec and str(rec["difficulty"]) != task.difficulty:
            raise ValueError(
                f"Record {raw_id!r} difficulty={rec['difficulty']!r} mismatches task difficulty={task.difficulty!r}."
            )

        trial_num = int(rec["trial"])
        rec_run = str(rec.get("run_id") or "default")
        seen_trials_by_task_run[(rec_run, task_id)][trial_num] += 1

        total_calls += 1
        diff = task.difficulty
        if diff not in diff_stats:
            diff_stats[diff] = {"calls": 0, "api_errors": 0, "pass": 0, "fail": 0, "duplicate_pass": 0, "accepted": 0}
        diff_stats[diff]["calls"] += 1

        api_err = rec.get("api_error")
        if api_err:
            api_errors += 1
            diff_stats[diff]["api_errors"] += 1
            task_outcomes[task_id].append("API_ERROR")
            rejected_records.append(
                {
                    "raw_id": raw_id,
                    "task_id": task_id,
                    "seed": task.seed,
                    "difficulty": diff,
                    "trial": trial_num,
                    "model": rec.get("model"),
                    "status": "API_ERROR",
                    "reject_reason": "API_ERROR",
                    "details": str(api_err),
                }
            )
            continue

        raw_resp = rec.get("raw_response")
        verdict = verify_schedule(task, raw_resp if raw_resp is not None else "")
        if verdict.passed:
            pass_count += 1
            diff_stats[diff]["pass"] += 1
            task_outcomes[task_id].append("PASS")
            ckey = canonical_key(verdict.canonical_schedule)
            if ckey in seen_pass_by_task[task_id]:
                duplicate_pass_count += 1
                diff_stats[diff]["duplicate_pass"] += 1
                rejected_records.append(
                    {
                        "raw_id": raw_id,
                        "task_id": task_id,
                        "seed": task.seed,
                        "difficulty": diff,
                        "trial": trial_num,
                        "model": rec.get("model"),
                        "status": "PASS",
                        "reject_reason": "DUPLICATE_PASS",
                        "details": "Identical canonical schedule already accepted for this task_id.",
                    }
                )
            else:
                seen_pass_by_task[task_id].add(ckey)
                accepted_count += 1
                diff_stats[diff]["accepted"] += 1
                accepted_records.append(
                    {
                        "raw_id": raw_id,
                        "task_id": task_id,
                        "seed": task.seed,
                        "difficulty": diff,
                        "trial": trial_num,
                        "model": rec.get("model"),
                        "schedule": list(verdict.canonical_schedule),
                        "raw_response": raw_resp,
                    }
                )
        else:
            fail_count += 1
            diff_stats[diff]["fail"] += 1
            error_counts[verdict.error_code] += 1
            task_outcomes[task_id].append("FAIL")
            rejected_records.append(
                {
                    "raw_id": raw_id,
                    "task_id": task_id,
                    "seed": task.seed,
                    "difficulty": diff,
                    "trial": trial_num,
                    "model": rec.get("model"),
                    "status": "FAIL",
                    "reject_reason": f"VERIFIER_FAIL:{verdict.error_code}",
                    "details": verdict.details,
                }
            )

    # Explicit consistency checks (never use `assert` so `python -O` still enforces them!)
    if total_calls != api_errors + pass_count + fail_count:
        raise RuntimeError("Call count conservation violated.")
    if pass_count != accepted_count + duplicate_pass_count:
        raise RuntimeError("PASS conservation violated.")
    for item in accepted_records:
        if item["raw_id"] not in raw_ids_seen:
            raise RuntimeError(f"Accepted raw_id {item['raw_id']} not in raw.jsonl.")
        recheck = verify_schedule(tasks_by_id[item["task_id"]], {"schedule": item["schedule"]})
        if not recheck.passed:
            raise RuntimeError(f"Accepted item {item['raw_id']} failed re-verification: {recheck.details}")
    for item in rejected_records:
        if item["raw_id"] not in raw_ids_seen:
            raise RuntimeError(f"Rejected raw_id {item['raw_id']} not in raw.jsonl.")

    # Write atomically ONLY after all validations & consistency checks pass
    _atomic_write_jsonl(accepted_out, accepted_records)
    _atomic_write_jsonl(rejected_out, rejected_records)

    duplicate_trial_entries = 0
    extra_trial_tasks = 0
    distinct_trials_by_task: dict[str, int] = defaultdict(int)
    for (_r_id, t_id), cnts in seen_trials_by_task_run.items():
        distinct_trials_by_task[t_id] += len(cnts)
        for _tr, c in cnts.items():
            if c > 1:
                duplicate_trial_entries += c - 1

    tasks_missing_trials = 0
    for t in tasks:
        dt = distinct_trials_by_task[t.task_id]
        if dt < expected_trials:
            tasks_missing_trials += 1
        elif dt > expected_trials:
            extra_trial_tasks += 1

    denom = pass_count + fail_count
    pass_rate_per_trial: float | None = (pass_count / denom) if denom > 0 else None
    tasks_with_calls = sum(1 for t in tasks if len(task_outcomes[t.task_id]) > 0)

    tasks_both_pass_fail = 0
    tasks_with_any_pass = 0
    tasks_all_pass = 0
    tasks_all_fail = 0
    tasks_with_valid_eval = 0

    for t in tasks:
        outcomes = [o for o in task_outcomes[t.task_id] if o in ("PASS", "FAIL")]
        if not outcomes:
            continue
        tasks_with_valid_eval += 1
        has_p = "PASS" in outcomes
        has_f = "FAIL" in outcomes
        if has_p and has_f:
            tasks_both_pass_fail += 1
        if has_p:
            tasks_with_any_pass += 1
        if has_p and not has_f:
            tasks_all_pass += 1
        if has_f and not has_p:
            tasks_all_fail += 1

    task_pass_rate: float | None = (
        (tasks_with_any_pass / tasks_with_valid_eval) if tasks_with_valid_eval > 0 else None
    )

    return {
        "total_tasks": len(tasks),
        "expected_trials_per_task": expected_trials,
        "total_calls": total_calls,
        "evaluable_responses": pass_count + fail_count,
        "api_errors": api_errors,
        "pass_count": pass_count,
        "fail_count": fail_count,
        "duplicate_pass_count": duplicate_pass_count,
        "accepted_count": accepted_count,
        "rejected_count": len(rejected_records),
        "duplicate_trial_entries": duplicate_trial_entries,
        "extra_trial_tasks": extra_trial_tasks,
        "pass_rate_per_trial": pass_rate_per_trial,
        "tasks_with_calls": tasks_with_calls,
        "tasks_with_valid_eval": tasks_with_valid_eval,
        "tasks_missing_trials": tasks_missing_trials,
        "tasks_both_pass_fail": tasks_both_pass_fail,
        "tasks_with_any_pass": tasks_with_any_pass,
        "tasks_all_pass": tasks_all_pass,
        "tasks_all_fail": tasks_all_fail,
        "task_pass_rate": task_pass_rate,
        "error_code_counts": dict(error_counts.most_common()),
        "by_difficulty": diff_stats,
        "consistency_checks_passed": True,
    }


def render_stats_markdown(stats: dict[str, Any]) -> str:
    """Format verified pipeline statistics as a Markdown report."""
    pr_trial = (
        f"{stats['pass_rate_per_trial']:.1%} ({stats['pass_count']}/{stats['pass_count'] + stats['fail_count']})"
        if stats["pass_rate_per_trial"] is not None
        else "chưa có dữ liệu"
    )
    pr_task = (
        f"{stats['task_pass_rate']:.1%} ({stats['tasks_with_any_pass']}/{stats['tasks_with_valid_eval']})"
        if stats["task_pass_rate"] is not None
        else "chưa có dữ liệu"
    )

    lines = [
        "# Thống kê Dataset & Tái chấm Offline",
        "",
        "Báo cáo này được sinh tự động từ `data/raw.jsonl` và `data/tasks.jsonl` bằng `scripts/process_logs.py`.",
        "",
        "## 1. Tổng quan theo lượt gọi (Trial-level)",
        "",
        "| Chỉ số | Giá trị |",
        "|---|---|",
        f"| Số đề trong bộ đề (`tasks.jsonl`) | {stats['total_tasks']} |",
        f"| Tổng lượt gọi (`total_calls`) | {stats['total_calls']} |",
        f"| Lỗi gọi model (`api_errors`) | {stats['api_errors']} |",
        f"| Phản hồi chấm được (`PASS + FAIL`) | {stats['evaluable_responses']} |",
        f"| Hợp lệ (`PASS`) | {stats['pass_count']} |",
        f"| Sai ràng buộc / định dạng (`FAIL`) | {stats['fail_count']} |",
        f"| `PASS` trùng trong cùng đề (`DUPLICATE_PASS`) | {stats['duplicate_pass_count']} |",
        f"| Mẫu giữ lại cuối cùng (`accepted.jsonl`) | {stats['accepted_count']} |",
        f"| Mẫu bị loại (`rejected.jsonl`) | {stats['rejected_count']} |",
        f"| Lượt trùng `(task_id, trial)` | {stats['duplicate_trial_entries']} |",
        f"| Đề thừa lượt (`> {stats['expected_trials_per_task']}`) | {stats['extra_trial_tasks']} |",
        f"| Pass rate theo lượt (`PASS / (PASS + FAIL)`) | {pr_trial} |",
        "",
        "## 2. Phân biệt tỷ lệ theo đề (Task-level)",
        "",
        "| Chỉ số | Giá trị |",
        "|---|---|",
        f"| Số đề có ít nhất 1 lượt gọi | {stats['tasks_with_calls']} / {stats['total_tasks']} |",
        f"| Số đề có ít nhất 1 lượt chấm được (`PASS` hoặc `FAIL`) | {stats['tasks_with_valid_eval']} / {stats['total_tasks']} |",
        f"| Số đề thiếu lượt (ít hơn {stats['expected_trials_per_task']} lượt phân biệt/đề) | {stats['tasks_missing_trials']} / {stats['total_tasks']} |",
        f"| Số đề có cả `PASS` lẫn `FAIL` | {stats['tasks_both_pass_fail']} / {stats['tasks_with_valid_eval']} |",
        f"| Số đề `PASS` toàn bộ | {stats['tasks_all_pass']} / {stats['tasks_with_valid_eval']} |",
        f"| Số đề `FAIL` toàn bộ | {stats['tasks_all_fail']} / {stats['tasks_with_valid_eval']} |",
        f"| Tỷ lệ đề có ít nhất 1 `PASS` | {pr_task} |",
        "",
        "## 3. Kết quả theo độ khó",
        "",
        "| Độ khó | Lượt gọi | Lỗi gọi | PASS | FAIL | PASS trùng | Giữ lại | Pass rate |",
        "|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for diff in ("easy", "medium", "hard"):
        d = stats["by_difficulty"].get(diff, {})
        p = d.get("pass", 0)
        f_cnt = d.get("fail", 0)
        d_pr = f"{p / (p + f_cnt):.1%}" if (p + f_cnt) > 0 else "chưa có dữ liệu"
        lines.append(
            f"| {diff} | {d.get('calls', 0)} | {d.get('api_errors', 0)} | {p} | {f_cnt} | "
            f"{d.get('duplicate_pass', 0)} | {d.get('accepted', 0)} | {d_pr} |"
        )

    lines.extend(["", "## 4. Mã lỗi phổ biến (đếm lỗi đầu tiên theo thứ tự duyệt)", ""])
    if stats["error_code_counts"]:
        lines.append("*(Ghi chú: bảng này đếm mã lỗi đầu tiên mà `verify_schedule()` gặp phải; xem phân tích đa lỗi đầy đủ trong `reports/error_analysis.md`.)*")
        lines.append("")
        lines.append("| Mã lỗi | Số lần |")
        lines.append("|---|---:|")
        for code, cnt in stats["error_code_counts"].items():
            lines.append(f"| `{code}` | {cnt} |")
    else:
        lines.append("Chưa có lượt `FAIL` nào trong `data/raw.jsonl`.")

    lines.extend(
        [
            "",
            "## 5. Kiểm tra tính nhất quán (Self-consistency)",
            "",
            f"- `total_calls == api_errors + pass_count + fail_count`: "
            f"`{stats['total_calls']} == {stats['api_errors']} + {stats['pass_count']} + {stats['fail_count']}` (Đạt)",
            f"- `pass_count == accepted_count + duplicate_pass_count`: "
            f"`{stats['pass_count']} == {stats['accepted_count']} + {stats['duplicate_pass_count']}` (Đạt)",
            "- Mọi mẫu trong `data/accepted.jsonl` đều vượt qua `verify_schedule()` và truy ngược được về `raw_id` trong `data/raw.jsonl`.",
            "- Các kiểm tra bảo toàn dùng `if ... raise` (không phụ thuộc `assert`, an toàn cả khi chạy `python -O`).",
            "- Lưu ý: Tái chấm offline đảm bảo chấm lại **chính xác 100%** trên log đã lưu; nó không tái sinh cùng câu trả lời từ model (vốn phụ thuộc sampling/nhiệt độ/endpoint).",
            "",
        ]
    )
    return "\n".join(lines)
