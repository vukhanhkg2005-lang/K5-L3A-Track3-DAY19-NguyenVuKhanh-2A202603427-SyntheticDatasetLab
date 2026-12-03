"""Difficulty calibration experiment on v2 generator: v2_hard vs v2_hard_relaxed (+1 allowed_slots)."""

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
from src.models import Task
from src.pipeline import atomic_write_text, validate_distinct_paths
from src.runner import call_openai_compatible, load_dotenv, load_tasks_jsonl
from src.solver import _domain_for_session, solve_task
from src.verifier import verify_schedule

CAL_DIR = ROOT / "data" / "calibration"
DEFAULT_REPORT = ROOT / "reports" / "difficulty_calibration.md"


def _domain_stats(task: Task) -> dict[str, Any]:
    counts = [len(_domain_for_session(s, task.rooms)) for s in task.sessions]
    return {
        "per_session": {s.session_id: c for s, c in zip(task.sessions, counts)},
        "total": sum(counts),
        "mean": round(sum(counts) / len(counts), 2) if counts else 0.0,
        "min": min(counts) if counts else 0,
        "max": max(counts) if counts else 0,
    }


def prepare_calibration(
    pilot_seeds_count: int = 2,
    main_seeds_count: int = 6,
    extra_slots: int = 1,
    start_seed: int = 4000,
) -> dict[str, Any]:
    """Select solvable paired seeds for pilot and main calibration (strictly disjoint)."""
    env = ClassroomSchedulingEnv(version="v2")
    rejected: list[dict[str, Any]] = []
    pilot_tasks: list[tuple[str, Task]] = []
    main_tasks: list[tuple[str, Task]] = []
    pilot_seeds: list[int] = []
    main_seeds: list[int] = []
    domain_summary: dict[str, dict[str, Any]] = {}

    seed = start_seed
    total_needed = pilot_seeds_count + main_seeds_count
    accepted_seeds: list[tuple[int, Task, Task]] = []

    while len(accepted_seeds) < total_needed:
        ctrl = env.reset(
            seed=seed,
            difficulty="hard",
            task_id=f"cal_ctrl_{seed}",
            version="v2",
            extra_allowed_slots=0,
        )
        sol_c, reason_c = solve_task(ctrl)
        if sol_c is None:
            rejected.append({"seed": seed, "config": "v2_hard", "reason": reason_c})
            seed += 1
            continue

        rel = env.reset(
            seed=seed,
            difficulty="hard",
            task_id=f"cal_rel_{seed}",
            version="v2",
            extra_allowed_slots=extra_slots,
        )
        sol_r, reason_r = solve_task(rel)
        if sol_r is None:
            rejected.append({"seed": seed, "config": "v2_hard_relaxed", "reason": reason_r})
            seed += 1
            continue

        accepted_seeds.append((seed, ctrl, rel))
        seed += 1

    for idx, (sd, ctrl, rel) in enumerate(accepted_seeds):
        if idx < pilot_seeds_count:
            pilot_seeds.append(sd)
            c_task = env.reset(seed=sd, difficulty="hard", task_id=f"pilot_v2_hard_{sd}", version="v2", extra_allowed_slots=0)
            r_task = env.reset(seed=sd, difficulty="hard", task_id=f"pilot_v2_hard_relaxed_{sd}", version="v2", extra_allowed_slots=extra_slots)
            pilot_tasks.append(("v2_hard", c_task))
            pilot_tasks.append(("v2_hard_relaxed", r_task))
            domain_summary[c_task.task_id] = _domain_stats(c_task)
            domain_summary[r_task.task_id] = _domain_stats(r_task)
        else:
            main_seeds.append(sd)
            c_task = env.reset(seed=sd, difficulty="hard", task_id=f"main_v2_hard_{sd}", version="v2", extra_allowed_slots=0)
            r_task = env.reset(seed=sd, difficulty="hard", task_id=f"main_v2_hard_relaxed_{sd}", version="v2", extra_allowed_slots=extra_slots)
            main_tasks.append(("v2_hard", c_task))
            main_tasks.append(("v2_hard_relaxed", r_task))
            domain_summary[c_task.task_id] = _domain_stats(c_task)
            domain_summary[r_task.task_id] = _domain_stats(r_task)

    CAL_DIR.mkdir(parents=True, exist_ok=True)
    pilot_tasks_path = CAL_DIR / "pilot_tasks.jsonl"
    main_tasks_path = CAL_DIR / "tasks.jsonl"
    plan_path = CAL_DIR / "plan.json"

    atomic_write_text(
        pilot_tasks_path,
        "".join(json.dumps({**t.to_dict(), "cal_config": cfg}, ensure_ascii=False) + "\n" for cfg, t in pilot_tasks),
    )
    atomic_write_text(
        main_tasks_path,
        "".join(json.dumps({**t.to_dict(), "cal_config": cfg}, ensure_ascii=False) + "\n" for cfg, t in main_tasks),
    )

    load_dotenv(ROOT / ".env")
    model = os.environ.get("OPENROUTER_MODEL", "nvidia/nemotron-3.5-lightning:free")
    plan = {
        "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "generator_version": "v2",
        "control_config": "v2_hard (num_sessions=6, allowed_slots=2..3)",
        "treatment_config": f"v2_hard_relaxed (num_sessions=6, +{extra_slots} allowed_slot capped at 4)",
        "extra_allowed_slots": extra_slots,
        "model": model,
        "sampling_params": {
            "provider": "openrouter",
            "temperature": 0.7,
            "max_tokens": 1024,
            "reasoning_enabled": False,
        },
        "pilot_seeds": pilot_seeds,
        "pilot_trials_per_task": 2,
        "main_seeds": main_seeds,
        "main_trials_per_task": 3,
        "rejected_candidates": rejected,
        "domain_summary": domain_summary,
    }
    atomic_write_text(plan_path, json.dumps(plan, indent=2, ensure_ascii=False) + "\n")
    return plan


