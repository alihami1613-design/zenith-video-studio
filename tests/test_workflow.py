from workflow import STAGE_KEYS, approve_stage, revoke_stage, stage_is_unlocked, completion_count

def fresh():
    return {"approved": {k: False for k in STAGE_KEYS}, "stage_status": {}}

def test_only_first_stage_unlocked_at_start():
    p=fresh()
    assert stage_is_unlocked(p["approved"],0)
    assert not stage_is_unlocked(p["approved"],1)

def test_sequential_approval_unlocks_next():
    p=fresh()
    approve_stage(p,"idea")
    assert p["approved"]["idea"]
    assert stage_is_unlocked(p["approved"],1)
    assert not stage_is_unlocked(p["approved"],2)

def test_reject_skipping_ahead():
    p=fresh()
    try:
        approve_stage(p,"script")
    except ValueError:
        pass
    else:
        raise AssertionError("Skipped stage was accepted")

def test_revoke_cascades_downstream():
    p=fresh()
    for k in STAGE_KEYS:
        approve_stage(p,k)
    assert completion_count(p)==len(STAGE_KEYS)
    invalidated=revoke_stage(p,"script")
    assert invalidated==list(STAGE_KEYS[2:])
    assert p["approved"]["idea"] and p["approved"]["research"]
    assert not any(p["approved"][k] for k in STAGE_KEYS[2:])
    assert completion_count(p)==2

def test_invalid_index_and_stage():
    try: stage_is_unlocked({},99)
    except IndexError: pass
    else: raise AssertionError("Invalid index did not fail")
    try: approve_stage(fresh(),"unknown")
    except KeyError: pass
    else: raise AssertionError("Unknown stage did not fail")

def test_dashboard_has_bilingual_switch():
    from pathlib import Path
    app=Path("app.py").read_text(encoding="utf-8")
    assert '"fa"' in app and '"en"' in app
    assert "stage_is_unlocked" in app
