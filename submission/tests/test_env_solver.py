"""Tests for ClassroomSchedulingEnv (v1 & v2) and independent backtracking solver."""

import json
import unittest
from pathlib import Path

from src.env import DIFFICULTY_CONFIGS, ClassroomSchedulingEnv
from src.models import Room, Session, Task
from src.solver import solve_task
from src.verifier import verify_schedule


class TestEnvAndSolver(unittest.TestCase):
    def test_reset_is_deterministic_for_same_seed_v1_and_v2(self) -> None:
        for ver in ("v1", "v2"):
            env1 = ClassroomSchedulingEnv(version=ver)
            env2 = ClassroomSchedulingEnv(version=ver)
            t1 = env1.reset(seed=42, difficulty="medium")
            t2 = env2.reset(seed=42, difficulty="medium")
            self.assertEqual(t1.to_dict(), t2.to_dict())

    def test_v2_slot_counts_within_bounds_no_duplicates_and_valid_slots(self) -> None:
        env = ClassroomSchedulingEnv(version="v2")
        for difficulty, cfg in DIFFICULTY_CONFIGS.items():
            for seed in range(50, 60):
                t = env.reset(seed=seed, difficulty=difficulty)
                slot_set = set(t.slots)
                for r in t.rooms:
                    self.assertGreaterEqual(len(r.open_slots), cfg.min_open_slots)
                    self.assertLessEqual(len(r.open_slots), min(cfg.max_open_slots, len(t.slots)))
                    self.assertEqual(len(r.open_slots), len(set(r.open_slots)))
                    self.assertTrue(set(r.open_slots).issubset(slot_set))
                for s in t.sessions:
                    self.assertGreaterEqual(len(s.allowed_slots), cfg.min_allowed_slots)
                    self.assertLessEqual(len(s.allowed_slots), min(cfg.max_allowed_slots, len(t.slots)))
                    self.assertEqual(len(s.allowed_slots), len(set(s.allowed_slots)))
                    self.assertTrue(set(s.allowed_slots).issubset(slot_set))

    def test_v1_reproduces_submitted_tasks_jsonl(self) -> None:
        tasks_path = Path(__file__).resolve().parents[1] / "data" / "tasks.jsonl"
        env = ClassroomSchedulingEnv(version="v1")
        for line in tasks_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            saved = json.loads(line)
            regen = env.reset(seed=saved["seed"], difficulty=saved["difficulty"], task_id=saved["task_id"]).to_dict()
            self.assertEqual(regen, saved)

    def test_prompt_excludes_reference_solution(self) -> None:
        env = ClassroomSchedulingEnv(version="v2")
        task = env.reset(seed=100, difficulty="easy")
        prompt = env.format_prompt(task)
        self.assertIn("HARD CONSTRAINTS", prompt)
        self.assertIn("OUTPUT FORMAT", prompt)
        self.assertNotIn("SOLVED", prompt)

    def test_solver_solvable_unsat_and_step_limit(self) -> None:
        env = ClassroomSchedulingEnv(version="v2")
        for difficulty in ("easy", "medium", "hard"):
            solved_count = 0
            for seed in range(1, 30):
                task = env.reset(seed=seed, difficulty=difficulty)
                sol, reason = solve_task(task)
                if sol is not None:
                    self.assertEqual(reason, "SOLVED")
                    _, result, done, _ = env.step({"schedule": sol})
                    self.assertTrue(done)
                    self.assertTrue(result.passed, f"{difficulty} seed={seed} failed: {result.details}")
                    solved_count += 1
                    if solved_count >= 2:
                        break
            self.assertGreaterEqual(solved_count, 2, f"Could not find 2 solvable {difficulty} tasks.")

        # Genuinely unsat task (2 sessions same group, only 1 slot)
        unsat_task = Task(
            task_id="unsat_1",
            seed=1,
            difficulty="easy",
            slots=("Mon_AM",),
            sessions=(
                Session("S1", "CS1", 20, (), ("Mon_AM",)),
                Session("S2", "CS1", 20, (), ("Mon_AM",)),
            ),
            rooms=(
                Room("R101", 30, (), ("Mon_AM",)),
                Room("R102", 30, (), ("Mon_AM",)),
            ),
        )
        sol_u, reason_u = solve_task(unsat_task)
        self.assertIsNone(sol_u)
        self.assertTrue(reason_u.startswith("UNSAT"))

        # Step-limited solvable task must NOT be labeled UNSAT
        solvable_task = Task(
            task_id="limit_1",
            seed=2,
            difficulty="easy",
            slots=("Mon_AM", "Mon_PM"),
            sessions=(
                Session("S1", "CS1", 20, (), ("Mon_AM", "Mon_PM")),
                Session("S2", "CS2", 20, (), ("Mon_AM", "Mon_PM")),
                Session("S3", "DS1", 20, (), ("Mon_AM", "Mon_PM")),
            ),
            rooms=(
                Room("R101", 30, (), ("Mon_AM", "Mon_PM")),
                Room("R102", 30, (), ("Mon_AM", "Mon_PM")),
            ),
        )
        sol_lim, reason_lim = solve_task(solvable_task, max_steps=1)
        self.assertIsNone(sol_lim)
        self.assertEqual(reason_lim, "SOLVER_STEP_LIMIT")

    def test_verify_direct(self) -> None:
        env = ClassroomSchedulingEnv(version="v2")
        task = env.reset(seed=1, difficulty="easy")
        sol, _ = solve_task(task)
        if sol is not None:
            self.assertTrue(verify_schedule(task, {"schedule": sol}).passed)


if __name__ == "__main__":
    unittest.main()
