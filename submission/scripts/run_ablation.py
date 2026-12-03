"""Offline re-scoring & reporting for ablation_raw.jsonl, with optional separate `collect` subcommand."""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.env import ClassroomSchedulingEnv
from src.pipeline import atomic_write_text, validate_distinct_paths
from src.runner import call_openai_compatible, load_dotenv, load_tasks_jsonl
from src.verifier import verify_schedule


def _reverify_records(rows: list[dict[str, Any]], tasks_by_id: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Re-verify raw_response from log and count labeled/unlabeled rows and disagreements."""
    disagreements = 0
    labeled = 0
    unlabeled = 0
    seen_ids: set[str] = set()
    verified_rows: list[dict[str, Any]] = []
    for r in rows:
        rid = str(r["id"])
        if rid in seen_ids:
            raise ValueError(f"Duplicate id {rid!r} in log.")
        seen_ids.add(rid)
        tid = str(r["task_id"])
        if tid not in tasks_by_id:
            raise ValueError(f"Unknown task_id {tid!r} in log record {rid!r}.")

        if r.get("api_error"):
            st, code = "API_ERROR", "API_ERROR"
        else:
            v = verify_schedule(tasks_by_id[tid], r.get("raw_response") or "")
            st, code = v.status, v.error_code

        saved_st = r.get("verified_status")
        saved_code = r.get("verified_error_code")
        if saved_st is None:
            unlabeled += 1
        else:
            labeled += 1
            if saved_st != st:
                disagreements += 1
            elif saved_st == "FAIL" and saved_code is not None and saved_code != code:
                disagreements += 1

        verified_rows.append({**r, "reverified_status": st, "reverified_error_code": code})
    return verified_rows, {
        "total": len(verified_rows),
        "labeled": labeled,
        "unlabeled": unlabeled,
        "disagreements": disagreements,
    }


def build_ablation_report(
    tasks_path: Path,
    baseline_raw_path: Path,
    ablation_raw_path: Path,
    report_out_path: Path,
) -> dict[str, Any]:
    """Read existing logs offline, re-verify every response, and write comparison report."""
    if not tasks_path.exists():
        raise FileNotFoundError(f"Tasks file not found: {tasks_path}")
    if not baseline_raw_path.exists():
        raise FileNotFoundError(f"Baseline raw log not found: {baseline_raw_path}")
    if not ablation_raw_path.exists():
        raise FileNotFoundError(f"Ablation raw log not found: {ablation_raw_path}")
    validate_distinct_paths([tasks_path, baseline_raw_path, ablation_raw_path, report_out_path])

    tasks = load_tasks_jsonl(tasks_path)
    tasks_by_id = {t.task_id: t for t in tasks}

    base_raw = [json.loads(l) for l in baseline_raw_path.read_text(encoding="utf-8").splitlines() if l.strip()]
    abl_raw = [json.loads(l) for l in ablation_raw_path.read_text(encoding="utf-8").splitlines() if l.strip()]

    base_verified, base_check = _reverify_records(base_raw, tasks_by_id)
    abl_verified, abl_check = _reverify_records(abl_raw, tasks_by_id)

    arms_grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in abl_verified:
        arms_grouped[str(r["arm"])].append(r)

    def summarize(arm_label: str, rows: list[dict[str, Any]], expected_per_task: int) -> tuple[str, dict[str, Any]]:
        models = sorted({str(r.get("model", "unknown")) for r in rows})
        prompts = sorted({str(r.get("prompt_variant", "v1")) for r in rows})
        model_label = ", ".join(models)
        p_ver = ", ".join(prompts)
        calls = len(rows)
        errs = sum(1 for x in rows if x["reverified_status"] == "API_ERROR")
        p = sum(1 for x in rows if x["reverified_status"] == "PASS")
        f = sum(1 for x in rows if x["reverified_status"] == "FAIL")
        pr = f"{p / (p + f):.1%} ({p}/{p + f})" if (p + f) > 0 else "chưa đo được (toàn lỗi API)"
        task_counts = Counter(x["task_id"] for x in rows)
        covered = sum(1 for t in tasks if task_counts[t.task_id] >= expected_per_task)
        by_d = {}
        for d in ("easy", "medium", "hard"):
            dr = [x for x in rows if x["difficulty"] == d]
            dp = sum(1 for x in dr if x["reverified_status"] == "PASS")
            df = sum(1 for x in dr if x["reverified_status"] == "FAIL")
            de = sum(1 for x in dr if x["reverified_status"] == "API_ERROR")
            by_d[d] = f"{dp}/{dp + df}" if (dp + df) > 0 else f"0/0 (err={de})"
        top_err = Counter(x["reverified_error_code"] for x in rows if x["reverified_status"] == "FAIL").most_common(3)
        err_str = ", ".join(f"{k}:{v}" for k, v in top_err) if top_err else "—"
        line = (
            f"| `{arm_label}` | `{model_label}` | `{p_ver}` | {calls} ({covered}/{len(tasks)} đề) | "
            f"{errs} | {pr} | {by_d['easy']} | {by_d['medium']} | {by_d['hard']} | {err_str} |"
        )
        return line, {"calls": calls, "api_errors": errs, "pass": p, "fail": f, "covered_tasks": covered}

    base_status_line = (
        f"- **Baseline (`data/raw.jsonl`):** `{base_check['labeled']}/{base_check['total']}` dòng có nhãn lưu sẵn, "
        f"`{base_check['unlabeled']}` dòng thiếu nhãn -> chưa đối chiếu được với nhãn lưu sẵn "
        f"(vẫn tái chấm toàn bộ từ `raw_response` để tính số liệu)."
        if base_check["labeled"] == 0
        else f"- **Baseline (`data/raw.jsonl`):** `{base_check['labeled']}/{base_check['total']}` dòng có nhãn lưu sẵn, "
        f"`{base_check['unlabeled']}` dòng thiếu nhãn, bất đồng = `{base_check['disagreements']}/{base_check['labeled']}`."
    )
    abl_status_line = (
        f"- **Ablation (`data/ablation_raw.jsonl`):** `{abl_check['labeled']}/{abl_check['total']}` dòng có nhãn lưu sẵn, "
        f"`{abl_check['unlabeled']}` dòng thiếu nhãn, bất đồng trên các dòng đối chiếu được = "
        f"`{abl_check['disagreements']}/{abl_check['labeled']}`."
        if abl_check["labeled"] > 0
        else f"- **Ablation (`data/ablation_raw.jsonl`):** `0/{abl_check['total']}` dòng có nhãn lưu sẵn."
    )

    base_line, base_meta = summarize("lightning_v1_baseline", base_verified, expected_per_task=3)
    md_lines = [
        "# So sánh Biến thể Prompt & Chéo nhiều Model Miễn phí (Tái chấm Offline)",
        "",
        "Báo cáo được tái chấm offline hoàn toàn từ `data/raw.jsonl` và `data/ablation_raw.jsonl` (không gọi lại API).",
        base_status_line,
        abl_status_line,
        "",
        "| Nhánh | Model | Prompt | Lượt (Đủ đề) | Lỗi API | Pass rate | Easy | Medium | Hard | Lỗi chính |",
        "|---|---|---|---:|---:|---|---|---|---|---|",
        base_line,
    ]
    arm_summaries = {"lightning_v1_baseline": base_meta}
    for arm_name, rows in arms_grouped.items():
        line, meta = summarize(arm_name, rows, expected_per_task=1)
        md_lines.append(line)
        arm_summaries[arm_name] = meta

    md_lines.extend(
        [
            "",
            "## Ghi chú phương pháp & giới hạn",
            "",
            "- Lỗi API được tách riêng khỏi `FAIL` và không tính vào mẫu số `PASS + FAIL` (vì vậy nhánh Gemma với `12` lỗi API được ghi là chưa đo được tỷ lệ đúng).",
            "- Nhánh chính (`lightning_v1_baseline`) chạy 3 lượt/đề (36 lượt), trong khi mỗi nhánh bổ sung chạy 1 lượt/đề (12 lượt). Không kết luận model nào tốt hơn chỉ từ thí nghiệm nhỏ có số lượt khác nhau này.",
            "",
        ]
    )
    atomic_write_text(report_out_path, "\n".join(md_lines))
    return {
        "baseline_label_check": base_check,
        "ablation_label_check": abl_check,
        "arms": arm_summaries,
    }


def collect_ablation(tasks_path: Path, out_path: Path, overwrite: bool = False) -> int:
    """Optional collection command: writes to a new output path (never overwrites unless --overwrite)."""
    if out_path.exists() and not overwrite:
        raise FileExistsError(f"Refusing to overwrite existing {out_path}; pass a new --out path or --overwrite.")
    load_dotenv(ROOT / ".env")
    base_url = os.environ.get("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
    m_base = os.environ.get("OPENROUTER_MODEL", "nvidia/nemotron-3.5-lightning:free")
    m_cmp1 = os.environ.get("OPENROUTER_COMPARE_MODEL", "nvidia/nemotron-3.5-super-vl:free")
    m_cmp2 = os.environ.get("OPENROUTER_COMPARE_MODEL_2", "google/gemma-4-26b-a4b-it:free")

    tasks = load_tasks_jsonl(tasks_path)
    arms = [
        ("lightning_v2_checklist", m_base, "v2"),
        ("super_vl_v1_baseline", m_cmp1, "v1"),
        ("gemma4_26b_v1_baseline", m_cmp2, "v1"),
    ]
    run_ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with out_path.open("w", encoding="utf-8") as out_f:
        for arm_name, model_name, prompt_ver in arms:
            for task in tasks:
                prompt = (
                    ClassroomSchedulingEnv.format_prompt_v2(task)
                    if prompt_ver == "v2"
                    else ClassroomSchedulingEnv.format_prompt(task)
                )
                raw_resp, api_err = call_openai_compatible(
                    prompt=prompt,
                    model=model_name,
                    base_url=base_url,
                    api_key_env="OPENROUTER_API_KEY",
                    temperature=0.7,
                    max_tokens=1024,
                    disable_reasoning=True,
                )
                verdict = None if api_err else verify_schedule(task, raw_resp if raw_resp is not None else "")
                rec = {
                    "id": f"{arm_name}__{task.task_id}__t1__{run_ts}",
                    "arm": arm_name,
                    "prompt_variant": prompt_ver,
                    "task_id": task.task_id,
                    "seed": task.seed,
                    "difficulty": task.difficulty,
                    "trial": 1,
                    "model": model_name,
                    "config": {
                        "provider": "openrouter",
                        "endpoint": base_url,
                        "temperature": 0.7,
                        "max_tokens": 1024,
                        "reasoning_enabled": False,
                    },
                    "run_date": run_ts,
                    "prompt": prompt,
                    "raw_response": raw_resp,
                    "api_error": api_err,
                    "verified_status": "API_ERROR" if api_err else verdict.status,
                    "verified_error_code": None if api_err else verdict.error_code,
                }
                out_f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                count += 1
    return count


def main() -> None:
    parser = argparse.ArgumentParser(description="Offline ablation re-scorer (default) or collector.")
    sub = parser.add_subparsers(dest="cmd")

    p_rep = sub.add_parser("report", help="Re-verify existing logs offline and build report (default)")
    p_rep.add_argument("--tasks", type=Path, default=ROOT / "data" / "tasks.jsonl")
    p_rep.add_argument("--baseline-raw", type=Path, default=ROOT / "data" / "raw.jsonl")
    p_rep.add_argument("--ablation-raw", type=Path, default=ROOT / "data" / "ablation_raw.jsonl")
    p_rep.add_argument("--report", type=Path, default=ROOT / "reports" / "ablation_comparison.md")

    p_col = sub.add_parser("collect", help="Call API to collect a new ablation log (requires new --out)")
    p_col.add_argument("--tasks", type=Path, default=ROOT / "data" / "tasks.jsonl")
    p_col.add_argument("--out", type=Path, required=True)
    p_col.add_argument("--overwrite", action="store_true")

    args = parser.parse_args()
    if args.cmd == "collect":
        n = collect_ablation(args.tasks, args.out, overwrite=args.overwrite)
        print(f"Collected {n} ablation calls -> {args.out}")
    else:
        tasks_p = getattr(args, "tasks", ROOT / "data" / "tasks.jsonl")
        base_p = getattr(args, "baseline_raw", ROOT / "data" / "raw.jsonl")
        abl_p = getattr(args, "ablation_raw", ROOT / "data" / "ablation_raw.jsonl")
        rep_p = getattr(args, "report", ROOT / "reports" / "ablation_comparison.md")
        res = build_ablation_report(tasks_p, base_p, abl_p, rep_p)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        print(f"Wrote {rep_p}")


if __name__ == "__main__":
    main()