def _run_tasks_to_jsonl(tasks_path: Path, raw_out: Path, trials: int, overwrite: bool = False) -> int:
    if raw_out.exists() and not overwrite:
        raise FileExistsError(f"Refusing to overwrite {raw_out}; pass --overwrite to replace.")
    load_dotenv(ROOT / ".env")
    base_url = os.environ.get("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
    model = os.environ.get("OPENROUTER_MODEL", "nvidia/nemotron-3.5-lightning:free")

    raw_items = [json.loads(l) for l in tasks_path.read_text(encoding="utf-8").splitlines() if l.strip()]
    run_ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    raw_out.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with raw_out.open("w", encoding="utf-8") as f:
        for item in raw_items:
            task = Task.from_dict(item)
            cal_cfg = item.get("cal_config", "unknown")
            prompt = ClassroomSchedulingEnv.format_prompt(task)
            for trial in range(1, trials + 1):
                raw_resp, api_err = call_openai_compatible(
                    prompt=prompt,
                    model=model,
                    base_url=base_url,
                    api_key_env="OPENROUTER_API_KEY",
                    temperature=0.7,
                    max_tokens=1024,
                    disable_reasoning=True,
                )
                rec = {
                    "id": f"{task.task_id}__t{trial}__{run_ts}",
                    "cal_config": cal_cfg,
                    "task_id": task.task_id,
                    "seed": task.seed,
                    "difficulty": task.difficulty,
                    "trial": trial,
                    "model": model,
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
                }
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                f.flush()
                count += 1
    return count


def _analyze_calibration_log(
    tasks_path: Path, raw_path: Path, expected_trials: int
) -> tuple[dict[str, dict[str, Any]], dict[int, dict[str, list[str]]]]:
    task_items = [json.loads(l) for l in tasks_path.read_text(encoding="utf-8").splitlines() if l.strip()]
    tasks_by_id = {x["task_id"]: (x["cal_config"], Task.from_dict(x)) for x in task_items}
    raw_rows = (
        [json.loads(l) for l in raw_path.read_text(encoding="utf-8").splitlines() if l.strip()]
        if raw_path.exists()
        else []
    )

    by_cfg_outcomes: dict[str, dict[int, list[str]]] = defaultdict(lambda: defaultdict(list))
    by_cfg_errors: dict[str, Counter[str]] = defaultdict(Counter)
    by_cfg_calls: dict[str, int] = Counter()
    by_cfg_api_err: dict[str, int] = Counter()
    by_seed_cfg: dict[int, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))
    seen_ids: set[str] = set()
    seen_task_trials: set[tuple[str, int]] = set()

    for idx, r in enumerate(raw_rows, start=1):
        for req in ("id", "task_id", "trial"):
            if req not in r:
                raise ValueError(f"Record #{idx} in {raw_path} missing required field {req!r}.")
        rid = str(r["id"])
        if rid in seen_ids:
            raise ValueError(f"Duplicate log id {rid!r} in {raw_path}.")
        seen_ids.add(rid)

        tid = str(r["task_id"])
        if tid not in tasks_by_id:
            raise ValueError(f"Unknown task_id {tid!r} in {raw_path} (id={rid!r}).")
        trial_num = int(r["trial"])
        if (tid, trial_num) in seen_task_trials:
            raise ValueError(f"Duplicate (task_id, trial)={(tid, trial_num)!r} in {raw_path}.")
        seen_task_trials.add((tid, trial_num))

        cal_cfg, task = tasks_by_id[tid]
        by_cfg_calls[cal_cfg] += 1
        if r.get("api_error"):
            by_cfg_api_err[cal_cfg] += 1
            by_cfg_outcomes[cal_cfg][task.seed].append("API_ERROR")
            by_seed_cfg[task.seed][cal_cfg].append("API_ERROR")
        else:
            v = verify_schedule(task, r.get("raw_response") or "")
            by_cfg_outcomes[cal_cfg][task.seed].append(v.status)
            by_seed_cfg[task.seed][cal_cfg].append(v.status)
            if not v.passed:
                by_cfg_errors[cal_cfg][v.error_code] += 1

    summary: dict[str, dict[str, Any]] = {}
    for cfg_name in ("v2_hard", "v2_hard_relaxed"):
        cfg_seeds = [x["seed"] for x in task_items if x["cal_config"] == cfg_name]
        expected_calls = len(cfg_seeds) * expected_trials
        calls = by_cfg_calls[cfg_name]
        api_err = by_cfg_api_err[cfg_name]
        pass_cnt = sum(1 for s in cfg_seeds for o in by_cfg_outcomes[cfg_name][s] if o == "PASS")
        fail_cnt = sum(1 for s in cfg_seeds for o in by_cfg_outcomes[cfg_name][s] if o == "FAIL")
        denom = pass_cnt + fail_cnt
        pr = (pass_cnt / denom) if denom > 0 else None

        tasks_3_valid = 0
        tasks_both = 0
        tasks_all_pass = 0
        tasks_all_fail = 0
        tasks_missing = 0
        for s in cfg_seeds:
            valid = [o for o in by_cfg_outcomes[cfg_name][s] if o in ("PASS", "FAIL")]
            if len(valid) < expected_trials:
                tasks_missing += 1
            if len(valid) >= expected_trials:
                tasks_3_valid += 1
            if "PASS" in valid and "FAIL" in valid:
                tasks_both += 1
            elif valid and all(o == "PASS" for o in valid):
                tasks_all_pass += 1
            elif valid and all(o == "FAIL" for o in valid):
                tasks_all_fail += 1

        summary[cfg_name] = {
            "num_tasks": len(cfg_seeds),
            "expected_calls": expected_calls,
            "actual_calls": calls,
            "api_errors": api_err,
            "pass": pass_cnt,
            "fail": fail_cnt,
            "pass_rate": pr,
            "tasks_3_valid": tasks_3_valid,
            "tasks_both_pass_fail": tasks_both,
            "tasks_all_pass": tasks_all_pass,
            "tasks_all_fail": tasks_all_fail,
            "tasks_missing": tasks_missing,
            "error_counts": dict(by_cfg_errors[cfg_name].most_common()),
        }
    return summary, by_seed_cfg


