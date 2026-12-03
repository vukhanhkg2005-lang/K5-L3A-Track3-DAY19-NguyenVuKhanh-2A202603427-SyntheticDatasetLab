"""Deterministic verifier for the Classroom Scheduling Environment."""

from __future__ import annotations

import json
import re
from typing import Any

from .models import Task, VerifyResult


class DuplicateKeyError(ValueError):
    """Raised when a JSON object contains duplicate keys."""


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    obj: dict[str, Any] = {}
    for key, value in pairs:
        if key in obj:
            raise DuplicateKeyError(f"Duplicate JSON key detected: {key!r}")
        obj[key] = value
    return obj


_FENCE_JSON_RE = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.IGNORECASE | re.DOTALL)


def extract_json_text(raw_text: str) -> str:
    """Extract JSON text from raw model output using a deterministic rule.

    Extraction order:
    1. First fenced code block (```json ... ``` or ``` ... ```), if present.
    2. Trimmed raw text if it starts with '{' or '['.
    3. Substring from the first '{' to the last '}', if both exist.
    4. Otherwise, return trimmed raw text (which will fail JSON parsing).
    """
    stripped = raw_text.strip()
    if not stripped:
        return ""

    fence_match = _FENCE_JSON_RE.search(stripped)
    if fence_match:
        return fence_match.group(1).strip()

    if stripped.startswith("{") or stripped.startswith("["):
        return stripped

    first_brace = stripped.find("{")
    last_brace = stripped.rfind("}")
    if first_brace != -1 and last_brace != -1 and last_brace > first_brace:
        return stripped[first_brace : last_brace + 1]

    return stripped


def parse_schedule_payload(raw_or_obj: str | dict[str, Any]) -> tuple[dict[str, Any] | None, str | None, str | None]:
    """Parse raw string or dict into a validated JSON object without duplicate keys.

    Returns (payload_dict, error_code, error_details).
    """
    if isinstance(raw_or_obj, dict):
        return raw_or_obj, None, None

    if not isinstance(raw_or_obj, str):
        return None, "INVALID_TYPE", f"Expected str or dict, got {type(raw_or_obj).__name__}"

    if not raw_or_obj.strip():
        return None, "EMPTY_RESPONSE", "Response text is empty."

    json_text = extract_json_text(raw_or_obj)
    if not json_text:
        return None, "EMPTY_RESPONSE", "Extracted JSON text is empty."

    try:
        parsed = json.loads(json_text, object_pairs_hook=_reject_duplicate_keys)
    except DuplicateKeyError as exc:
        return None, "DUPLICATE_JSON_KEY", str(exc)
    except json.JSONDecodeError as exc:
        return None, "INVALID_JSON", f"JSON decode error at line {exc.lineno}, col {exc.colno}: {exc.msg}"

    if not isinstance(parsed, dict):
        return None, "INVALID_SCHEMA", f"Top-level JSON must be an object, got {type(parsed).__name__}."

    return parsed, None, None


