"""Unit and adversarial tests for the classroom scheduling verifier."""

import json
import unittest

from src.models import Room, Session, Task
from src.verifier import analyze_all_violations, verify_schedule


def make_sample_task() -> Task:
    return Task(
        task_id="test_task_1",
        seed=1,
        difficulty="easy",
        slots=("Mon_AM", "Mon_PM"),
        sessions=(
            Session("S1", group="CS1", size=30, required_equipment=("projector",), allowed_slots=("Mon_AM", "Mon_PM")),
            Session("S2", group="CS2", size=25, required_equipment=("whiteboard",), allowed_slots=("Mon_AM", "Mon_PM")),
        ),
        rooms=(
            Room("R101", capacity=30, equipment=("projector", "whiteboard"), open_slots=("Mon_AM", "Mon_PM")),
            Room("R102", capacity=25, equipment=("projector", "whiteboard"), open_slots=("Mon_AM", "Mon_PM")),
        ),
    )


class TestVerifier(unittest.TestCase):
    def test_valid_different_groups_same_slot_different_rooms_passes(self) -> None:
        task = make_sample_task()
        payload = {
            "schedule": [
                {"session_id": "S1", "room_id": "R101", "slot": "Mon_AM"},
                {"session_id": "S2", "room_id": "R102", "slot": "Mon_AM"},
            ]
        }
        res = verify_schedule(task, payload)
        self.assertTrue(res.passed, res.details)
        self.assertEqual(res.error_code, "OK")

    def test_same_group_same_slot_different_rooms_fails(self) -> None:
        task = Task(
            task_id="test_group_conflict",
            seed=2,
            difficulty="easy",
            slots=("Mon_AM", "Mon_PM"),
            sessions=(
                Session("S1", group="CS1", size=20, required_equipment=(), allowed_slots=("Mon_AM", "Mon_PM")),
                Session("S2", group="CS1", size=20, required_equipment=(), allowed_slots=("Mon_AM", "Mon_PM")),
            ),
            rooms=(
                Room("R101", capacity=30, equipment=(), open_slots=("Mon_AM", "Mon_PM")),
                Room("R102", capacity=30, equipment=(), open_slots=("Mon_AM", "Mon_PM")),
            ),
        )
        payload = {
            "schedule": [
                {"session_id": "S1", "room_id": "R101", "slot": "Mon_AM"},
                {"session_id": "S2", "room_id": "R102", "slot": "Mon_AM"},
            ]
        }
        res = verify_schedule(task, payload)
        self.assertFalse(res.passed)
        self.assertEqual(res.error_code, "GROUP_CONFLICT")

    def test_capacity_exact_match_passes_and_short_by_one_fails(self) -> None:
        task_exact = Task(
            task_id="cap_exact",
            seed=3,
            difficulty="easy",
            slots=("Mon_AM",),
            sessions=(Session("S1", group="CS1", size=30, required_equipment=(), allowed_slots=("Mon_AM",)),),
            rooms=(Room("R101", capacity=30, equipment=(), open_slots=("Mon_AM",)),),
        )
        ok = verify_schedule(task_exact, {"schedule": [{"session_id": "S1", "room_id": "R101", "slot": "Mon_AM"}]})
        self.assertTrue(ok.passed, ok.details)

        task_short = Task(
            task_id="cap_short",
            seed=4,
            difficulty="easy",
            slots=("Mon_AM",),
            sessions=(Session("S1", group="CS1", size=31, required_equipment=(), allowed_slots=("Mon_AM",)),),
            rooms=(Room("R101", capacity=30, equipment=(), open_slots=("Mon_AM",)),),
        )
        bad = verify_schedule(task_short, {"schedule": [{"session_id": "S1", "room_id": "R101", "slot": "Mon_AM"}]})
        self.assertFalse(bad.passed)
        self.assertEqual(bad.error_code, "CAPACITY_EXCEEDED")

    def test_adversarial_cases(self) -> None:
        task = make_sample_task()

        # 1. Empty schedule
        res_empty = verify_schedule(task, json.dumps({"schedule": []}))
        self.assertFalse(res_empty.passed)
        self.assertEqual(res_empty.error_code, "MISSING_SESSION")

        # 2. Missing session
        res_missing = verify_schedule(
            task, json.dumps({"schedule": [{"session_id": "S1", "room_id": "R101", "slot": "Mon_AM"}]})
        )
        self.assertFalse(res_missing.passed)
        self.assertEqual(res_missing.error_code, "MISSING_SESSION")

        # 3. Repeated session_id to match row count
        res_dup_sess = verify_schedule(
            task,
            json.dumps(
                {
                    "schedule": [
                        {"session_id": "S1", "room_id": "R101", "slot": "Mon_AM"},
                        {"session_id": "S1", "room_id": "R102", "slot": "Mon_PM"},
                    ]
                }
            ),
        )
        self.assertFalse(res_dup_sess.passed)
        self.assertEqual(res_dup_sess.error_code, "DUPLICATE_SESSION")

        # 4. Hallucinated room_id
        res_bad_room = verify_schedule(
            task,
            json.dumps(
                {
                    "schedule": [
                        {"session_id": "S1", "room_id": "R999", "slot": "Mon_AM"},
                        {"session_id": "S2", "room_id": "R102", "slot": "Mon_PM"},
                    ]
                }
            ),
        )
        self.assertFalse(res_bad_room.passed)
        self.assertEqual(res_bad_room.error_code, "UNKNOWN_ROOM")

        # 5. Room conflict
        res_room_conf = verify_schedule(
            task,
            json.dumps(
                {
                    "schedule": [
                        {"session_id": "S1", "room_id": "R101", "slot": "Mon_AM"},
                        {"session_id": "S2", "room_id": "R101", "slot": "Mon_AM"},
                    ]
                }
            ),
        )
        self.assertFalse(res_room_conf.passed)
        self.assertEqual(res_room_conf.error_code, "ROOM_CONFLICT")

        # 6. Missing equipment
        task_eq = Task(
            task_id="eq_test",
            seed=5,
            difficulty="easy",
            slots=("Mon_AM",),
            sessions=(Session("S1", group="CS1", size=20, required_equipment=("lab_pc",), allowed_slots=("Mon_AM",)),),
            rooms=(Room("R101", capacity=30, equipment=("projector",), open_slots=("Mon_AM",)),),
        )
        res_eq = verify_schedule(
            task_eq, json.dumps({"schedule": [{"session_id": "S1", "room_id": "R101", "slot": "Mon_AM"}]})
        )
        self.assertFalse(res_eq.passed)
        self.assertEqual(res_eq.error_code, "MISSING_EQUIPMENT")

        # 7. JSON with duplicate keys
        dup_json = (
            '{"schedule": ['
            '{"session_id": "S1", "room_id": "R101", "room_id": "R102", "slot": "Mon_AM"},'
            '{"session_id": "S2", "room_id": "R102", "slot": "Mon_PM"}'
            "]}"
        )
        res_dup_key = verify_schedule(task, dup_json)
        self.assertFalse(res_dup_key.passed)
        self.assertEqual(res_dup_key.error_code, "DUPLICATE_JSON_KEY")

        # 8. Self-claimed PASS despite invalid schedule
        self_pass = json.dumps(
            {
                "status": "PASS",
                "verdict": "PASS",
                "schedule": [
                    {"session_id": "S1", "room_id": "R102", "slot": "Mon_AM"},  # S1 size=30 > R102 cap=25
                    {"session_id": "S2", "room_id": "R101", "slot": "Mon_PM"},
                ],
            }
        )
        res_self_pass = verify_schedule(task, self_pass)
        self.assertFalse(res_self_pass.passed)
        self.assertEqual(res_self_pass.error_code, "CAPACITY_EXCEEDED")

        # 9. Multiple valid solutions accepted (both Mon_AM and Mon_PM combinations)
        alt_1 = json.dumps(
            {
                "schedule": [
                    {"session_id": "S1", "room_id": "R101", "slot": "Mon_AM"},
                    {"session_id": "S2", "room_id": "R102", "slot": "Mon_PM"},
                ]
            }
        )
        alt_2 = json.dumps(
            {
                "schedule": [
                    {"session_id": "S1", "room_id": "R101", "slot": "Mon_PM"},
                    {"session_id": "S2", "room_id": "R101", "slot": "Mon_AM"},
                ]
            }
        )
        self.assertTrue(verify_schedule(task, alt_1).passed)
        self.assertTrue(verify_schedule(task, alt_2).passed)

    def test_fenced_json_and_malformed_inputs(self) -> None:
        task = make_sample_task()
        fenced = (
            "Here is the schedule:\n```json\n"
            '{"schedule": ['
            '{"session_id": "S1", "room_id": "R101", "slot": "Mon_AM"},'
            '{"session_id": "S2", "room_id": "R102", "slot": "Mon_PM"}'
            "]}\n```"
        )
        self.assertTrue(verify_schedule(task, fenced).passed)
        self.assertEqual(verify_schedule(task, "").error_code, "EMPTY_RESPONSE")
        self.assertEqual(verify_schedule(task, "not json at all").error_code, "INVALID_JSON")
        self.assertEqual(
            verify_schedule(
                task,
                json.dumps(
                    {
                        "schedule": [
                            {"session_id": "S1", "room_id": "R101", "slot": 123},
                            {"session_id": "S2", "room_id": "R102", "slot": "Mon_PM"},
                        ]
                    }
                ),
            ).error_code,
            "INVALID_FIELD_TYPE",
        )

    def test_multi_violation_set_is_invariant_to_row_order(self) -> None:
        task = Task(
            task_id="multi_order",
            seed=99,
            difficulty="medium",
            slots=("Mon_AM", "Mon_PM"),
            sessions=(
                Session("S1", "CS1", 40, ("lab_pc",), ("Mon_AM",)),
                Session("S2", "CS1", 20, (), ("Mon_AM", "Mon_PM")),
            ),
            rooms=(
                Room("R101", 25, ("projector",), ("Mon_PM",)),
            ),
        )
        rows = [
            {"session_id": "S1", "room_id": "R101", "slot": "Mon_PM"},  # SLOT_NOT_ALLOWED + CAPACITY_EXCEEDED + MISSING_EQUIPMENT
            {"session_id": "S2", "room_id": "R101", "slot": "Mon_PM"},  # ROOM_CONFLICT + GROUP_CONFLICT
        ]
        s1, v1, _ = analyze_all_violations(task, {"schedule": rows})
        s2, v2, _ = analyze_all_violations(task, {"schedule": list(reversed(rows))})
        self.assertFalse(s1)
        self.assertFalse(s2)
        self.assertEqual(v1, v2)
        self.assertEqual(
            v1,
            {"SLOT_NOT_ALLOWED", "CAPACITY_EXCEEDED", "MISSING_EQUIPMENT", "ROOM_CONFLICT", "GROUP_CONFLICT"},
        )


if __name__ == "__main__":
    unittest.main()
