"""Independent backtracking CSP solver for classroom scheduling tasks."""

from __future__ import annotations

from .models import Room, Session, Task


def _domain_for_session(session: Session, rooms: tuple[Room, ...]) -> list[tuple[str, str]]:
    """Compute all individually feasible (room_id, slot) pairs for a session."""
    req_eq = set(session.required_equipment)
    allowed = set(session.allowed_slots)
    candidates: list[tuple[str, str]] = []
    for room in rooms:
        if room.capacity < session.size:
            continue
        if not req_eq.issubset(room.equipment):
            continue
        for slot in room.open_slots:
            if slot in allowed:
                candidates.append((room.room_id, slot))
    return candidates


def solve_task(task: Task, max_steps: int = 200_000) -> tuple[list[dict[str, str]] | None, str]:
    """Solve a Task using independent backtracking with MRV ordering.

    Returns (solution_list_or_None, status_reason).
    Keep reference solutions out of model prompts!
    """
    domains: dict[str, list[tuple[str, str]]] = {}
    for session in task.sessions:
        dom = _domain_for_session(session, task.rooms)
        if not dom:
            return None, f"UNSAT_EMPTY_DOMAIN:{session.session_id}"
        domains[session.session_id] = dom

    # Order variables by Minimum Remaining Values (MRV) statically first,
    # and dynamically pick the unassigned session with fewest valid choices.
    sessions_by_id = {s.session_id: s for s in task.sessions}
    unassigned = set(sessions_by_id.keys())
    used_room_slots: set[tuple[str, str]] = set()
    used_group_slots: set[tuple[str, str]] = set()
    assignment: dict[str, tuple[str, str]] = {}
    steps = 0
    timed_out = False

    def backtrack() -> bool:
        nonlocal steps, timed_out
        if not unassigned:
            return True
        if steps >= max_steps:
            timed_out = True
            return False

        # MRV: pick unassigned session with fewest currently compatible (room, slot) pairs
        best_sid: str | None = None
        best_choices: list[tuple[str, str]] | None = None
        for sid in sorted(unassigned):
            grp = sessions_by_id[sid].group
            valid = [
                (rid, sl)
                for (rid, sl) in domains[sid]
                if (rid, sl) not in used_room_slots and (grp, sl) not in used_group_slots
            ]
            if not valid:
                return False
            if best_choices is None or len(valid) < len(best_choices):
                best_sid = sid
                best_choices = valid
                if len(best_choices) == 1:
                    break

        assert best_sid is not None and best_choices is not None
        grp = sessions_by_id[best_sid].group
        unassigned.remove(best_sid)
        for rid, sl in best_choices:
            steps += 1
            if steps > max_steps:
                timed_out = True
                break
            assignment[best_sid] = (rid, sl)
            used_room_slots.add((rid, sl))
            used_group_slots.add((grp, sl))
            if backtrack():
                return True
            used_room_slots.remove((rid, sl))
            used_group_slots.remove((grp, sl))
            del assignment[best_sid]
        unassigned.add(best_sid)
        return False

    if backtrack():
        solution = [
            {"session_id": sid, "room_id": rid, "slot": sl}
            for sid, (rid, sl) in sorted(assignment.items())
        ]
        return solution, "SOLVED"

    if timed_out:
        return None, "SOLVER_STEP_LIMIT"
    return None, "UNSAT_BACKTRACK"


def count_solutions(task: Task, cap: int = 10_000) -> tuple[int, bool]:
    """Count feasible solutions via exhaustive backtracking over individually valid (room, slot) pairs.

    Returns (count, capped) where `capped` is True if `cap` was reached.
    """
    domains: dict[str, list[tuple[str, str]]] = {}
    for session in task.sessions:
        dom = _domain_for_session(session, task.rooms)
        if not dom:
            return 0, False
        domains[session.session_id] = dom

    ordered = sorted(task.sessions, key=lambda s: len(domains[s.session_id]))
    used_room_slots: set[tuple[str, str]] = set()
    used_group_slots: set[tuple[str, str]] = set()
    count = 0
    capped = False

    def dfs(idx: int) -> None:
        nonlocal count, capped
        if capped:
            return
        if idx == len(ordered):
            count += 1
            if count >= cap:
                capped = True
            return
        sess = ordered[idx]
        for rid, sl in domains[sess.session_id]:
            if (rid, sl) in used_room_slots or (sess.group, sl) in used_group_slots:
                continue
            used_room_slots.add((rid, sl))
            used_group_slots.add((sess.group, sl))
            dfs(idx + 1)
            used_room_slots.remove((rid, sl))
            used_group_slots.remove((sess.group, sl))
            if capped:
                return

    dfs(0)
    return count, capped
