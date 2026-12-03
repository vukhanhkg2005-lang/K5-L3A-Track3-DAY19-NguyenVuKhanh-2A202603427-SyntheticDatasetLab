"""Exhaustive enumeration on small tasks: compare verify_schedule against an independent oracle."""

from __future__ import annotations

import itertools
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.models import Room, Session, Task
from src.verifier import verify_schedule


def independent_naive_oracle(task: Task, schedule: list[dict[str, str]]) -> bool:
    """Completely independent rule checker (no shared helper with src/verifier.py).

    Assumes `schedule` is a list of dicts with session_id, room_id, slot.
    """
    if len(schedule) != len(task.sessions):
        return False

    session_map = {s.session_id: s for s in task.sessions}
    room_map = {r.room_id: r for r in task.rooms}

    seen_sids = []
    for row in schedule:
        sid = row["session_id"]
        rid = row["room_id"]
        sl = row["slot"]
        if sid not in session_map or rid not in room_map:
            return False
        seen_sids.append(sid)
        s = session_map[sid]
        r = room_map[rid]
        if sl not in s.allowed_slots:
            return False
        if sl not in r.open_slots:
            return False
        if r.capacity < s.size:
            return False
        for eq in s.required_equipment:
            if eq not in r.equipment:
                return False

    if len(set(seen_sids)) != len(task.sessions):
        return False

    # Pairwise conflict check (independent of dict/set key indexing)
    for i in range(len(schedule)):
        for j in range(i + 1, len(schedule)):
            a = schedule[i]
            b = schedule[j]
            if a["slot"] == b["slot"]:
                if a["room_id"] == b["room_id"]:
                    return False
                if session_map[a["session_id"]].group == session_map[b["session_id"]].group:
                    return False
    return True


def build_small_tasks() -> list[Task]:
    return [
        Task(
            task_id="small_1",
            seed=1,
            difficulty="easy",
            slots=("Mon_AM", "Mon_PM"),
            sessions=(
                Session("S1", "CS1", 25, ("projector",), ("Mon_AM", "Mon_PM")),
                Session("S2", "CS2", 20, (), ("Mon_AM", "Mon_PM")),
            ),
            rooms=(
                Room("R101", 25, ("projector",), ("Mon_AM", "Mon_PM")),
                Room("R102", 20, (), ("Mon_AM",)),
            ),
        ),
        Task(
            task_id="small_2",
            seed=2,
            difficulty="easy",
            slots=("Mon_AM", "Mon_PM"),
            sessions=(
                Session("S1", "CS1", 30, ("lab_pc",), ("Mon_AM", "Mon_PM")),
                Session("S2", "CS1", 20, (), ("Mon_AM", "Mon_PM")),
                Session("S3", "CS2", 20, (), ("Mon_AM",)),
            ),
            rooms=(
                Room("R101", 30, ("lab_pc", "projector"), ("Mon_AM", "Mon_PM")),
                Room("R102", 25, ("projector",), ("Mon_AM", "Mon_PM")),
            ),
        ),
    ]


def main() -> None:
    tasks = build_small_tasks()
    rows: list[str] = []
    total_candidates = 0
    total_disagreements = 0

    for task in tasks:
        choices = [(r.room_id, sl) for r in task.rooms for sl in task.slots]
        # Every session gets one (room_id, slot) from all room x slot combinations
        all_assignments = itertools.product(choices, repeat=len(task.sessions))
        cand_count = 0
        pass_count = 0
        disagree_count = 0

        for combo in all_assignments:
            cand_count += 1
            schedule = [
                {"session_id": sess.session_id, "room_id": rid, "slot": sl}
                for sess, (rid, sl) in zip(task.sessions, combo)
            ]
            oracle_ok = independent_naive_oracle(task, schedule)
            ver_res = verify_schedule(task, json.dumps({"schedule": schedule}))
            if oracle_ok:
                pass_count += 1
            if oracle_ok != ver_res.passed:
                disagree_count += 1

        total_candidates += cand_count
        total_disagreements += disagree_count
        rows.append(
            f"| `{task.task_id}` | {len(task.sessions)} | {len(task.rooms)} | {len(task.slots)} | "
            f"{cand_count} | {pass_count} | {cand_count - pass_count} | {disagree_count} |"
        )

    lines = [
        "# Đối chiếu Verifier bằng Liệt kê Toàn bộ trên Đề nhỏ",
        "",
        "Để kiểm chứng độ tin cậy của `verify_schedule` không chỉ trên vài test thủ công, "
        "`scripts/run_exhaustive.py` liệt kê **toàn bộ** lịch ứng viên `(số_phòng × số_ca)^số_buổi` "
        "trên các đề nhỏ và đối chiếu `verify_schedule` với `independent_naive_oracle` (viết độc lập hoàn toàn, không dùng chung hàm kiểm luật).",
        "",
        "| Đề | Số buổi | Số phòng | Số ca | Tổng lịch ứng viên | Số lịch hợp lệ | Số lịch sai | Số bất đồng thực đo |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
        *rows,
        "",
        f"**Tổng cộng:** Đã kiểm tra `{total_candidates}` lịch ứng viên; số bất đồng giữa `verify_schedule` và oracle độc lập = **`{total_disagreements}`**.",
        "",
    ]

    out_path = ROOT / "reports" / "exhaustive_check.md"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {out_path} (candidates={total_candidates}, disagreements={total_disagreements})")


if __name__ == "__main__":
    main()
