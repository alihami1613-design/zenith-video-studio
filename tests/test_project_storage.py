import json
from pathlib import Path

import pytest

from project_storage import (
    MAX_PROJECT_FILE_BYTES,
    load_projects,
    project_path,
    save_project,
    validate_project_id,
)


def test_project_identifier_accepts_generated_ascii_and_unicode_ids():
    assert validate_project_id("20261129-120000-my-project")
    assert validate_project_id("20261129-120000-پروژه-من")


@pytest.mark.parametrize("project_id", ["", ".", "..", "../escape", "a/b", r"a\\b", "bad id", None])
def test_project_identifier_rejects_traversal_and_unsupported_values(project_id):
    with pytest.raises(ValueError):
        validate_project_id(project_id)


def test_project_path_stays_inside_data_directory(tmp_path):
    with pytest.raises(ValueError):
        project_path(tmp_path, "../outside")
    assert project_path(tmp_path, "safe-project") == tmp_path / "safe-project.json"


def test_save_project_is_atomic_and_loads_back_unicode_data(tmp_path):
    project = {"id": "project-1", "title": "مستند آزمایشی", "notes": {"script": "سلام"}}
    saved = save_project(tmp_path, project)
    assert saved == tmp_path / "project-1.json"
    assert load_projects(tmp_path) == [project]
    assert list(tmp_path.glob("*.tmp")) == []


def test_load_projects_skips_corrupt_mismatched_and_oversized_files(tmp_path):
    (tmp_path / "broken.json").write_text("{", encoding="utf-8")
    (tmp_path / "mismatch.json").write_text('{"id":"other"}', encoding="utf-8")
    (tmp_path / "large.json").write_text("x" * (MAX_PROJECT_FILE_BYTES + 1), encoding="utf-8")
    valid = {"id": "valid", "title": "Valid"}
    save_project(tmp_path, valid)
    assert load_projects(tmp_path) == [valid]


def test_save_project_rejects_oversized_json_without_temp_file(tmp_path):
    project = {"id": "too-large", "notes": "x" * MAX_PROJECT_FILE_BYTES}
    with pytest.raises(ValueError, match="5 MiB"):
        save_project(tmp_path, project)
    assert not (tmp_path / "too-large.json").exists()
    assert list(tmp_path.glob("*.tmp")) == []


def test_load_projects_normalizes_malformed_workflow_fields(tmp_path):
    malformed = {
        "id": "malformed",
        "notes": ["unexpected"],
        "approved": {"idea": "yes", "research": True, "unknown": True},
        "stage_status": {"idea": 7, "script": "Approved", "unknown": "x"},
    }
    (tmp_path / "malformed.json").write_text(json.dumps(malformed), encoding="utf-8")
    loaded = load_projects(tmp_path)
    stages = ("idea", "research", "script", "storyboard", "assets", "edit", "export")
    assert loaded[0]["id"] == "malformed"
    assert loaded[0]["notes"] == {}
    # An invalid first-stage approval must revoke every later approval.
    assert loaded[0]["approved"] == {stage: False for stage in stages}
    assert loaded[0]["stage_status"] == {stage: "Needs review" for stage in stages}


def test_load_projects_preserves_valid_workflow_fields(tmp_path):
    project = {
        "id": "valid-workflow",
        "notes": {"idea": "note", "unknown": "discard"},
        "approved": {"idea": True, "unknown": True},
        "stage_status": {"idea": "Approved", "unknown": "ignored"},
    }
    (tmp_path / "valid-workflow.json").write_text(json.dumps(project), encoding="utf-8")
    loaded = load_projects(tmp_path)
    assert loaded[0]["notes"] == {"idea": "note"}
    stages = ("idea", "research", "script", "storyboard", "assets", "edit", "export")
    assert loaded[0]["approved"] == {
        stage: (stage == "idea") for stage in stages
    }
    assert loaded[0]["stage_status"] == {
        stage: ("Approved" if stage == "idea" else "Needs review")
        for stage in stages
    }


def test_load_projects_rejects_skipped_approval_stages(tmp_path):
    project = {
        "id": "skipped-approval",
        "approved": {"idea": True, "research": False, "script": True, "export": True},
        "stage_status": {"idea": "Approved", "research": "Needs review", "script": "Approved", "export": "Approved"},
    }
    (tmp_path / "skipped-approval.json").write_text(json.dumps(project), encoding="utf-8")
    loaded = load_projects(tmp_path)
    approvals = loaded[0]["approved"]
    assert approvals["idea"] is True
    assert approvals["research"] is False
    assert approvals["script"] is False
    assert approvals["export"] is False
    assert loaded[0]["stage_status"]["script"] == "Needs review"
    assert loaded[0]["stage_status"]["export"] == "Needs review"
