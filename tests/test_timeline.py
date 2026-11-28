from timeline import build_timeline_plan


def test_timeline_orders_clips_by_start_and_inserts_gaps():
    clips = [
        {"name": "second.mp4", "start": 8, "trim_in": 1, "trim_out": 4},
        {"name": "first.mp4", "start": 0, "trim_in": 0, "trim_out": 5},
    ]
    plan = build_timeline_plan(clips)
    assert [item["kind"] for item in plan] == ["clip", "gap", "clip"]
    assert plan[0]["name"] == "first.mp4"
    assert plan[1]["duration"] == 3
    assert plan[2]["name"] == "second.mp4"
    assert plan[2]["clip_index"] == 0


def test_timeline_rejects_overlapping_clips():
    clips = [
        {"name": "one.mp4", "start": 0, "trim_in": 0, "trim_out": 5},
        {"name": "two.mp4", "start": 4, "trim_in": 0, "trim_out": 3},
    ]
    try:
        build_timeline_plan(clips)
    except ValueError as exc:
        assert "overlaps" in str(exc)
    else:
        raise AssertionError("Overlapping clips must not silently render sequentially")


def test_timeline_rejects_invalid_trim_range():
    clips = [{"name": "bad.mp4", "start": 0, "trim_in": 4, "trim_out": 4}]
    try:
        build_timeline_plan(clips)
    except ValueError:
        pass
    else:
        raise AssertionError("Zero-length trim must be rejected")


def test_timeline_rejects_non_finite_times():
    clips = [{"name": "bad.mp4", "start": float("nan"), "trim_in": 0, "trim_out": 3}]
    try:
        build_timeline_plan(clips)
    except ValueError as exc:
        assert "finite" in str(exc)
    else:
        raise AssertionError("Non-finite timeline values must be rejected")
