"""Regression tests for scripts/run_calibration.py path guards and duplicate log checks."""

import json
import tempfile
import unittest
from pathlib import Path

from scripts.run_calibration import build_report
from src.models import Room, Session, Task


class TestCalibrationGuards(unittest.TestCase):
    def _setup_cal_dir(self, cal_dir: Path) -> None:
        cal_dir.mkdir(parents=True, exist_ok=True)
        t_ctrl = Task(
            task_id="main_v2_hard_4010",
            seed=4010,
            difficulty="hard",
            slots=("Mon_AM",),
            sessions=(Session("S1", "CS1", 20, (), ("Mon_AM",)),),
            rooms=(Room("R101", 30, (), ("Mon_AM",)),),
        )
        t_rel = Task(
            task_id="main_v2_hard_relaxed_4010",
            seed=4010,
            difficulty="hard",
            slots=("Mon_AM",),
            sessions=(Session("S1", "CS1", 20, (), ("Mon_AM",)),),
            rooms=(Room("R101", 30, (), ("Mon_AM",)),),
        )
        (cal_dir / "pilot_tasks.jsonl").write_text(
            json.dumps({**t_ctrl.to_dict(), "cal_config": "v2_hard"}) + "\n", encoding="utf-8"
        )
        (cal_dir / "pilot_raw.jsonl").write_text("KEEP_PILOT_RAW\n", encoding="utf-8")
        (cal_dir / "tasks.jsonl").write_text(
            json.dumps({**t_ctrl.to_dict(), "cal_config": "v2_hard"})
            + "\n"
            + json.dumps({**t_rel.to_dict(), "cal_config": "v2_hard_relaxed"})
            + "\n",
            encoding="utf-8",
        )
        (cal_dir / "plan.json").write_text(
            json.dumps(
                {
                    "model": "test-model",
                    "sampling_params": {"temperature": 0.7, "max_tokens": 1024, "reasoning_enabled": False},
                    "rejected_candidates": [],
                    "pilot_seeds": [4001],
                    "pilot_trials_per_task": 2,
                    "main_seeds": [4010],
                    "main_trials_per_task": 3,
                    "domain_summary": {
                        "main_v2_hard_4010": {"mean": 1.0},
                        "main_v2_hard_relaxed_4010": {"mean": 1.0},
                    },
                }
            ),
            encoding="utf-8",
        )

    def test_report_cannot_overwrite_pilot_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cal_dir = Path(tmp) / "cal"
            self._setup_cal_dir(cal_dir)
            (cal_dir / "raw.jsonl").write_text("", encoding="utf-8")

            with self.assertRaises(ValueError):
                build_report(cal_dir / "pilot_raw.jsonl", cal_dir=cal_dir)
            self.assertEqual((cal_dir / "pilot_raw.jsonl").read_text(encoding="utf-8"), "KEEP_PILOT_RAW\n")

            with self.assertRaises(ValueError):
                build_report(cal_dir / "pilot_tasks.jsonl", cal_dir=cal_dir)

    def test_duplicate_id_and_duplicate_trial_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cal_dir = Path(tmp) / "cal"
            self._setup_cal_dir(cal_dir)
            (cal_dir / "pilot_raw.jsonl").write_text("", encoding="utf-8")

            # Repeating the exact same line 3 times must fail
            row = json.dumps(
                {
                    "id": "dup_1",
                    "task_id": "main_v2_hard_4010",
                    "trial": 1,
                    "raw_response": json.dumps({"schedule": [{"session_id": "S1", "room_id": "R101", "slot": "Mon_AM"}]}),
                }
            )
            (cal_dir / "raw.jsonl").write_text("\n".join([row, row, row]) + "\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                build_report(cal_dir / "report.md", cal_dir=cal_dir)

            # Different IDs but same (task_id, trial) must also fail
            rows_same_trial = [
                json.dumps(
                    {
                        "id": f"id_{i}",
                        "task_id": "main_v2_hard_4010",
                        "trial": 1,
                        "raw_response": json.dumps({"schedule": [{"session_id": "S1", "room_id": "R101", "slot": "Mon_AM"}]}),
                    }
                )
                for i in range(1, 4)
            ]
            (cal_dir / "raw.jsonl").write_text("\n".join(rows_same_trial) + "\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                build_report(cal_dir / "report.md", cal_dir=cal_dir)


if __name__ == "__main__":
    unittest.main()