def verify_schedule(task: Task, raw_or_obj: str | dict[str, Any]) -> VerifyResult:
    """Deterministically verify a candidate schedule against a Task.

    Checks schema, types, exact session coverage, room existence, allowed slots,
    room open slots, capacity, required equipment, room conflicts, and group conflicts.
    """
    payload, err_code, err_details = parse_schedule_payload(raw_or_obj)
    if payload is None:
        return VerifyResult(passed=False, error_code=err_code or "INVALID_JSON", details=err_details or "")

    if "schedule" not in payload:
        return VerifyResult(
            passed=False,
            error_code="MISSING_SCHEDULE_KEY",
            details="Top-level JSON object must contain a 'schedule' list.",
        )

    entries = payload["schedule"]
    if not isinstance(entries, list):
        return VerifyResult(
            passed=False,
            error_code="INVALID_SCHEMA",
            details=f"'schedule' must be a list, got {type(entries).__name__}.",
        )

    sessions_by_id = {s.session_id: s for s in task.sessions}
    rooms_by_id = {r.room_id: r for r in task.rooms}

    seen_sessions: set[str] = set()
    used_room_slots: dict[tuple[str, str], str] = {}
    used_group_slots: dict[tuple[str, str], str] = {}
    normalized: list[dict[str, str]] = []

    for idx, item in enumerate(entries):
        if not isinstance(item, dict):
            return VerifyResult(
                passed=False,
                error_code="INVALID_ENTRY_TYPE",
                details=f"Entry at index {idx} must be an object, got {type(item).__name__}.",
            )

        for req_key in ("session_id", "room_id", "slot"):
            if req_key not in item:
                return VerifyResult(
                    passed=False,
                    error_code="MISSING_FIELD",
                    details=f"Entry at index {idx} is missing required field '{req_key}'.",
                )
            val = item[req_key]
            if not isinstance(val, str) or not val.strip():
                return VerifyResult(
                    passed=False,
                    error_code="INVALID_FIELD_TYPE",
                    details=f"Entry at index {idx} field '{req_key}' must be a non-empty string, got {val!r}.",
                )

        sid = item["session_id"]
        rid = item["room_id"]
        slot = item["slot"]

        if sid not in sessions_by_id:
            return VerifyResult(
                passed=False,
                error_code="UNKNOWN_SESSION",
                details=f"Entry at index {idx} references unknown session_id '{sid}'.",
            )

        if sid in seen_sessions:
            return VerifyResult(
                passed=False,
                error_code="DUPLICATE_SESSION",
                details=f"Session '{sid}' appears more than once in schedule.",
            )
        seen_sessions.add(sid)

        if rid not in rooms_by_id:
            return VerifyResult(
                passed=False,
                error_code="UNKNOWN_ROOM",
                details=f"Session '{sid}' references unknown room_id '{rid}'.",
            )

        session = sessions_by_id[sid]
        room = rooms_by_id[rid]

        if slot not in session.allowed_slots:
            return VerifyResult(
                passed=False,
                error_code="SLOT_NOT_ALLOWED",
                details=(
                    f"Session '{sid}' assigned to slot '{slot}', which is not in "
                    f"allowed_slots {list(session.allowed_slots)}."
                ),
            )

        if slot not in room.open_slots:
            return VerifyResult(
                passed=False,
                error_code="ROOM_CLOSED",
                details=(
                    f"Room '{rid}' is not open in slot '{slot}' "
                    f"(open_slots={list(room.open_slots)})."
                ),
            )

        if room.capacity < session.size:
            return VerifyResult(
                passed=False,
                error_code="CAPACITY_EXCEEDED",
                details=(
                    f"Session '{sid}' has size {session.size}, exceeding room '{rid}' "
                    f"capacity {room.capacity}."
                ),
            )

        missing_eq = sorted(set(session.required_equipment) - set(room.equipment))
        if missing_eq:
            return VerifyResult(
                passed=False,
                error_code="MISSING_EQUIPMENT",
                details=(
                    f"Room '{rid}' lacks required equipment {missing_eq} for session '{sid}'."
                ),
            )

        room_slot_key = (rid, slot)
        if room_slot_key in used_room_slots:
            other_sid = used_room_slots[room_slot_key]
            return VerifyResult(
                passed=False,
                error_code="ROOM_CONFLICT",
                details=(
                    f"Room '{rid}' in slot '{slot}' is double-booked by "
                    f"'{other_sid}' and '{sid}'."
                ),
            )
        used_room_slots[room_slot_key] = sid

        group_slot_key = (session.group, slot)
        if group_slot_key in used_group_slots:
            other_sid = used_group_slots[group_slot_key]
            return VerifyResult(
                passed=False,
                error_code="GROUP_CONFLICT",
                details=(
                    f"Student group '{session.group}' has two sessions in slot '{slot}': "
                    f"'{other_sid}' and '{sid}'."
                ),
            )
        used_group_slots[group_slot_key] = sid

        normalized.append({"session_id": sid, "room_id": rid, "slot": slot})

    missing_sessions = sorted(set(sessions_by_id.keys()) - seen_sessions)
    if missing_sessions:
        return VerifyResult(
            passed=False,
            error_code="MISSING_SESSION",
            details=f"Schedule is missing session(s): {missing_sessions}.",
        )

    canonical = tuple(sorted(normalized, key=lambda x: x["session_id"]))
    return VerifyResult(
        passed=True,
        error_code="OK",
        details=f"Valid schedule for all {len(canonical)} session(s).",
        canonical_schedule=canonical,
    )


