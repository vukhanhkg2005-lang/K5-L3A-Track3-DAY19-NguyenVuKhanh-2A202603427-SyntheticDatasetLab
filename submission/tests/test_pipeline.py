"""Tests for offline log re-scoring, deduplication, error guards, and atomic writes."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from src.models import Room, Session, Task
from src.pipeline import process_logs


class TestOfflinePipeline(unittest.TestCase):
    def _write_fixture_tasks(self, path: Path) -> list[Task]:
        t1 = Task(
            task_id="fx_1",
            seed=10,
            difficulty="easy",
            slots=("Mon_AM", "Mon_PM"),
            sessions=(
                Session("S1", "CS1", 20, (), ("Mon_AM", "Mon_PM")),
                Session("S2", "CS2", 20, (), ("Mon_AM", "Mon_PM")),
            ),
            rooms=(
                Room("R101", 30, (), ("Mon_AM", "Mon_PM")),
                Room("R102", 30, (), ("Mon_AM", "Mon_PM")),
            ),
        )
        t2 = Task(
            task_id="fx_2",
            seed=20,
            difficulty="hard",
            slots=("Mon_AM",),
            sessions=(Session("S1", "CS1", 25, ("projector",), ("Mon_AM",)),),
            rooms=(Room("R101", 25, ("projector",), ("Mon_AM",)),),
        )
        with path.open("w", encoding="utf-8") as f:
            for t in (t1, t2):
                f.write(json.dumps(t.to_dict()) + "\n")
        return [t1, t2]

    def test_missing_raw_file_raises_and_writes_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tasks_p = root / "tasks.jsonl"
            raw_p = root / "does_not_exist.jsonl"
            acc_p = root / "accepted.jsonl"
            rej_p = root / "rejected.jsonl"
            self._write_fixture_tasks(tasks_p)

            with self.assertRaises(FileNotFoundError):
                process_logs(tasks_p, raw_p, acc_p, rej_p)
            self.assertFalse(acc_p.exists())
            self.assertFalse(rej_p.exists())

    def test_empty_raw_logs_returns_no_data(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tasks_p = root / "tasks.jsonl"
            raw_p = root / "raw.jsonl"
            acc_p = root / "accepted.jsonl"
            rej_p = root / "rejected.jsonl"
            self._write_fixture_tasks(tasks_p)
            raw_p.write_text("", encoding="utf-8")

            stats = process_logs(tasks_p, raw_p, acc_p, rej_p, expected_trials=3)
            self.assertEqual(stats["total_calls"], 0)
            self.assertIsNone(stats["pass_rate_per_trial"])
            self.assertIsNone(stats["task_pass_rate"])
            self.assertTrue(stats["consistency_checks_passed"])

    def test_repeat_same_line_three_times_fails_and_preserves_existing_outputs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tasks_p = root / "tasks.jsonl"
            raw_p = root / "raw.jsonl"
            acc_p = root / "accepted.jsonl"
            rej_p = root / "rejected.jsonl"
            self._write_fixture_tasks(tasks_p)

            acc_p.write_text('{"sentinel": "keep_me"}\n', encoding="utf-8")
            rej_p.write_text('{"sentinel": "keep_me_rej"}\n', encoding="utf-8")

            line = json.dumps(
                {
                    "id": "dup_id_1",
                    "task_id": "fx_1",
                    "seed": 10,
                    "difficulty": "easy",
                    "trial": 1,
                    "raw_response": json.dumps(
                        {
                            "schedule": [
                                {"session_id": "S1", "room_id": "R101", "slot": "Mon_AM"},
                                {"session_id": "S2", "room_id": "R102", "slot": "Mon_PM"},
                            ]
                        }
                    ),
                }
            )
            raw_p.write_text("\n".join([line, line, line]) + "\n", encoding="utf-8")

            with self.assertRaises(ValueError):
                process_logs(tasks_p, raw_p, acc_p, rej_p)
            self.assertEqual(acc_p.read_text(encoding="utf-8"), '{"sentinel": "keep_me"}\n')
            self.assertEqual(rej_p.read_text(encoding="utf-8"), '{"sentinel": "keep_me_rej"}\n')

    def test_different_ids_same_trial_detected_as_duplicate_trial(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tasks_p = root / "tasks.jsonl"
            raw_p = root / "raw.jsonl"
            acc_p = root / "accepted.jsonl"
            rej_p = root / "rejected.jsonl"
            self._write_fixture_tasks(tasks_p)

            rows = []
            for idx in range(1, 4):
                rows.append(
                    json.dumps(
                        {
                            "id": f"fx_1__dup_trial_{idx}",
                            "task_id": "fx_1",
                            "seed": 10,
                            "difficulty": "easy",
                            "trial": 1,
                            "raw_response": json.dumps(
                                {
                                    "schedule": [
                                        {"session_id": "S1", "room_id": "R101", "slot": "Mon_AM"},
                                        {"session_id": "S2", "room_id": "R102", "slot": "Mon_PM"},
                                    ]
                                }
                            ),
                        }
                    )
                )
            raw_p.write_text("\n".join(rows) + "\n", encoding="utf-8")
            stats = process_logs(tasks_p, raw_p, acc_p, rej_p, expected_trials=3)
            self.assertEqual(stats["total_calls"], 3)
            self.assertEqual(stats["duplicate_trial_entries"], 2)
            self.assertEqual(stats["tasks_missing_trials"], 2)

    def test_unknown_task_id_and_mid_file_error_preserve_outputs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tasks_p = root / "tasks.jsonl"
            raw_p = root / "raw.jsonl"
            acc_p = root / "accepted.jsonl"
            rej_p = root / "rejected.jsonl"
            self._write_fixture_tasks(tasks_p)
            acc_p.write_text("OLD_ACC\n", encoding="utf-8")
            rej_p.write_text("OLD_REJ\n", encoding="utf-8")

            bad_task_line = json.dumps(
                {"id": "bad_1", "task_id": "fx_unknown", "trial": 1, "raw_response": "{}"}
            )
            raw_p.write_text(bad_task_line + "\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                process_logs(tasks_p, raw_p, acc_p, rej_p)
            self.assertEqual(acc_p.read_text(encoding="utf-8"), "OLD_ACC\n")
            self.assertEqual(rej_p.read_text(encoding="utf-8"), "OLD_REJ\n")

            good_line = json.dumps(
                {
                    "id": "ok_1",
                    "task_id": "fx_1",
                    "seed": 10,
                    "difficulty": "easy",
                    "trial": 1,
                    "raw_response": "{}",
                }
            )
            raw_p.write_text(good_line + "\n{broken json line\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                process_logs(tasks_p, raw_p, acc_p, rej_p)
            self.assertEqual(acc_p.read_text(encoding="utf-8"), "OLD_ACC\n")

    def test_path_collision_raises_value_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tasks_p = root / "tasks.jsonl"
            raw_p = root / "raw.jsonl"
            self._write_fixture_tasks(tasks_p)
            raw_p.write_text("", encoding="utf-8")
            with self.assertRaises(ValueError):
                process_logs(tasks_p, raw_p, raw_p, root / "rej.jsonl")

    def test_nonexistent_run_id_raises_and_preserves_outputs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tasks_p = root / "tasks.jsonl"
            raw_p = root / "raw.jsonl"
            acc_p = root / "accepted.jsonl"
            rej_p = root / "rejected.jsonl"
            self._write_fixture_tasks(tasks_p)
            acc_p.write_text("KEEP_ACC\n", encoding="utf-8")
            rej_p.write_text("KEEP_REJ\n", encoding="utf-8")
            raw_p.write_text(
                json.dumps(
                    {
                        "id": "hist_1",
                        "task_id": "fx_1",
                        "seed": 10,
                        "difficulty": "easy",
                        "trial": 1,
                        "raw_response": json.dumps(
                            {
                                "schedule": [
                                    {"session_id": "S1", "room_id": "R101", "slot": "Mon_AM"},
                                    {"session_id": "S2", "room_id": "R102", "slot": "Mon_PM"},
                                ]
                            }
                        ),
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                process_logs(tasks_p, raw_p, acc_p, rej_p, run_id="missing_run")
            self.assertEqual(acc_p.read_text(encoding="utf-8"), "KEEP_ACC\n")
            self.assertEqual(rej_p.read_text(encoding="utf-8"), "KEEP_REJ\n")

            # Historical log without run_id still succeeds when run_id is None
            stats = process_logs(tasks_p, raw_p, acc_p, rej_p, run_id=None)
            self.assertEqual(stats["pass_count"], 1)

    def test_report_path_collision_rejected_in_cli_scripts(self) -> None:
        sub_root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tasks_p = root / "tasks.jsonl"
            raw_p = root / "raw.jsonl"
            abl_p = root / "ablation.jsonl"
            acc_p = root / "acc.jsonl"
            rej_p = root / "rej.jsonl"
            self._write_fixture_tasks(tasks_p)
            raw_p.write_text("", encoding="utf-8")
            abl_p.write_text("", encoding="utf-8")

            # Collision: process_logs.py --report == --raw
            r1 = subprocess.run(
                [
                    sys.executable,
                    str(sub_root / "scripts" / "process_logs.py"),
                    "--tasks",
                    str(tasks_p),
                    "--raw",
                    str(raw_p),
                    "--accepted",
                    str(acc_p),
                    "--rejected",
                    str(rej_p),
                    "--report",
                    str(raw_p),
                ],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(r1.returncode, 0)
            self.assertEqual(raw_p.read_text(encoding="utf-8"), "")
            self.assertFalse(acc_p.exists())

            # Collision: analyze_errors.py --report == --raw
            r2 = subprocess.run(
                [
                    sys.executable,
                    str(sub_root / "scripts" / "analyze_errors.py"),
                    "--tasks",
                    str(tasks_p),
                    "--raw",
                    str(raw_p),
                    "--report",
                    str(raw_p),
                ],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(r2.returncode, 0)
            self.assertEqual(raw_p.read_text(encoding="utf-8"), "")

            # Collision: run_ablation.py report --report == --ablation-raw
            r3 = subprocess.run(
                [
                    sys.executable,
                    str(sub_root / "scripts" / "run_ablation.py"),
                    "report",
                    "--tasks",
                    str(tasks_p),
                    "--baseline-raw",
                    str(raw_p),
                    "--ablation-raw",
                    str(abl_p),
                    "--report",
                    str(abl_p),
                ],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(r3.returncode, 0)
            self.assertEqual(abl_p.read_text(encoding="utf-8"), "")

    def test_dedup_canonical_order_and_consistency(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tasks_p = root / "tasks.jsonl"
            raw_p = root / "raw.jsonl"
            acc_p = root / "accepted.jsonl"
            rej_p = root / "rejected.jsonl"
            self._write_fixture_tasks(tasks_p)

            records = [
                {
                    "id": "fx_1__t1",
                    "task_id": "fx_1",
                    "seed": 10,
                    "difficulty": "easy",
                    "trial": 1,
                    "model": "test-fixture-model",
                    "raw_response": json.dumps(
                        {
                            "schedule": [
                                {"session_id": "S1", "room_id": "R101", "slot": "Mon_AM"},
                                {"session_id": "S2", "room_id": "R102", "slot": "Mon_PM"},
                            ]
                        }
                    ),
                    "api_error": None,
                },
                {
                    "id": "fx_1__t2",
                    "task_id": "fx_1",
                    "seed": 10,
                    "difficulty": "easy",
                    "trial": 2,
                    "model": "test-fixture-model",
                    "raw_response": json.dumps(
                        {
                            "schedule": [
                                {"session_id": "S2", "room_id": "R102", "slot": "Mon_PM"},
                                {"session_id": "S1", "room_id": "R101", "slot": "Mon_AM"},
                            ]
                        }
                    ),
                    "api_error": None,
                },
                {
                    "id": "fx_1__t3",
                    "task_id": "fx_1",
                    "seed": 10,
                    "difficulty": "easy",
                    "trial": 3,
                    "model": "test-fixture-model",
                    "raw_response": json.dumps(
                        {
                            "schedule": [
                                {"session_id": "S1", "room_id": "R101", "slot": "Mon_AM"},
                                {"session_id": "S2", "room_id": "R101", "slot": "Mon_AM"},
                            ]
                        }
                    ),
                    "api_error": None,
                },
                {
                    "id": "fx_2__t1",
                    "task_id": "fx_2",
                    "seed": 20,
                    "difficulty": "hard",
                    "trial": 1,
                    "model": "test-fixture-model",
                    "raw_response": None,
                    "api_error": "HTTP_429: rate limit",
                },
                {
                    "id": "fx_2__t2",
                    "task_id": "fx_2",
                    "seed": 20,
                    "difficulty": "hard",
                    "trial": 2,
                    "model": "test-fixture-model",
                    "raw_response": json.dumps(
                        {"schedule": [{"session_id": "S1", "room_id": "R101", "slot": "Mon_AM"}]}
                    ),
                    "api_error": None,
                },
            ]
            with raw_p.open("w", encoding="utf-8") as f:
                for r in records:
                    f.write(json.dumps(r) + "\n")

            stats = process_logs(tasks_p, raw_p, acc_p, rej_p, expected_trials=3)
            self.assertEqual(stats["total_calls"], 5)
            self.assertEqual(stats["evaluable_responses"], 4)
            self.assertEqual(stats["api_errors"], 1)
            self.assertEqual(stats["pass_count"], 3)
            self.assertEqual(stats["fail_count"], 1)
            self.assertEqual(stats["duplicate_pass_count"], 1)
            self.assertEqual(stats["accepted_count"], 2)
            self.assertEqual(stats["rejected_count"], 3)
            self.assertAlmostEqual(stats["pass_rate_per_trial"], 3 / 4)
            self.assertEqual(stats["tasks_both_pass_fail"], 1)
            self.assertEqual(stats["tasks_missing_trials"], 1)
            self.assertEqual(stats["error_code_counts"], {"ROOM_CONFLICT": 1})

            stats2 = process_logs(tasks_p, raw_p, acc_p, rej_p, expected_trials=3)
            self.assertEqual(stats, stats2)


if __name__ == "__main__":
    unittest.main()
