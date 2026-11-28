from timeline import build_timeline_plan, build_transition_plan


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



def test_crossfade_offsets_and_total_duration_are_consistent():
    result = build_transition_plan([5, 4, 6], 0.5)
    assert result["duration"] == 0.5
    assert result["offsets"] == [4.5, 8.0]
    assert result["total_duration"] == 13.5


def test_crossfade_is_clamped_to_half_the_shortest_segment():
    result = build_transition_plan([0.4, 3], 1.0)
    assert result["duration"] == 0.2
    assert result["offsets"] == [0.2]
    assert result["total_duration"] == 3.2


def test_crossfade_rejects_invalid_durations():
    for durations in ([], [0, 2], [float("nan"), 1]):
        try:
            build_transition_plan(durations, 0.5)
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid segment durations must be rejected")


def test_crossfade_can_be_disabled():
    result = build_transition_plan([2, 3], 0)
    assert result["duration"] == 0
    assert result["offsets"] == []
    assert result["total_duration"] == 5
