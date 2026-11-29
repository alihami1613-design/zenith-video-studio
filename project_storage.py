"""Validated, atomic storage helpers for local ZENITH project JSON files."""
import json
import re
import uuid
from pathlib import Path

MAX_PROJECT_FILE_BYTES = 5 * 1024 * 1024
PROJECT_ID_PATTERN = re.compile(r"[\w-]{1,100}", flags=re.UNICODE)


def validate_project_id(project_id):
    """Reject path separators, traversal, and unsupported project identifiers."""
    if not isinstance(project_id, str) or not PROJECT_ID_PATTERN.fullmatch(project_id):
        raise ValueError("Invalid project identifier.")
    if project_id in {".", ".."}:
        raise ValueError("Invalid project identifier.")
    return project_id


def project_path(data_dir, project_id):
    """Build a project path only from a validated identifier."""
    return Path(data_dir) / (validate_project_id(project_id) + ".json")


def load_projects(data_dir):
    """Load valid, bounded project JSON files; ignore corrupt or mismatched entries."""
    directory = Path(data_dir)
    if not directory.exists():
        return []
    projects = []
    def modified_time(path):
        try:
            return path.stat().st_mtime
        except OSError:
            return 0

    for path in sorted(directory.glob("*.json"), key=modified_time, reverse=True):
        try:
            if not path.is_file() or path.stat().st_size > MAX_PROJECT_FILE_BYTES:
                continue
            project = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(project, dict):
                continue
            project_id = validate_project_id(project.get("id"))
            if path.stem != project_id:
                continue
            # Keep malformed optional workflow fields from crashing the UI.
            stage_keys = ("idea", "research", "script", "storyboard", "assets", "edit", "export")
            for field in ("notes", "approved", "stage_status"):
                if field in project and not isinstance(project[field], dict):
                    project[field] = {}
            if isinstance(project.get("notes"), dict):
                project["notes"] = {k: (v if isinstance(v, str) else "") for k, v in project["notes"].items() if k in stage_keys}
            if isinstance(project.get("approved"), dict):
                # Prevent a malformed/tampered file from skipping the manual approval gate.
                raw_approved = project["approved"]
                normalized_approved = {k: (v if isinstance(v, bool) else False) for k, v in raw_approved.items() if k in stage_keys}
                previous_stages_approved = True
                for stage in stage_keys:
                    normalized_approved[stage] = normalized_approved.get(stage, False) and previous_stages_approved
                    previous_stages_approved = normalized_approved[stage]
                project["approved"] = normalized_approved
            if isinstance(project.get("stage_status"), dict):
                project["stage_status"] = {k: (v if isinstance(v, str) else "Needs review") for k, v in project["stage_status"].items() if k in stage_keys}
                if isinstance(project.get("approved"), dict):
                    for stage in stage_keys:
                        project["stage_status"][stage] = "Approved" if project["approved"].get(stage, False) else "Needs review"
            projects.append(project)
        except (OSError, UnicodeError, json.JSONDecodeError, TypeError, ValueError):
            continue
    return projects


def save_project(data_dir, project):
    """Persist a bounded JSON project via an atomic same-directory replacement."""
    if not isinstance(project, dict):
        raise ValueError("Project data must be an object.")
    destination = project_path(data_dir, project.get("id"))
    serialized = json.dumps(project, ensure_ascii=False, indent=2)
    encoded = serialized.encode("utf-8")
    if len(encoded) > MAX_PROJECT_FILE_BYTES:
        raise ValueError("Project JSON exceeds the 5 MiB storage limit.")
    directory = Path(data_dir)
    directory.mkdir(parents=True, exist_ok=True)
    temporary = directory / f".{destination.stem}.{uuid.uuid4().hex}.tmp"
    try:
        with temporary.open("x", encoding="utf-8", newline="\n") as handle:
            handle.write(serialized)
            handle.flush()
        temporary.replace(destination)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    return destination
