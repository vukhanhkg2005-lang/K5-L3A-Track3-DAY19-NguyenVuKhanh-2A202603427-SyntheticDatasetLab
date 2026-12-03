"""Single-step Classroom Scheduling Environment."""

from __future__ import annotations

import json
import random
from dataclasses import dataclass
from typing import Any

from .models import Room, Session, Task, VerifyResult
from .verifier import verify_schedule

EQUIPMENT_POOL = ("projector", "whiteboard", "lab_pc", "audio", "smartboard")
SLOTS_POOL = ("Mon_AM", "Mon_PM", "Tue_AM", "Tue_PM", "Wed_AM", "Wed_PM")
GROUPS_POOL = ("CS1", "CS2", "DS1", "AI1")


@dataclass(frozen=True)
class DifficultyConfig:
    num_sessions: int
    num_rooms: int
    num_slots: int
    num_groups: int
    min_allowed_slots: int
    max_allowed_slots: int
    min_open_slots: int
    max_open_slots: int
    max_req_equipment: int
    capacity_tightness: float  # lower = tighter capacities


DIFFICULTY_CONFIGS: dict[str, DifficultyConfig] = {
    "easy": DifficultyConfig(
        num_sessions=3,
        num_rooms=3,
        num_slots=3,
        num_groups=3,
        min_allowed_slots=2,
        max_allowed_slots=3,
        min_open_slots=2,
        max_open_slots=3,
        max_req_equipment=1,
        capacity_tightness=1.35,
    ),
    "medium": DifficultyConfig(
        num_sessions=5,
        num_rooms=3,
        num_slots=4,
        num_groups=3,
        min_allowed_slots=2,
        max_allowed_slots=3,
        min_open_slots=2,
        max_open_slots=4,
        max_req_equipment=2,
        capacity_tightness=1.15,
    ),
    "hard": DifficultyConfig(
        num_sessions=6,
        num_rooms=3,
        num_slots=4,
        num_groups=3,
        min_allowed_slots=2,
        max_allowed_slots=3,
        min_open_slots=2,
        max_open_slots=4,
        max_req_equipment=2,
        capacity_tightness=1.05,
    ),
}