def build_report(report_out: Path, cal_dir: Path = CAL_DIR) -> dict[str, Any]:
    plan_path = cal_dir / "plan.json"
    pilot_tasks_p = cal_dir / "pilot_tasks.jsonl"
    pilot_raw_p = cal_dir / "pilot_raw.jsonl"
    main_tasks_p = cal_dir / "tasks.jsonl"
    main_raw_p = cal_dir / "raw.jsonl"

    validate_distinct_paths([plan_path, pilot_tasks_p, pilot_raw_p, main_tasks_p, main_raw_p, report_out])
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    pilot_sum, _ = _analyze_calibration_log(pilot_tasks_p, pilot_raw_p, plan["pilot_trials_per_task"])
    main_sum, by_seed_cfg = _analyze_calibration_log(main_tasks_p, main_raw_p, plan["main_trials_per_task"])

    # Paired seeds with 3 valid responses in BOTH configs
    paired_3_seeds = []
    paired_ctrl_both = 0
    paired_rel_both = 0
    for s in plan["main_seeds"]:
        v_ctrl = [o for o in by_seed_cfg[s]["v2_hard"] if o in ("PASS", "FAIL")]
        v_rel = [o for o in by_seed_cfg[s]["v2_hard_relaxed"] if o in ("PASS", "FAIL")]
        if len(v_ctrl) >= 3 and len(v_rel) >= 3:
            paired_3_seeds.append(s)
            if "PASS" in v_ctrl and "FAIL" in v_ctrl:
                paired_ctrl_both += 1
            if "PASS" in v_rel and "FAIL" in v_rel:
                paired_rel_both += 1

    # Domain size stats
    dom = plan["domain_summary"]
    ctrl_means = [dom[f"main_v2_hard_{s}"]["mean"] for s in plan["main_seeds"]]
    rel_means = [dom[f"main_v2_hard_relaxed_{s}"]["mean"] for s in plan["main_seeds"]]

    def fmt_pr(val: float | None, p: int, f: int) -> str:
        return f"{val:.1%} ({p}/{p + f})" if val is not None else "chưa đo"

    lines = [
        "# Thí nghiệm Hiệu chỉnh Độ khó (`v2_hard` vs `v2_hard_relaxed`)",
        "",
        "Thí nghiệm kiểm tra xem việc nới 1 ràng buộc (`+1` ca được phép cho mỗi buổi, tối đa 4 ca, giữ nguyên 6 buổi) trên bộ sinh `v2` có làm tăng số đề mà cùng một model cho cả `PASS` lẫn `FAIL` qua nhiều lượt hay không.",
        "",
        "## 1. Cấu hình cố định & Thiết kế cặp ghép theo seed",
        f"- **Model & tham số:** `{plan['model']}`, `temperature={plan['sampling_params']['temperature']}`, `max_tokens={plan['sampling_params']['max_tokens']}`, `reasoning_enabled={plan['sampling_params']['reasoning_enabled']}` (giữ nguyên luật verifier và định dạng `format_prompt`).",
        f"- **Đề bị loại do vô nghiệm khi chọn seed:** `{len(plan['rejected_candidates'])}` seed (`{[x['seed'] for x in plan['rejected_candidates']]}`).",
        f"- **Seed pilot (tách riêng):** `{plan['pilot_seeds']}` (2 lượt/đề).",
        f"- **Seed đo chính (mới hoàn toàn):** `{plan['main_seeds']}` (3 lượt/đề = 36 lượt dự kiến).",
        f"- **Số cặp (phòng, ca) khả thi trung bình mỗi buổi (6 đề đo chính):** `v2_hard` = `{sum(ctrl_means)/len(ctrl_means):.2f}`, `v2_hard_relaxed` = `{sum(rel_means)/len(rel_means):.2f}`.",
        "",
        "## 2. Kết quả Pilot (seed riêng)",
        "",
        "| Cấu hình | Lượt dự kiến | Lượt thực tế | Lỗi API | PASS | FAIL | Pass rate | Đề có cả PASS & FAIL |",
        "|---|---:|---:|---:|---:|---:|---|---|",
    ]
    for cfg in ("v2_hard", "v2_hard_relaxed"):
        d = pilot_sum[cfg]
        lines.append(
            f"| `{cfg}` | {d['expected_calls']} | {d['actual_calls']} | {d['api_errors']} | "
            f"{d['pass']} | {d['fail']} | {fmt_pr(d['pass_rate'], d['pass'], d['fail'])} | "
            f"{d['tasks_both_pass_fail']}/{d['num_tasks']} |"
        )

    lines.extend(
        [
            "",
            "## 3. Kết quả Đo chính (6 seed mới × 2 cấu hình × 3 lượt)",
            "",
            "| Cấu hình | Lượt dự kiến | Lượt thực tế | Lỗi API | PASS | FAIL | Pass rate | Đủ 3 phản hồi | Cả PASS & FAIL | Toàn PASS | Toàn FAIL | Thiếu lượt |",
            "|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|",
        ]
    )
    for cfg in ("v2_hard", "v2_hard_relaxed"):
        d = main_sum[cfg]
        lines.append(
            f"| `{cfg}` | {d['expected_calls']} | {d['actual_calls']} | {d['api_errors']} | "
            f"{d['pass']} | {d['fail']} | {fmt_pr(d['pass_rate'], d['pass'], d['fail'])} | "
            f"{d['tasks_3_valid']}/{d['num_tasks']} | {d['tasks_both_pass_fail']}/{d['tasks_3_valid']} | "
            f"{d['tasks_all_pass']}/{d['tasks_3_valid']} | {d['tasks_all_fail']}/{d['tasks_3_valid']} | {d['tasks_missing']} |"
        )

    denom_paired = len(paired_3_seeds)
    lines.extend(
        [
            "",
            "### So sánh cặp seed đủ 3 phản hồi cả hai bên",
            f"- **Số cặp seed đủ 3 phản hồi hợp lệ ở cả `v2_hard` và `v2_hard_relaxed`:** `{denom_paired}/6`.",
            f"- **Tỷ lệ đề có cả `PASS` và `FAIL` trên cặp đủ 3 phản hồi:** `v2_hard` = `{paired_ctrl_both}/{denom_paired}` vs `v2_hard_relaxed` = `{paired_rel_both}/{denom_paired}`."
            if denom_paired > 0
            else "- Chưa có cặp seed nào đủ 3 phản hồi cả hai bên (`chưa đo`).",
            "",
            "### Chi tiết từng seed đo chính & Số cặp (phòng, ca) khả thi",
            "",
            "| Seed | `v2_hard` (cặp khả thi TB/buổi) | `v2_hard` (PASS/3) | `v2_hard_relaxed` (cặp khả thi TB/buổi) | `v2_hard_relaxed` (PASS/3) |",
            "|---:|---:|---|---:|---|",
        ]
    )
    for s in plan["main_seeds"]:
        c_mean = dom[f"main_v2_hard_{s}"]["mean"]
        r_mean = dom[f"main_v2_hard_relaxed_{s}"]["mean"]
        c_out = by_seed_cfg[s]["v2_hard"]
        r_out = by_seed_cfg[s]["v2_hard_relaxed"]
        c_p = sum(1 for o in c_out if o == "PASS")
        r_p = sum(1 for o in r_out if o == "PASS")
        c_str = f"{c_p}/{len(c_out)}" if c_out else "chưa đo"
        r_str = f"{r_p}/{len(r_out)}" if r_out else "chưa đo"
        lines.append(f"| `{s}` | {c_mean:.2f} | {c_str} (`{','.join(c_out) if c_out else '—'}`) | {r_mean:.2f} | {r_str} (`{','.join(r_out) if r_out else '—'}`) |")

    lines.extend(
        [
            "",
            "## 4. Đặt cạnh kết quả thí nghiệm gốc (`v1`, 12 đề × 3 lượt)",
            "- **Thí nghiệm gốc (`data/raw.jsonl`):** `10/36` `PASS` (`27.8%`), mức `hard` đạt `0/12` `PASS`, toàn bộ 12 đề có `1/12` đề (`medium_02`) cho cả `PASS` lẫn `FAIL`.",
            f"- **Đợt hiệu chỉnh mới (`data/calibration/raw.jsonl`):** `v2_hard` đạt `{fmt_pr(main_sum['v2_hard']['pass_rate'], main_sum['v2_hard']['pass'], main_sum['v2_hard']['fail'])}` (`{main_sum['v2_hard']['tasks_both_pass_fail']}/{main_sum['v2_hard']['tasks_3_valid']}` cả PASS & FAIL); `v2_hard_relaxed` đạt `{fmt_pr(main_sum['v2_hard_relaxed']['pass_rate'], main_sum['v2_hard_relaxed']['pass'], main_sum['v2_hard_relaxed']['fail'])}` (`{main_sum['v2_hard_relaxed']['tasks_both_pass_fail']}/{main_sum['v2_hard_relaxed']['tasks_3_valid']}` cả PASS & FAIL).",
            "",
            "## 5. Kết luận & Giới hạn mẫu nhỏ",
            "- Giới hạn: Mẫu đo mới chỉ gồm `6` cặp seed (`18` lượt/cấu hình), và với `reasoning_enabled=False` trên 6 buổi học, model vẫn gặp khó khăn đáng kể ở các ràng buộc tổ hợp đồng thời (thiết bị, sức chứa, xung đột nhóm).",
            "",
        ]
    )

    atomic_write_text(report_out, "\n".join(lines))
    return {"pilot": pilot_sum, "main": main_sum, "paired_3_seeds": denom_paired}