def analyze_all_violations(task: Task, raw_or_obj: str | dict[str, Any]) -> tuple[bool, set[str], list[str]]:
    """Collect all distinct violation codes present in a response (at most once per code).

    Returns (is_structural_error, violation_codes_set, detail_messages).
    Order-invariant across schedule rows for semantic checks.
    """
    payload, err_code, err_details = parse_schedule_payload(raw_or_obj)
    if payload is None:
        return True, {err_code or "INVALID_JSON"}, [err_details or ""]

    if "schedule" not in payload or not isinstance(payload["schedule"], list):
        return True, {"INVALID_SCHEMA"}, ["Missing or non-list 'schedule' field."]

    entries = payload["schedule"]
    sessions_by_id = {s.session_id: s for s in task.sessions}
    rooms_by_id = {r.room_id: r for r in task.rooms}

    for idx, item in enumerate(entries):
        if not isinstance(item, dict):
            return True, {"INVALID_ENTRY_TYPE"}, [f"Entry {idx} is not an object."]
        for req_key in ("session_id", "room_id", "slot"):
            if req_key not in item:
                return True, {"MISSING_FIELD"}, [f"Entry {idx} missing {req_key}."]
            val = item[req_key]
            if not isinstance(val, str) or not val.strip():
                return True, {"INVALID_FIELD_TYPE"}, [f"Entry {idx} invalid {req_key}={val!r}."]

    violations: set[str] = set()
    details: list[str] = []
    seen_sessions: set[str] = set()
    room_slot_sessions: dict[tuple[str, str], list[str]] = {}
    group_slot_sessions: dict[tuple[str, str], list[str]] = {}

    for item in entries:
        sid = item["session_id"]
        rid = item["room_id"]
        slot = item["slot"]

        if sid not in sessions_by_id:
            violations.add("UNKNOWN_SESSION")
            details.append(f"Unknown session {sid!r}.")
            continue
        if sid in seen_sessions:
            violations.add("DUPLICATE_SESSION")
            details.append(f"Duplicate session {sid!r}.")
        seen_sessions.add(sid)

        if rid not in rooms_by_id:
            violations.add("UNKNOWN_ROOM")
            details.append(f"Unknown room {rid!r} for {sid!r}.")
            continue

        session = sessions_by_id[sid]
        room = rooms_by_id[rid]

        if slot not in session.allowed_slots:
            violations.add("SLOT_NOT_ALLOWED")
            details.append(f"{sid}: slot {slot} not in allowed_slots.")
        if slot not in room.open_slots:
            violations.add("ROOM_CLOSED")
            details.append(f"{sid}: room {rid} closed in {slot}.")
        if room.capacity < session.size:
            violations.add("CAPACITY_EXCEEDED")
            details.append(f"{sid}: size {session.size} > {rid} cap {room.capacity}.")
        missing_eq = sorted(set(session.required_equipment) - set(room.equipment))
        if missing_eq:
            violations.add("MISSING_EQUIPMENT")
            details.append(f"{sid}: {rid} missing equipment {missing_eq}.")

        room_slot_sessions.setdefault((rid, slot), []).append(sid)
        group_slot_sessions.setdefault((session.group, slot), []).append(sid)

    for (rid, slot), sids in room_slot_sessions.items():
        if len(sids) > 1:
            violations.add("ROOM_CONFLICT")
            details.append(f"Room {rid} in {slot} shared by {sorted(sids)}.")

    for (grp, slot), sids in group_slot_sessions.items():
        if len(sids) > 1:
            violations.add("GROUP_CONFLICT")
            details.append(f"Group {grp} in {slot} shared by {sorted(sids)}.")

    missing = sorted(set(sessions_by_id.keys()) - seen_sessions)
    if missing:
        violations.add("MISSING_SESSION")
        details.append(f"Missing sessions: {missing}.")

    return False, violations, details