class ClassroomSchedulingEnv:
    """Single-step environment for multi-constraint classroom scheduling."""

    def __init__(self, version: str = "v1") -> None:
        if version not in ("v1", "v2"):
            raise ValueError(f"Unsupported generator version {version!r}. Choose 'v1' or 'v2'.")
        self.version = version
        self.current_task: Task | None = None

    def reset(
        self,
        seed: int,
        difficulty: str = "medium",
        task_id: str | None = None,
        version: str | None = None,
        extra_allowed_slots: int = 0,
    ) -> Task:
        """Deterministically generate a classroom scheduling task from (seed, difficulty).

        version='v1' preserves the exact original generator used for data/tasks.jsonl.
        version='v2' samples open_slots and allowed_slots once per room/session.
        extra_allowed_slots > 0 deterministically loosens each session's allowed_slots
        without perturbing the base RNG stream.
        """
        if difficulty not in DIFFICULTY_CONFIGS:
            raise ValueError(f"Unknown difficulty {difficulty!r}. Choose from {list(DIFFICULTY_CONFIGS)}.")
        gen_ver = version or self.version
        if gen_ver not in ("v1", "v2"):
            raise ValueError(f"Unsupported generator version {gen_ver!r}. Choose 'v1' or 'v2'.")

        cfg = DIFFICULTY_CONFIGS[difficulty]
        rng = random.Random(seed)
        slots = SLOTS_POOL[: cfg.num_slots]
        groups = GROUPS_POOL[: cfg.num_groups]

        rooms: list[Room] = []
        base_caps = [30, 45, 60, 80]
        for i in range(cfg.num_rooms):
            room_id = f"R{101 + i}"
            cap = base_caps[i % len(base_caps)] + rng.choice([-5, 0, 5, 10])
            cap = max(20, cap)
            eq_count = rng.randint(2, len(EQUIPMENT_POOL) - 1)
            equipment = tuple(sorted(rng.sample(EQUIPMENT_POOL, k=eq_count)))
            open_k = rng.randint(cfg.min_open_slots, min(cfg.max_open_slots, len(slots)))
            if gen_ver == "v1":
                open_slots = tuple(s for s in slots if s in set(rng.sample(slots, k=open_k)))
            else:
                chosen_open = set(rng.sample(slots, k=open_k))
                open_slots = tuple(s for s in slots if s in chosen_open)
            rooms.append(
                Room(
                    room_id=room_id,
                    capacity=cap,
                    equipment=equipment,
                    open_slots=open_slots,
                )
            )

        max_room_cap = max(r.capacity for r in rooms)
        extra_rng = random.Random(seed * 1009 + 7) if extra_allowed_slots > 0 else None
        sessions: list[Session] = []
        for i in range(cfg.num_sessions):
            session_id = f"S{i + 1}"
            group = groups[i % len(groups)] if i < len(groups) else rng.choice(groups)
            raw_size = int(rng.randint(20, max_room_cap) / cfg.capacity_tightness)
            size = max(15, min(max_room_cap, raw_size))
            req_k = rng.randint(0, cfg.max_req_equipment)
            req_eq = tuple(sorted(rng.sample(EQUIPMENT_POOL, k=req_k)))
            allow_k = rng.randint(cfg.min_allowed_slots, min(cfg.max_allowed_slots, len(slots)))
            if gen_ver == "v1":
                allowed_slots = tuple(s for s in slots if s in set(rng.sample(slots, k=allow_k)))
            else:
                chosen_allow = set(rng.sample(slots, k=allow_k))
                if extra_rng is not None and extra_allowed_slots > 0 and len(chosen_allow) < len(slots):
                    remaining = [s for s in slots if s not in chosen_allow]
                    add_k = min(extra_allowed_slots, len(remaining))
                    chosen_allow.update(extra_rng.sample(remaining, k=add_k))
                allowed_slots = tuple(s for s in slots if s in chosen_allow)
            sessions.append(
                Session(
                    session_id=session_id,
                    group=group,
                    size=size,
                    required_equipment=req_eq,
                    allowed_slots=allowed_slots,
                )
            )

        resolved_id = task_id or f"{difficulty}_{seed}"
        self.current_task = Task(
            task_id=resolved_id,
            seed=seed,
            difficulty=difficulty,
            slots=slots,
            sessions=tuple(sessions),
            rooms=tuple(rooms),
        )
        return self.current_task

    def step(self, action: str | dict[str, Any]) -> tuple[None, VerifyResult, bool, dict[str, Any]]:
        """Evaluate a complete schedule in one step and terminate the episode."""
        if self.current_task is None:
            raise RuntimeError("Environment must be reset(seed) before calling step().")
        result = verify_schedule(self.current_task, action)
        info = {
            "task_id": self.current_task.task_id,
            "seed": self.current_task.seed,
            "difficulty": self.current_task.difficulty,
            "error_code": result.error_code,
        }
        return None, result, True, info

    def verify(self, action: str | dict[str, Any]) -> VerifyResult:
        """Verify an action against the current task."""
        if self.current_task is None:
            raise RuntimeError("Environment must be reset(seed) before calling verify().")
        return verify_schedule(self.current_task, action)

    @staticmethod
    def format_prompt(task: Task) -> str:
        """Build the model prompt with full rules and exact JSON output schema.

        Does NOT include any reference solution.
        """
        task_payload = {
            "task_id": task.task_id,
            "slots": list(task.slots),
            "sessions": [s.to_dict() for s in task.sessions],
            "rooms": [r.to_dict() for r in task.rooms],
        }
        return (
            "You are a classroom scheduling assistant. Assign every session to exactly one room and one time slot.\n\n"
            "HARD CONSTRAINTS (all must be satisfied):\n"
            "1. Every session in `sessions` must appear exactly once in `schedule` (no missing, duplicate, or unknown session_id).\n"
            "2. Each `room_id` must exist in `rooms`.\n"
            "3. Each `slot` must be in BOTH the session's `allowed_slots` AND the chosen room's `open_slots`.\n"
            "4. Room capacity must be >= session `size`.\n"
            "5. Room `equipment` must contain ALL items in the session's `required_equipment`.\n"
            "6. No room conflict: two different sessions cannot share the same `(room_id, slot)`.\n"
            "7. No group conflict: two sessions with the same `group` cannot be scheduled in the same `slot` (even in different rooms).\n\n"
            "OUTPUT FORMAT:\n"
            "Return ONLY valid JSON matching this exact schema (no duplicate keys):\n"
            '{\n  "schedule": [\n    {"session_id": "S1", "room_id": "R101", "slot": "Mon_AM"}\n  ]\n}\n\n'
            "PROBLEM INPUT:\n"
            f"{json.dumps(task_payload, indent=2, ensure_ascii=False)}\n"
        )

    @staticmethod
    def format_prompt_v2(task: Task) -> str:
        """Prompt variant v2: adds explicit per-session feasibility & conflict checklist."""
        base = ClassroomSchedulingEnv.format_prompt(task)
        checklist = (
            "\nVERIFICATION CHECKLIST BEFORE ANSWERING:\n"
            "- For every session, first filter rooms where `room.capacity >= session.size` AND "
            "`session.required_equipment` is a subset of `room.equipment`.\n"
            "- Next, only pick a `slot` present in BOTH `session.allowed_slots` AND `room.open_slots`.\n"
            "- Finally, double-check that no two sessions share the same `(room_id, slot)` or `(group, slot)`.\n"
            "Output ONLY the JSON object.\n"
        )
        return base.replace("\nPROBLEM INPUT:\n", f"{checklist}\nPROBLEM INPUT:\n")
