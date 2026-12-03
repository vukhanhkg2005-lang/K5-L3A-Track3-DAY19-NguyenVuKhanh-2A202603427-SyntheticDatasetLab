"""Data models for the Classroom Scheduling Environment."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Session:
    """A single-slot class session to be scheduled."""

    session_id: str
    group: str
    size: int
    required_equipment: tuple[str, ...]
    allowed_slots: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "group": self.group,
            "size": self.size,
            "required_equipment": list(self.required_equipment),
            "allowed_slots": list(self.allowed_slots),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Session:
        return cls(
            session_id=str(data["session_id"]),
            group=str(data["group"]),
            size=int(data["size"]),
            required_equipment=tuple(data["required_equipment"]),
            allowed_slots=tuple(data["allowed_slots"]),
        )


@dataclass(frozen=True)
class Room:
    """A classroom with capacity, available equipment, and open time slots."""

    room_id: str
    capacity: int
    equipment: tuple[str, ...]
    open_slots: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "room_id": self.room_id,
            "capacity": self.capacity,
            "equipment": list(self.equipment),
            "open_slots": list(self.open_slots),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Room:
        return cls(
            room_id=str(data["room_id"]),
            capacity=int(data["capacity"]),
            equipment=tuple(data["equipment"]),
            open_slots=tuple(data["open_slots"]),
        )


@dataclass(frozen=True)
class Task:
    """A complete classroom scheduling problem instance."""

    task_id: str
    seed: int
    difficulty: str
    slots: tuple[str, ...]
    sessions: tuple[Session, ...]
    rooms: tuple[Room, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "seed": self.seed,
            "difficulty": self.difficulty,
            "slots": list(self.slots),
            "sessions": [s.to_dict() for s in self.sessions],
            "rooms": [r.to_dict() for r in self.rooms],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Task:
        return cls(
            task_id=str(data["task_id"]),
            seed=int(data["seed"]),
            difficulty=str(data["difficulty"]),
            slots=tuple(data["slots"]),
            sessions=tuple(Session.from_dict(s) for s in data["sessions"]),
            rooms=tuple(Room.from_dict(r) for r in data["rooms"]),
        )


@dataclass(frozen=True)
class VerifyResult:
    """Deterministic result from the classroom scheduling verifier."""

    passed: bool
    error_code: str
    details: str
    canonical_schedule: tuple[dict[str, str], ...] = field(default_factory=tuple)

    @property
    def status(self) -> str:
        return "PASS" if self.passed else "FAIL"

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "passed": self.passed,
            "error_code": self.error_code,
            "details": self.details,
            "canonical_schedule": list(self.canonical_schedule),
        }