def main() -> None:
    parser = argparse.ArgumentParser(description="Difficulty calibration experiment CLI.")
    sub = parser.add_subparsers(dest="cmd")

    p_prep = sub.add_parser("prepare", help="Prepare pilot & main paired tasks and plan.json")
    p_prep.add_argument("--extra-slots", type=int, default=1)

    p_pilot = sub.add_parser("run-pilot", help="Run pilot calls on pilot_tasks.jsonl")
    p_pilot.add_argument("--overwrite", action="store_true")

    p_main = sub.add_parser("run-main", help="Run main calibration calls on tasks.jsonl")
    p_main.add_argument("--overwrite", action="store_true")

    p_rep = sub.add_parser("report", help="Re-score calibration logs offline and write report (default)")
    p_rep.add_argument("--report", type=Path, default=DEFAULT_REPORT)

    args = parser.parse_args()
    if args.cmd == "prepare":
        plan = prepare_calibration(extra_slots=args.extra_slots)
        print(
            f"Prepared pilot seeds={plan['pilot_seeds']}, main seeds={plan['main_seeds']}, "
            f"rejected={len(plan['rejected_candidates'])}"
        )
    elif args.cmd == "run-pilot":
        n = _run_tasks_to_jsonl(CAL_DIR / "pilot_tasks.jsonl", CAL_DIR / "pilot_raw.jsonl", trials=2, overwrite=args.overwrite)
        print(f"Recorded {n} pilot calls -> {CAL_DIR / 'pilot_raw.jsonl'}")
    elif args.cmd == "run-main":
        n = _run_tasks_to_jsonl(CAL_DIR / "tasks.jsonl", CAL_DIR / "raw.jsonl", trials=3, overwrite=args.overwrite)
        print(f"Recorded {n} main calibration calls -> {CAL_DIR / 'raw.jsonl'}")
    else:
        rep_p = getattr(args, "report", DEFAULT_REPORT)
        res = build_report(rep_p)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        print(f"Wrote {rep_p}")


if __name__ == "__main__":
    main()
