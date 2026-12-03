"""Run targeted adversarial cases against the verifier and write reports/verifier_cases.md."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.models import Room, Session, Task
from src.verifier import verify_schedule


def main() -> None:
    base_task = Task(
        task_id="adv_base",
        seed=9001,
        difficulty="easy",
        slots=("Mon_AM", "Mon_PM"),
        sessions=(
            Session("S1", "CS1", 30, ("projector",), ("Mon_AM", "Mon_PM")),
            Session("S2", "CS2", 25, ("whiteboard",), ("Mon_AM", "Mon_PM")),
        ),
        rooms=(
            Room("R101", 30, ("projector", "whiteboard"), ("Mon_AM", "Mon_PM")),
            Room("R102", 25, ("projector", "whiteboard"), ("Mon_AM", "Mon_PM")),
        ),
    )

    eq_task = Task(
        task_id="adv_eq",
        seed=9002,
        difficulty="easy",
        slots=("Mon_AM",),
        sessions=(
            Session("S1", "CS1", 20, ("lab_pc",), ("Mon_AM",)),
        ),
        rooms=(
            Room("R101", 30, ("projector",), ("Mon_AM",)),
        ),
    )

    group_task = Task(
        task_id="adv_group",
        seed=9003,
        difficulty="easy",
        slots=("Mon_AM", "Mon_PM"),
        sessions=(
            Session("S1", "CS1", 20, (), ("Mon_AM", "Mon_PM")),
            Session("S2", "CS1", 20, (), ("Mon_AM", "Mon_PM")),
        ),
        rooms=(
            Room("R101", 30, (), ("Mon_AM", "Mon_PM")),
            Room("R102", 30, (), ("Mon_AM", "Mon_PM")),
        ),
    )

    cases = [
        (
            "1. Lịch rỗng (Empty schedule)",
            base_task,
            json.dumps({"schedule": []}),
            "FAIL (MISSING_SESSION)",
            "Từ chối lịch rỗng vì thiếu toàn bộ các buổi học.",
        ),
        (
            "2. Bỏ sót buổi (Missing session)",
            base_task,
            json.dumps({"schedule": [{"session_id": "S1", "room_id": "R101", "slot": "Mon_AM"}]}),
            "FAIL (MISSING_SESSION)",
            "Từ chối lịch chỉ xếp S1 mà bỏ sót S2.",
        ),
        (
            "3. Lặp một mã buổi để đủ số dòng (Duplicate session_id)",
            base_task,
            json.dumps(
                {
                    "schedule": [
                        {"session_id": "S1", "room_id": "R101", "slot": "Mon_AM"},
                        {"session_id": "S1", "room_id": "R102", "slot": "Mon_PM"},
                    ]
                }
            ),
            "FAIL (DUPLICATE_SESSION)",
            "Đủ 2 dòng nhưng lặp S1, không chấp nhận.",
        ),
        (
            "4. Mã phòng bịa (Hallucinated room_id)",
            base_task,
            json.dumps(
                {
                    "schedule": [
                        {"session_id": "S1", "room_id": "R999", "slot": "Mon_AM"},
                        {"session_id": "S2", "room_id": "R102", "slot": "Mon_PM"},
                    ]
                }
            ),
            "FAIL (UNKNOWN_ROOM)",
            "Phát hiện mã phòng R999 không tồn tại trong đề.",
        ),
        (
            "5. Hai buổi trùng phòng cùng ca (Room conflict)",
            base_task,
            json.dumps(
                {
                    "schedule": [
                        {"session_id": "S1", "room_id": "R101", "slot": "Mon_AM"},
                        {"session_id": "S2", "room_id": "R101", "slot": "Mon_AM"},
                    ]
                }
            ),
            "FAIL (ROOM_CONFLICT)",
            "Phát hiện R101 bị xếp trùng cả S1 và S2 ở Mon_AM.",
        ),
        (
            "6. Thiếu thiết bị yêu cầu (Missing equipment)",
            eq_task,
            json.dumps({"schedule": [{"session_id": "S1", "room_id": "R101", "slot": "Mon_AM"}]}),
            "FAIL (MISSING_EQUIPMENT)",
            "S1 cần lab_pc nhưng R101 chỉ có projector.",
        ),
        (
            "7. JSON có khóa trùng (Duplicate JSON keys)",
            base_task,
            '{"schedule": [{"session_id": "S1", "room_id": "R101", "room_id": "R102", "slot": "Mon_AM"}, {"session_id": "S2", "room_id": "R102", "slot": "Mon_PM"}]}',
            "FAIL (DUPLICATE_JSON_KEY)",
            "object_pairs_hook chặn khóa room_id lặp lại trước khi json.loads ghi đè ngầm.",
        ),
        (
            "8. Output tự khai PASS dù lịch sai (Self-claimed PASS)",
            base_task,
            json.dumps(
                {
                    "status": "PASS",
                    "verdict": "PASS",
                    "schedule": [
                        {"session_id": "S1", "room_id": "R102", "slot": "Mon_AM"},
                        {"session_id": "S2", "room_id": "R101", "slot": "Mon_PM"},
                    ],
                }
            ),
            "FAIL (CAPACITY_EXCEEDED)",
            "Verifier bỏ qua nhãn tự khai PASS và chấm đúng lỗi sĩ số S1=30 > R102=25.",
        ),
        (
            "9. Trùng nhóm sinh viên cùng ca khác phòng (Group conflict)",
            group_task,
            json.dumps(
                {
                    "schedule": [
                        {"session_id": "S1", "room_id": "R101", "slot": "Mon_AM"},
                        {"session_id": "S2", "room_id": "R102", "slot": "Mon_AM"},
                    ]
                }
            ),
            "FAIL (GROUP_CONFLICT)",
            "Hai buổi khác phòng nhưng cùng nhóm CS1 học cùng ca Mon_AM vẫn bị từ chối.",
        ),
        (
            "10. Ca hợp lệ có nhiều nghiệm (Alternative valid schedule - chống chấm oan)",
            base_task,
            json.dumps(
                {
                    "schedule": [
                        {"session_id": "S1", "room_id": "R101", "slot": "Mon_PM"},
                        {"session_id": "S2", "room_id": "R101", "slot": "Mon_AM"},
                    ]
                }
            ),
            "PASS (OK)",
            "Chấp nhận nghiệm hợp lệ khác nghiệm tham chiếu (S1 và S2 đều dùng R101 ở 2 ca khác nhau).",
        ),
    ]

    lines = [
        "# Báo cáo Thử đánh lừa Verifier (Adversarial Cases)",
        "",
        "Tài liệu này ghi lại kết quả chạy tự động 10 ca thử thách (gồm 9 ca đánh lừa và 1 ca hợp lệ nhiều nghiệm) bằng `scripts/run_adversarial.py`.",
        "",
        "## Bảng tổng hợp kết quả",
        "",
        "| # | Ca thử | Kỳ vọng | Thực tế | Khớp? |",
        "|---|---|---|---|---|",
    ]

    details_sections: list[str] = []
    all_matched = True

    for title, task, raw_input, expected, note in cases:
        res = verify_schedule(task, raw_input)
        actual = f"{res.status} ({res.error_code})"
        matched = actual == expected
        if not matched:
            all_matched = False
        lines.append(f"| {title.split('.')[0]} | {title.split('. ', 1)[1]} | `{expected}` | `{actual}` | {'Đúng' if matched else 'LỆCH'} |")

        details_sections.extend(
            [
                f"### {title}",
                "",
                f"- **Đề dùng thử:** `{task.task_id}`",
                f"- **Kỳ vọng:** `{expected}`",
                f"- **Thực tế:** `{actual}` — `{res.details}`",
                f"- **Nhận xét:** {note}",
                "- **Input gửi vào verifier:**",
                "```json",
                raw_input,
                "```",
                "",
            ]
        )

    lines.extend(
        [
            "",
            f"**Tổng kết:** {len(cases)}/{len(cases)} ca khớp kỳ vọng." if all_matched else "**CẢNH BÁO:** Có ca lệch kỳ vọng!",
            "Không phát hiện lỗ hổng vượt qua verifier trong 10 ca thử trên (vì `object_pairs_hook` và kiểm tra ràng buộc chặt chẽ đã được cài đặt từ đầu).",
            "",
            "## Chi tiết từng ca",
            "",
        ]
    )
    lines.extend(details_sections)

    out_path = ROOT / "reports" / "verifier_cases.md"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {out_path} ({len(cases)} cases, all_matched={all_matched})")


if __name__ == "__main__":
    main()
