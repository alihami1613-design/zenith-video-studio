"""Pure workflow helpers shared by the ZENITH Video Studio UI and tests."""
from __future__ import annotations

STAGE_KEYS = ("idea", "research", "script", "storyboard", "assets", "edit", "export")

def stage_is_unlocked(approved: dict, index: int) -> bool:
    if index < 0 or index >= len(STAGE_KEYS):
        raise IndexError("Stage index out of range")
    return index == 0 or all(bool(approved.get(k, False)) for k in STAGE_KEYS[:index])

def approve_stage(project: dict, key: str) -> None:
    if key not in STAGE_KEYS:
        raise KeyError(key)
    index = STAGE_KEYS.index(key)
    if not stage_is_unlocked(project.get("approved", {}), index):
        raise ValueError("Earlier stages must be approved first.")
    project.setdefault("approved", {})[key] = True
    project.setdefault("stage_status", {})[key] = "Approved"

def revoke_stage(project: dict, key: str) -> list[str]:
    if key not in STAGE_KEYS:
        raise KeyError(key)
    index = STAGE_KEYS.index(key)
    invalidated = list(STAGE_KEYS[index:])
    approved = project.setdefault("approved", {})
    statuses = project.setdefault("stage_status", {})
    for stage in invalidated:
        approved[stage] = False
        statuses[stage] = "Needs review"
    return invalidated

def completion_count(project: dict) -> int:
    return sum(bool(project.get("approved", {}).get(k, False)) for k in STAGE_KEYS)
