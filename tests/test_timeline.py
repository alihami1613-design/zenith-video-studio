from timeline import srt_to_ass_content
from timeline import build_timeline_plan, build_transition_plan

def test_ffmpeg_has_video_stream_detects_video_stream_metadata():
    from timeline import ffmpeg_has_video_stream

    assert ffmpeg_has_video_stream(
        "Input #0, mov,mp4: Duration: 00:00:10.00\n"
        "  Stream #0:0(und): Video: h264, yuv420p, 1920x1080"
    )


def test_ffmpeg_has_video_stream_rejects_audio_only_input():
    from timeline import ffmpeg_has_video_stream

    assert not ffmpeg_has_video_stream(
        "Input #0, mp3: Duration: 00:00:10.00\n"
        "  Stream #0:0: Audio: mp3, 44100 Hz, stereo"
    )


def test_ffmpeg_has_video_stream_ignores_unrelated_video_word():
    from timeline import ffmpeg_has_video_stream

    assert not ffmpeg_has_video_stream("Video: h264 is mentioned in an error summary")


def test_ffmpeg_has_video_stream_handles_empty_diagnostics():
    from timeline import ffmpeg_has_video_stream

    assert not ffmpeg_has_video_stream("")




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
    assert result["total_duration"] == 14.0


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



def test_audio_track_validation_accepts_independent_timing_and_fades():
    from timeline import validate_audio_tracks
    result = validate_audio_tracks([
        {"index": 2, "gain": 0.6, "start": 3, "end": 9, "fade_in": 1, "fade_out": 2}
    ], 12)
    assert result == [{
        "gain": 0.6, "start": 3, "end": 9, "fade_in": 1,
        "fade_out": 2, "pan": 0.0, "duck_strength": 100.0,
        "bus": "music", "bus_gain": 1.0, "index": 2
    }]


def test_audio_track_validation_clamps_end_and_fades_to_timeline():
    from timeline import validate_audio_tracks
    result = validate_audio_tracks([
        {"index": 0, "gain": 1, "start": 8, "end": 0, "fade_in": 5, "fade_out": 5}
    ], 10)
    assert result[0]["end"] == 10
    assert result[0]["fade_in"] == 2
    assert result[0]["fade_out"] == 2


def test_audio_track_validation_rejects_invalid_values():
    from timeline import validate_audio_tracks
    invalid_tracks = [
        {"index": 0, "gain": 2.1},
        {"index": 0, "start": -1},
        {"index": 0, "start": 5, "end": 4},
        {"index": 0, "fade_in": -0.1},
        {"index": 0, "gain": float("nan")},
        {"index": 0, "start": 10},
    ]
    for track in invalid_tracks:
        try:
            validate_audio_tracks([track], 10)
        except ValueError:
            pass
        else:
            raise AssertionError(f"Invalid audio track was accepted: {track}")


def test_audio_track_validation_rejects_invalid_timeline_duration():
    from timeline import validate_audio_tracks
    for duration in (0, -1, float("inf")):
        try:
            validate_audio_tracks([], duration)
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid timeline duration must be rejected")



def test_visual_track_validation_accepts_independent_overlay_settings():
    from timeline import validate_visual_tracks
    result = validate_visual_tracks([
        {"index": 1, "start": 2, "end": 8, "scale": 40, "opacity": 70, "fade": 2, "position": "center"}
    ], 10)
    assert result == [{
        "start": 2, "end": 8, "scale": 40, "opacity": 70,
        "fade": 2, "index": 1, "position": "center"
    }]


def test_visual_track_validation_clamps_end_and_fade():
    from timeline import validate_visual_tracks
    result = validate_visual_tracks([
        {"index": 0, "start": 8, "end": 0, "fade": 4}
    ], 10)
    assert result[0]["end"] == 10
    assert result[0]["fade"] == 1


def test_visual_track_validation_rejects_bad_settings():
    from timeline import validate_visual_tracks
    invalid = [
        {"index": 0, "start": -1},
        {"index": 0, "start": 10},
        {"index": 0, "start": 3, "end": 2},
        {"index": 0, "scale": 90},
        {"index": 0, "opacity": 0},
        {"index": 0, "fade": -1},
        {"index": 0, "position": "outside"},
        {"index": 0, "start": float("nan")},
    ]
    for track in invalid:
        try:
            validate_visual_tracks([track], 10)
        except ValueError:
            pass
        else:
            raise AssertionError(f"Invalid visual track was accepted: {track}")



def test_split_clip_at_playhead_preserves_source_and_exact_trim_ranges():
    from timeline import split_clip_at_playhead

    source = object()
    original = {"id": "clip-1", "name": "scene.mp4", "source": source,
                "start": 10.0, "trim_in": 2.0, "trim_out": 12.0, "duration": 10.0}
    left, right = split_clip_at_playhead(original, 14.5)
    assert left["start"] == 10.0
    assert left["trim_in"] == 2.0
    assert left["trim_out"] == 6.5
    assert left["duration"] == 4.5
    assert right["start"] == 14.5
    assert right["trim_in"] == 6.5
    assert right["trim_out"] == 12.0
    assert right["duration"] == 5.5
    assert left["source"] is source and right["source"] is source
    assert left["id"] == "clip-1" and right["id"] != left["id"]


def test_split_clip_rejects_playhead_outside_or_on_clip_edges():
    from timeline import split_clip_at_playhead

    clip = {"name": "scene.mp4", "start": 3, "trim_in": 1, "trim_out": 6}
    for playhead in (2, 3, 8, 9):
        try:
            split_clip_at_playhead(clip, playhead)
        except ValueError:
            pass
        else:
            raise AssertionError("A split outside the clip interior must be rejected")


def test_split_clip_rejects_non_finite_times():
    from timeline import split_clip_at_playhead

    clip = {"name": "scene.mp4", "start": 0, "trim_in": 0, "trim_out": 5}
    try:
        split_clip_at_playhead(clip, float("nan"))
    except ValueError as exc:
        assert "finite" in str(exc)
    else:
        raise AssertionError("Non-finite playhead must be rejected")


def test_visual_timing_filters_align_fades_to_timeline_start_and_end():
    from timeline import build_visual_timing_filters

    result = build_visual_timing_filters(10, 20, 2)
    assert result["setpts"] == "PTS-STARTPTS+10.000000/TB"
    assert result["alpha_filters"] == [
        "fade=t=in:st=10.000:d=2.000:alpha=1",
        "fade=t=out:st=18.000:d=2.000:alpha=1",
    ]


def test_visual_timing_filters_clamp_fade_and_reject_invalid_values():
    from timeline import build_visual_timing_filters

    result = build_visual_timing_filters(4, 6, 3)
    assert result["alpha_filters"] == [
        "fade=t=in:st=4.000:d=1.000:alpha=1",
        "fade=t=out:st=5.000:d=1.000:alpha=1",
    ]
    for values in ((-1, 2, 1), (2, 2, 1), (0, 3, float("nan"))):
        try:
            build_visual_timing_filters(*values)
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid visual timing values must be rejected")


def test_reorder_timeline_clip_preserves_gaps_and_swaps_timeline_slots():
    from timeline import reorder_timeline_clip

    clips = [
        {"name": "A", "start": 0, "trim_in": 0, "trim_out": 2},
        {"name": "B", "start": 5, "trim_in": 0, "trim_out": 3},
        {"name": "C", "start": 12, "trim_in": 0, "trim_out": 2},
    ]
    reordered = reorder_timeline_clip(clips, 1, 1)
    assert [clip["start"] for clip in reordered] == [0, 12, 5]
    assert [clip["start"] for clip in clips] == [0, 5, 12]
    assert [(item["kind"], item.get("name"), item["duration"]) for item in build_timeline_plan(reordered)] == [
        ("clip", "A", 2), ("gap", None, 3), ("clip", "C", 2),
        ("gap", None, 5), ("clip", "B", 3)
    ]


def test_reorder_timeline_clip_rejects_swap_that_would_overlap():
    from timeline import reorder_timeline_clip

    clips = [
        {"name": "short", "start": 0, "trim_in": 0, "trim_out": 2},
        {"name": "long", "start": 5, "trim_in": 0, "trim_out": 15},
    ]
    try:
        reorder_timeline_clip(clips, 0, 1)
    except ValueError as exc:
        assert "overlaps" in str(exc)
    else:
        raise AssertionError("Reordering must reject overlaps rather than silently corrupt timing.")


def test_reorder_timeline_clip_validates_direction_and_index():
    from timeline import reorder_timeline_clip

    clips = [{"name": "one", "start": 0, "trim_in": 0, "trim_out": 2}]
    for index, direction in ((0, 0), (2, 1)):
        try:
            reorder_timeline_clip(clips, index, direction)
        except (ValueError, IndexError):
            pass
        else:
            raise AssertionError("Invalid move parameters must be rejected.")



def test_parse_ffmpeg_duration_handles_hours_and_fractional_seconds():
    from timeline import parse_ffmpeg_duration

    assert parse_ffmpeg_duration("Duration: 00:01:23.45, start: 0.0") == 83.45
    assert parse_ffmpeg_duration("Duration: 01:02:03.5, bitrate: 1") == 3723.5
    assert parse_ffmpeg_duration("No duration metadata") is None


def test_validate_trim_range_returns_duration_and_rejects_invalid_ranges():
    from timeline import validate_trim_range

    assert validate_trim_range(1.25, 8.5, 10) == {
        "trim_in": 1.25, "trim_out": 8.5, "duration": 7.25
    }
    for values in ((-1, 4, 10), (4, 4, 10), (5, 4, 10), (0, 11, 10),
                   (float("nan"), 4, 10), (0, float("inf"), 10)):
        try:
            validate_trim_range(*values)
        except ValueError:
            pass
        else:
            raise AssertionError(f"Invalid trim range was accepted: {values}")


def test_adjust_clip_edit_nudges_trim_edges_and_updates_duration():
    from timeline import adjust_clip_edit
    clip = {"start": 3.0, "trim_in": 1.0, "trim_out": 8.0, "duration": 7.0, "source_duration": 10.0}
    moved_in = adjust_clip_edit(clip, "trim_in", 1)
    assert moved_in["trim_in"] == 1 + 1 / 30
    assert abs(moved_in["duration"] - (8 - (1 + 1 / 30))) < 1e-9
    moved_out = adjust_clip_edit(clip, "trim_out", -1)
    assert moved_out["trim_out"] == 8 - 1 / 30
    assert abs(moved_out["duration"] - (7 - 1 / 30)) < 1e-9
    assert clip["trim_in"] == 1.0 and clip["trim_out"] == 8.0


def test_adjust_clip_edit_clamps_trim_edges_and_timeline_start():
    from timeline import adjust_clip_edit
    clip = {"start": 0.0, "trim_in": 0.0, "trim_out": 1 / 30, "duration": 1 / 30, "source_duration": 2.0}
    assert adjust_clip_edit(clip, "trim_in", -4)["trim_in"] == 0.0
    assert abs(adjust_clip_edit(clip, "trim_out", 4)["trim_out"] - 5 / 30) < 1e-9
    assert abs(adjust_clip_edit(clip, "trim_out", -4)["trim_out"] - 1 / 30) < 1e-9
    assert adjust_clip_edit(clip, "start", -2)["start"] == 0.0
    assert adjust_clip_edit(clip, "trim_out", 100)["trim_out"] == 2.0


def test_adjust_clip_edit_rejects_invalid_field_rate_and_frame_delta():
    from timeline import adjust_clip_edit
    clip = {"start": 0, "trim_in": 0, "trim_out": 2, "source_duration": 3}
    for field, delta, fps in (("unknown", 1, 30), ("trim_in", 1, 0), ("trim_out", 1.5, 30), ("start", 1, float("nan"))):
        try:
            adjust_clip_edit(clip, field, delta, fps)
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid frame nudge must be rejected")


def test_ripple_delete_closes_removed_clip_duration_and_preserves_other_gaps():
    from timeline import ripple_delete_timeline_clip

    clips = [
        {"name": "A", "start": 0, "trim_in": 0, "trim_out": 2},
        {"name": "B", "start": 5, "trim_in": 1, "trim_out": 4},
        {"name": "C", "start": 12, "trim_in": 0, "trim_out": 2},
    ]
    updated = ripple_delete_timeline_clip(clips, 1)
    assert [clip["name"] for clip in updated] == ["A", "C"]
    assert [clip["start"] for clip in updated] == [0, 9]
    assert clips[1]["start"] == 5
    plan = build_timeline_plan(updated)
    assert [(item["kind"], item.get("duration")) for item in plan] == [
        ("clip", 2), ("gap", 7), ("clip", 2)
    ]


def test_ripple_delete_first_clip_preserves_original_gap_after_it():
    from timeline import ripple_delete_timeline_clip

    clips = [
        {"name": "A", "start": 0, "trim_in": 0, "trim_out": 2},
        {"name": "B", "start": 5, "trim_in": 0, "trim_out": 3},
    ]
    updated = ripple_delete_timeline_clip(clips, 0)
    assert updated[0]["name"] == "B"
    assert updated[0]["start"] == 3


def test_ripple_delete_rejects_invalid_index_and_overlapping_source_timeline():
    from timeline import ripple_delete_timeline_clip

    valid = [{"name": "A", "start": 0, "trim_in": 0, "trim_out": 2}]
    for index in (-1, 1):
        try:
            ripple_delete_timeline_clip(valid, index)
        except IndexError:
            pass
        else:
            raise AssertionError("Invalid clip index must be rejected")

    overlapping = [
        {"name": "A", "start": 0, "trim_in": 0, "trim_out": 4},
        {"name": "B", "start": 3, "trim_in": 0, "trim_out": 2},
    ]
    try:
        ripple_delete_timeline_clip(overlapping, 0)
    except ValueError:
        pass
    else:
        raise AssertionError("Ripple delete must not operate on an invalid timeline")



def test_snap_clip_start_to_zero_and_other_clip_edges_preserves_duration():
    from timeline import snap_clip_start

    at_zero = snap_clip_start([{"name": "solo", "start": 0.08, "trim_in": 0, "trim_out": 2}], 0, 0.08, 0.15)
    assert at_zero["start"] == 0.0

    clips = [
        {"name": "A", "start": 0.0, "trim_in": 0, "trim_out": 4, "duration": 4},
        {"name": "B", "start": 4.12, "trim_in": 1, "trim_out": 5, "duration": 4},
        {"name": "C", "start": 9.0, "trim_in": 0, "trim_out": 2, "duration": 2},
    ]
    snapped = snap_clip_start(clips, 1, 4.08, threshold=0.15)
    assert snapped["start"] == 4.0
    assert snapped["duration"] == 4
    assert snapped["trim_in"] == 1 and snapped["trim_out"] == 5
    assert clips[1]["start"] == 4.12

    to_next = snap_clip_start(clips, 1, 5.08, threshold=0.15)
    assert to_next["start"] == 5.0


def test_snap_clip_start_does_not_snap_outside_threshold_or_create_overlap():
    from timeline import snap_clip_start

    clips = [
        {"name": "A", "start": 0, "trim_in": 0, "trim_out": 4},
        {"name": "B", "start": 6, "trim_in": 0, "trim_out": 2},
    ]
    unchanged = snap_clip_start(clips, 1, 5.7, threshold=0.1)
    assert unchanged["start"] == 5.7

    # Snapping to timeline zero would overlap A, so the helper must leave
    # the proposed position untouched.
    no_overlap = snap_clip_start(clips, 1, 0.08, threshold=0.15)
    assert no_overlap["start"] == 0.08


def test_snap_clip_start_validates_parameters_and_source_timeline():
    from timeline import snap_clip_start

    clips = [{"name": "A", "start": 0, "trim_in": 0, "trim_out": 2}]
    for index, proposed, threshold in ((2, 0, .1), (0, -1, .1), (0, 0, -1), (0, float("nan"), .1)):
        try:
            snap_clip_start(clips, index, proposed, threshold)
        except (ValueError, IndexError):
            pass
        else:
            raise AssertionError("Invalid snap parameters must be rejected")



def test_duplicate_timeline_clip_appends_copy_with_unique_identity_and_same_media():
    from timeline import duplicate_timeline_clip

    media = object()
    clips = [
        {"clip_id": "clip-a", "name": "scene.mp4", "source": media,
         "start": 0.0, "trim_in": 1.0, "trim_out": 4.0, "duration": 3.0},
        {"clip_id": "clip-b", "name": "next.mp4", "source": object(),
         "start": 5.0, "trim_in": 0.0, "trim_out": 2.0, "duration": 2.0},
    ]
    updated = duplicate_timeline_clip(clips, 0)
    duplicate = updated[-1]
    assert len(updated) == 3
    assert duplicate["clip_id"] != "clip-a"
    assert duplicate["source"] is media
    assert duplicate["name"] == "scene.mp4"
    assert duplicate["trim_in"] == 1.0 and duplicate["trim_out"] == 4.0
    assert duplicate["duration"] == 3.0
    assert duplicate["start"] == 7.0
    assert duplicate["copy_label"] == "COPY 1"
    assert clips[0]["start"] == 0.0 and len(clips) == 2
    assert build_timeline_plan(updated)[-1]["kind"] == "clip"


def test_duplicate_timeline_clip_numbers_repeated_copies_and_rejects_bad_inputs():
    from timeline import duplicate_timeline_clip

    clips = [{"clip_id": "base", "name": "take.mov", "start": 0,
              "trim_in": 0, "trim_out": 2, "duration": 2}]
    first = duplicate_timeline_clip(clips, 0)
    second = duplicate_timeline_clip(first, 1)
    assert first[-1]["copy_label"] == "COPY 1"
    assert second[-1]["copy_label"] == "COPY 2"
    assert second[-1]["start"] == 4
    try:
        duplicate_timeline_clip(clips, 4)
    except IndexError:
        pass
    else:
        raise AssertionError("Invalid clip index must be rejected")



def test_timeline_history_undo_redo_preserves_media_references():
    from timeline import push_timeline_history, undo_timeline_history, redo_timeline_history
    media = object()
    before = [{"clip_id":"a", "name":"a.mp4", "start":0, "source":media}]
    changed = [{**before[0], "start":3}]
    undo, redo = [], []
    push_timeline_history(undo, redo, before)
    restored = undo_timeline_history(undo, redo, changed)
    assert restored[0]["start"] == 0
    assert restored[0]["source"] is media
    reapplied = redo_timeline_history(undo, redo, restored)
    assert reapplied[0]["start"] == 3
    assert reapplied[0]["source"] is media


def test_timeline_history_clears_redo_after_new_edit_and_enforces_limit():
    from timeline import push_timeline_history, undo_timeline_history, redo_timeline_history
    undo, redo = [], []
    clips = [{"name":"a", "start":0}]
    push_timeline_history(undo, redo, clips, limit=2)
    clips[0]["start"] = 1
    push_timeline_history(undo, redo, clips, limit=2)
    clips[0]["start"] = 2
    push_timeline_history(undo, redo, clips, limit=2)
    assert len(undo) == 2
    restored = undo_timeline_history(undo, redo, clips)
    assert restored[0]["start"] == 2  # Oldest snapshot was trimmed at the two-entry limit.
    restored[0]["start"] = 9  # A fresh edit after undo creates a new history branch.
    push_timeline_history(undo, redo, restored, limit=2)
    assert redo == []
    assert redo_timeline_history(undo, redo, restored)[0]["start"] == 9


def test_timeline_history_empty_operations_are_safe():
    from timeline import undo_timeline_history, redo_timeline_history
    clips = [{"name":"a", "start":0}]
    assert undo_timeline_history([], [], clips) == clips
    assert redo_timeline_history([], [], clips) == clips


def test_timeline_history_snapshots_video_audio_and_visual_tracks():
    from timeline import push_timeline_history, undo_timeline_history, redo_timeline_history
    video_media, audio_media, visual_media = object(), object(), object()
    state = {
        "video": [{"name":"v.mp4", "start":0, "source":video_media}],
        "audio": [{"name":"a.mp3", "gain":0.4, "source":audio_media}],
        "visual": [{"name":"logo.png", "opacity":80, "source":visual_media}],
    }
    undo, redo = [], []
    push_timeline_history(undo, redo, state)
    state["video"][0]["start"] = 4
    state["audio"][0]["gain"] = 0.9
    state["visual"][0]["opacity"] = 30
    restored = undo_timeline_history(undo, redo, state)
    assert restored["video"][0]["start"] == 0
    assert restored["audio"][0]["gain"] == 0.4
    assert restored["visual"][0]["opacity"] == 80
    assert restored["video"][0]["source"] is video_media
    assert restored["audio"][0]["source"] is audio_media
    assert restored["visual"][0]["source"] is visual_media
    reapplied = redo_timeline_history(undo, redo, restored)
    assert reapplied["video"][0]["start"] == 4
    assert reapplied["audio"][0]["gain"] == 0.9
    assert reapplied["visual"][0]["opacity"] == 30


def test_drag_reorder_clips_preserves_media_trim_and_gap_pattern():
    from timeline import reorder_timeline_clips_by_ids
    media_a, media_b, media_c = object(), object(), object()
    clips = [
        {"clip_id":"a", "name":"A", "source":media_a, "start":2, "trim_in":1, "trim_out":4, "duration":3},
        {"clip_id":"b", "name":"B", "source":media_b, "start":6, "trim_in":0, "trim_out":2, "duration":2},
        {"clip_id":"c", "name":"C", "source":media_c, "start":10, "trim_in":2, "trim_out":5, "duration":3},
    ]
    updated = reorder_timeline_clips_by_ids(clips, ["c", "a", "b"])
    assert [item["clip_id"] for item in updated] == ["c", "a", "b"]
    assert [item["start"] for item in updated] == [2, 6, 11]
    assert updated[0]["source"] is media_c
    assert updated[1]["trim_in"] == 1 and updated[1]["trim_out"] == 4
    assert clips[0]["start"] == 2  # input is not mutated


def test_drag_reorder_rejects_missing_duplicate_or_unknown_ids():
    from timeline import reorder_timeline_clips_by_ids
    clips = [
        {"clip_id":"a", "name":"A", "start":0, "trim_in":0, "trim_out":2, "duration":2},
        {"clip_id":"b", "name":"B", "start":2, "trim_in":0, "trim_out":2, "duration":2},
    ]
    for invalid in (["a"], ["a", "a"], ["a", "missing"]):
        try:
            reorder_timeline_clips_by_ids(clips, invalid)
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid drag order must be rejected")


def test_free_drag_move_sets_absolute_position_and_keeps_source():
    from timeline import move_timeline_clip_to_start
    source = object()
    clips = [
        {"clip_id":"a", "name":"A", "source":source, "start":0, "trim_in":0, "trim_out":2},
        {"clip_id":"b", "name":"B", "start":4, "trim_in":1, "trim_out":3},
    ]
    moved = move_timeline_clip_to_start(clips, "a", 1.234)
    assert moved[0]["start"] == round(1.234 * 30) / 30
    assert moved[0]["source"] is source
    assert clips[0]["start"] == 0


def test_free_drag_move_rejects_overlaps_and_invalid_positions():
    from timeline import move_timeline_clip_to_start
    clips = [
        {"clip_id":"a", "name":"A", "start":0, "trim_in":0, "trim_out":2},
        {"clip_id":"b", "name":"B", "start":4, "trim_in":0, "trim_out":2},
    ]
    for position in (3, -1, float("nan")):
        try:
            move_timeline_clip_to_start(clips, "a", position)
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid or overlapping drag position must be rejected")


def test_drag_trim_left_and_right_edges_preserves_timeline_and_source():
    from timeline import trim_timeline_clip
    source = object()
    clips = [{"clip_id":"a","name":"A","source":source,"start":5.0,
              "trim_in":1.0,"trim_out":8.0,"duration":7.0,"source_duration":10.0}]
    left = trim_timeline_clip(clips, "a", "left", 1.0 / 30)
    assert left[0]["trim_in"] == 31.0 / 30
    assert left[0]["start"] == 151.0 / 30
    assert abs(left[0]["duration"] - (8.0 - 31.0 / 30)) < 1e-9
    right = trim_timeline_clip(clips, "a", "right", -1.0 / 30)
    assert right[0]["trim_out"] == 239.0 / 30
    assert right[0]["start"] == 5.0
    assert right[0]["source"] is source
    assert clips[0]["trim_in"] == 1.0 and clips[0]["trim_out"] == 8.0


def test_drag_trim_respects_source_and_one_frame_limits():
    from timeline import trim_timeline_clip
    clip = {"clip_id":"a","start":0,"trim_in":0,"trim_out":2,"duration":2,"source_duration":2}
    assert trim_timeline_clip([clip], "a", "right", 5)[0]["trim_out"] == 2
    assert trim_timeline_clip([clip], "a", "left", -5)[0]["trim_in"] == 0
    shortened = trim_timeline_clip([clip], "a", "right", -5)[0]
    assert abs(shortened["duration"] - 1.0 / 30) < 1e-9


def test_adjust_timed_track_moves_and_trims_audio_or_visual_ranges():
    from timeline import adjust_timed_track
    tracks = [{"name":"overlay.png","start":2.0,"end":8.0,"position":"center"}]
    moved = adjust_timed_track(tracks, 0, "move", 1.0, 12.0)
    assert moved[0]["start"] == 3.0 and moved[0]["end"] == 9.0
    left = adjust_timed_track(tracks, 0, "trim_left", -1.0, 12.0)
    assert left[0]["start"] == 1.0 and left[0]["end"] == 8.0
    right = adjust_timed_track(tracks, 0, "trim_right", -2.0, 12.0)
    assert right[0]["start"] == 2.0 and right[0]["end"] == 6.0
    assert tracks[0]["start"] == 2.0 and tracks[0]["end"] == 8.0


def test_adjust_timed_track_clamps_timeline_and_keeps_one_frame():
    from timeline import adjust_timed_track
    tracks = [{"name":"music.mp3","start":0.0,"end":0.0}]
    moved = adjust_timed_track(tracks, 0, "move", -5.0, 10.0)
    assert moved[0]["start"] == 0.0 and moved[0]["end"] == 10.0
    shortened = adjust_timed_track(tracks, 0, "trim_right", -20.0, 10.0)
    assert abs(shortened[0]["end"] - 1.0 / 30) < 1e-9
    for args in ((1,"move",0),(0,"bad",0)):
        try:
            adjust_timed_track(tracks,args[0],args[1],args[2],10)
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid timed track edit must be rejected")



def test_build_volume_expression_interpolates_and_holds_endpoints():
    from timeline import build_volume_expression
    expression = build_volume_expression(
        [{"time": 0.0, "gain": 0.5}, {"time": 2.0, "gain": 1.5},
         {"time": 4.0, "gain": 0.25}], 5.0
    )
    assert expression.startswith("if(lt(t,0.000000),0.500000,")
    assert "if(lt(t,2.000000)" in expression
    assert "(0.500000+(1.000000)*(t-0.000000)/2.000000)" in expression
    assert expression.endswith("0.250000)))")


def test_build_volume_expression_empty_single_and_invalid_points():
    from timeline import build_volume_expression
    assert build_volume_expression([], 3.0) == "1"
    assert build_volume_expression([{"time": 1, "gain": 0.4}], 3.0) == "0.400000"
    invalid = [
        ([{"time": -1, "gain": 1}], 3),
        ([{"time": 1, "gain": 2.1}], 3),
        ([{"time": float("nan"), "gain": 1}], 3),
        ([{"time": 1, "gain": 1}, {"time": 1, "gain": 0.5}], 3),
        ([], 0),
    ]
    for points, duration in invalid:
        try:
            build_volume_expression(points, duration)
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid audio envelope must be rejected")


def test_validate_audio_tracks_pan_defaults_to_center_and_accepts_edges():
    from timeline import validate_audio_tracks

    centered = validate_audio_tracks([{"index": 0, "gain": 1.0}], 10.0)
    assert centered[0]["pan"] == 0.0
    left = validate_audio_tracks([{"index": 0, "pan": -1.0}], 10.0)
    right = validate_audio_tracks([{"index": 0, "pan": 1.0}], 10.0)
    assert left[0]["pan"] == -1.0
    assert right[0]["pan"] == 1.0


def test_validate_audio_tracks_rejects_invalid_pan_values():
    from timeline import validate_audio_tracks

    for pan in (-1.01, 1.01, float("nan"), float("inf")):
        try:
            validate_audio_tracks([{"index": 0, "pan": pan}], 10.0)
        except ValueError:
            pass
        else:
            raise AssertionError(f"Invalid pan value was accepted: {pan}")


def test_build_limiter_filter_enabled_disabled_and_validation():
    from timeline import build_limiter_filter

    assert build_limiter_filter(True, 0.95) == "alimiter=limit=0.950000:level=false"
    assert build_limiter_filter(False, 0.95) is None
    assert build_limiter_filter(True, 1.0) == "alimiter=limit=1.000000:level=false"
    for value in (0.09, 1.01, float("nan"), float("inf")):
        try:
            build_limiter_filter(True, value)
        except ValueError:
            pass
        else:
            raise AssertionError(f"Invalid limiter ceiling was accepted: {value}")


def test_estimate_audio_mix_peak_reports_conservative_risk_levels():
    from timeline import estimate_audio_mix_peak

    low = estimate_audio_mix_peak([{"peak": 0.2, "gain": 1.0}, {"peak": 0.2, "gain": 1.0}])
    assert abs(low["linear_peak"] - 0.4) < 1e-9
    assert low["risk"] == "low"
    watch = estimate_audio_mix_peak([{"peak": 0.45, "gain": 1.0}, {"peak": 0.4, "gain": 1.0}])
    assert watch["risk"] == "watch"
    high = estimate_audio_mix_peak([{"peak": 0.7, "gain": 1.0}, {"peak": 0.5, "gain": 1.0}])
    assert high["risk"] == "high"
    assert high["contributors"] == 2


def test_estimate_audio_mix_peak_rejects_invalid_values():
    from timeline import estimate_audio_mix_peak

    for item in ({"peak": -0.1, "gain": 1.0}, {"peak": 1.1, "gain": 1.0},
                 {"peak": 0.5, "gain": float("nan")}, {"peak": 0.5, "gain": 2.1}):
        try:
            estimate_audio_mix_peak([item])
        except ValueError:
            pass
        else:
            raise AssertionError(f"Invalid peak contributor was accepted: {item}")



def test_parse_loudnorm_stats_reads_ffmpeg_measurements():
    from timeline import parse_loudnorm_stats

    stderr = 'noise before\n{\n  "input_i" : "-18.40",\n  "input_tp" : "-1.20",\n  "input_lra" : "4.30",\n  "input_thresh" : "-28.10",\n  "target_offset" : "0.20"\n}\ntrailing log'
    result = parse_loudnorm_stats(stderr)
    assert result == {
        "integrated_lufs": -18.4,
        "true_peak_dbtp": -1.2,
        "loudness_range_lu": 4.3,
        "threshold_lufs": -28.1,
        "target_offset_lu": 0.2,
    }


def test_parse_loudnorm_stats_rejects_missing_or_non_finite_data():
    from timeline import parse_loudnorm_stats

    for stderr in ("no json here", '{"input_i":"-inf","input_tp":"-1","input_lra":"2","input_thresh":"-20"}',
                   '{"input_i":"-18","input_tp":"-1"}'):
        try:
            parse_loudnorm_stats(stderr)
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid loudnorm data was accepted")



def test_build_two_pass_loudnorm_filter_uses_measured_values():
    from timeline import build_two_pass_loudnorm_filter

    stats = {
        "integrated_lufs": -18.4,
        "true_peak_dbtp": -1.2,
        "loudness_range_lu": 4.3,
        "threshold_lufs": -28.1,
        "target_offset_lu": 0.2,
    }
    result = build_two_pass_loudnorm_filter(stats, -14, -1, 11)
    assert "I=-14.00:TP=-1.00:LRA=11.00" in result
    assert "measured_I=-18.400000" in result
    assert "measured_TP=-1.200000" in result
    assert "offset=0.200000:linear=true" in result


def test_build_two_pass_loudnorm_filter_rejects_invalid_targets_and_stats():
    from timeline import build_two_pass_loudnorm_filter

    good = {
        "integrated_lufs": -18.4, "true_peak_dbtp": -1.2,
        "loudness_range_lu": 4.3, "threshold_lufs": -28.1,
        "target_offset_lu": 0.2,
    }
    for args in ((good, -40, -1, 11), (good, -14, 1, 11),
                 (good, -14, -1, 25), ({**good, "target_offset_lu": float("nan")}, -14, -1, 11)):
        try:
            build_two_pass_loudnorm_filter(*args)
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid loudnorm configuration was accepted")



def test_build_compressor_filter_converts_db_controls_and_supports_disabled():
    from timeline import build_compressor_filter

    assert build_compressor_filter(enabled=False) is None
    result = build_compressor_filter(True, -20, 4, 10, 300, 6, 3)
    assert result.startswith("acompressor=threshold=0.10000000:ratio=4.0000")
    assert ":attack=10.000:release=300.000:" in result
    assert ":makeup=1.99526231:knee=3.0000:" in result


def test_build_compressor_filter_rejects_invalid_values():
    from timeline import build_compressor_filter

    for kwargs in ({"threshold_db": 1}, {"ratio": 0.5}, {"attack_ms": 0},
                   {"release_ms": 2001}, {"makeup_db": 25}, {"knee": 9},
                   {"ratio": float("nan")}):
        try:
            build_compressor_filter(**kwargs)
        except ValueError:
            pass
        else:
            raise AssertionError(f"Invalid compressor setting was accepted: {kwargs}")



def test_build_noise_gate_filter_converts_db_controls_and_supports_disabled():
    from timeline import build_noise_gate_filter

    assert build_noise_gate_filter(enabled=False) is None
    result = build_noise_gate_filter(True, -40, 5, 12, 300, -30, 3)
    assert result.startswith("agate=threshold=0.0100000000:ratio=5.0000")
    assert ":attack=12.000:release=300.000:" in result
    assert ":range=0.0316227766:knee=3.0000:" in result
    assert result.endswith("detection=rms:link=average")


def test_build_noise_gate_filter_rejects_invalid_values():
    from timeline import build_noise_gate_filter

    for kwargs in ({"threshold_db": 0}, {"ratio": 0.5}, {"attack_ms": 0},
                   {"release_ms": 2001}, {"range_db": 1}, {"knee": 9},
                   {"threshold_db": float("nan")}):
        try:
            build_noise_gate_filter(**kwargs)
        except ValueError:
            pass
        else:
            raise AssertionError(f"Invalid noise gate setting was accepted: {kwargs}")



def test_parametric_eq_builds_three_peaking_bands_and_supports_disabled():
    from timeline import build_parametric_eq_filter

    assert build_parametric_eq_filter(enabled=False) is None
    assert build_parametric_eq_filter(True, 100, 3, 1.2, 1200, -2.5, 0.8, 9000, 1, 2) == (
        "equalizer=f=100.00:t=q:w=1.200:g=3.00,"
        "equalizer=f=1200.00:t=q:w=0.800:g=-2.50,"
        "equalizer=f=9000.00:t=q:w=2.000:g=1.00"
    )


def test_parametric_eq_omits_zero_gain_bands_without_changing_audio():
    from timeline import build_parametric_eq_filter

    assert build_parametric_eq_filter(True) == "anull"
    result = build_parametric_eq_filter(True, 100, 0, 1, 1000, 4, 1, 8000, 0, 1)
    assert result == "equalizer=f=1000.00:t=q:w=1.000:g=4.00"


def test_parametric_eq_rejects_invalid_frequency_gain_and_q():
    from timeline import build_parametric_eq_filter

    invalid = (
        {"low_freq": 19}, {"mid_freq": 20001}, {"high_freq": float("nan")},
        {"low_gain_db": -18.1}, {"mid_gain_db": 18.1},
        {"high_q": 0.09}, {"low_q": 10.1}, {"mid_gain_db": float("inf")},
    )
    for kwargs in invalid:
        try:
            build_parametric_eq_filter(**kwargs)
        except ValueError:
            pass
        else:
            raise AssertionError(f"Invalid parametric EQ setting was accepted: {kwargs}")



def test_voice_cleanup_filter_builds_highpass_and_optional_denoising():
    from timeline import build_voice_cleanup_filter

    assert build_voice_cleanup_filter(enabled=False) is None
    assert build_voice_cleanup_filter(True, 90, 0) == "highpass=f=90.00:p=2"
    assert build_voice_cleanup_filter(True, 80, 12) == (
        "highpass=f=80.00:p=2,afftdn=nr=12.00:nf=-50:tn=1"
    )


def test_voice_cleanup_filter_rejects_invalid_settings():
    from timeline import build_voice_cleanup_filter

    invalid = (
        {"rumble_cutoff_hz": 39}, {"rumble_cutoff_hz": 181},
        {"rumble_cutoff_hz": float("nan")},
        {"noise_reduction_db": -0.1}, {"noise_reduction_db": 30.1},
        {"noise_reduction_db": float("inf")},
    )
    for kwargs in invalid:
        try:
            build_voice_cleanup_filter(**kwargs)
        except ValueError:
            pass
        else:
            raise AssertionError(f"Invalid voice cleanup setting was accepted: {kwargs}")



def test_deesser_filter_uses_documented_ffmpeg_options_and_supports_disabled():
    from timeline import build_deesser_filter

    assert build_deesser_filter(enabled=False) is None
    assert build_deesser_filter(True, 0.7, 0.6, 0.4) == (
        "deesser=i=0.700:m=0.600:f=0.400:s=o"
    )
    assert build_deesser_filter(True, 0, 0.6, 0.5) is None
    assert build_deesser_filter(True, 0.5, 0, 0.5) is None


def test_deesser_filter_rejects_invalid_settings():
    from timeline import build_deesser_filter

    invalid = (
        {"trigger_intensity": -0.1}, {"trigger_intensity": 1.1},
        {"trigger_intensity": float("nan")}, {"treble_ducking": -0.1},
        {"treble_ducking": 1.1}, {"frequency_content": -0.1},
        {"frequency_content": 1.1}, {"frequency_content": float("inf")},
    )
    for kwargs in invalid:
        try:
            build_deesser_filter(**kwargs)
        except ValueError:
            pass
        else:
            raise AssertionError(f"Invalid De-Esser setting was accepted: {kwargs}")


def test_voice_ducking_filter_builds_sidechain_settings_and_supports_disabled():
    from timeline import build_voice_ducking_filter

    assert build_voice_ducking_filter(enabled=False) is None
    result = build_voice_ducking_filter(True, -24, 5, 12, 300, 2)
    assert result.startswith("sidechaincompress=threshold=0.06309573:ratio=5.0000")
    assert ":attack=12.000:release=300.000:" in result
    assert ":makeup=1.25892541:link=average:detection=rms" in result


def test_voice_ducking_filter_rejects_invalid_values():
    from timeline import build_voice_ducking_filter

    invalid = (
        {"threshold_db": 1}, {"ratio": 0.5}, {"attack_ms": 0},
        {"release_ms": 2001}, {"makeup_db": 13},
        {"threshold_db": float("nan")},
    )
    for kwargs in invalid:
        try:
            build_voice_ducking_filter(**kwargs)
        except ValueError:
            pass
        else:
            raise AssertionError(f"Invalid voice ducking setting was accepted: {kwargs}")


def test_validate_audio_tracks_preserves_and_validates_per_track_ducking_strength():
    from timeline import validate_audio_tracks

    base = {"index": 0, "gain": 0.5, "start": 0, "end": 8, "fade_in": 0,
            "fade_out": 0, "duck_strength": 35}
    result = validate_audio_tracks([base], 10)
    assert result[0]["duck_strength"] == 35
    assert validate_audio_tracks([{**base, "duck_strength": 0}], 10)[0]["duck_strength"] == 0
    assert validate_audio_tracks([{k: v for k, v in base.items() if k != "duck_strength"}], 10)[0]["duck_strength"] == 100

    for invalid in (-1, 101, float("nan"), float("inf")):
        try:
            validate_audio_tracks([{**base, "duck_strength": invalid}], 10)
        except ValueError:
            pass
        else:
            raise AssertionError(f"Invalid per-track ducking strength was accepted: {invalid}")



def test_audio_bus_settings_apply_gain_and_keep_only_solo_bus():
    from timeline import apply_audio_bus_settings
    tracks = [
        {"index": 0, "bus": "music", "gain": 0.5},
        {"index": 1, "bus": "sfx", "gain": 0.8},
        {"index": 2, "bus": "ambience", "gain": 0.4},
    ]
    settings = {
        "music": {"gain": 1.5, "enabled": True, "solo": False},
        "sfx": {"gain": 0.75, "enabled": True, "solo": True},
        "ambience": {"gain": 1.0, "enabled": True, "solo": False},
    }
    result = apply_audio_bus_settings(tracks, settings)
    assert result == [{"index": 1, "bus": "sfx", "gain": 0.8, "bus_gain": 0.75}]


def test_audio_bus_settings_mute_and_default_bus():
    from timeline import apply_audio_bus_settings
    tracks = [{"index": 0, "gain": 1.0}, {"index": 1, "bus": "sfx", "gain": 0.5}]
    result = apply_audio_bus_settings(tracks, {
        "music": {"enabled": False, "gain": 1.0},
        "sfx": {"enabled": True, "gain": 1.25},
    })
    assert result == [{"index": 1, "bus": "sfx", "gain": 0.5, "bus_gain": 1.25}]


def test_audio_bus_settings_reject_invalid_gain_or_bus():
    from timeline import apply_audio_bus_settings
    for settings in ({"music": {"gain": float("nan")}},
                     {"music": {"gain": 2.1}}):
        try:
            apply_audio_bus_settings([{"index": 0}], settings)
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid bus gain must be rejected")
    try:
        apply_audio_bus_settings([{"index": 0, "bus": "unknown"}], {})
    except ValueError:
        pass
    else:
        raise AssertionError("Unknown bus must be rejected")



def test_audio_bus_peak_estimates_respect_bus_gain_mute_and_solo():
    from timeline import estimate_audio_bus_peaks
    tracks = [
        {"bus": "music", "peak": 0.5, "gain": 1.0, "enabled": True},
        {"bus": "sfx", "peak": 0.4, "gain": 1.0, "enabled": True},
        {"bus": "ambience", "peak": 0.8, "gain": 1.0, "enabled": True},
    ]
    settings = {
        "music": {"gain": 1.5, "enabled": True},
        "sfx": {"gain": 1.0, "enabled": True, "solo": True},
        "ambience": {"gain": 1.0, "enabled": False},
    }
    result = estimate_audio_bus_peaks(tracks, settings)
    assert result["buses"]["music"]["contributors"] == 0
    assert result["buses"]["sfx"]["linear_peak"] == 0.4
    assert result["buses"]["ambience"]["contributors"] == 0
    assert result["combined"]["contributors"] == 1


def test_audio_bus_peak_estimates_respect_track_solo_and_track_bus_gain():
    from timeline import estimate_audio_bus_peaks
    tracks = [
        {"bus": "music", "peak": 0.5, "gain": 0.5, "solo": True},
        {"bus": "sfx", "peak": 0.8, "gain": 1.0, "solo": False},
    ]
    result = estimate_audio_bus_peaks(tracks, {"music": {"gain": 2.0}})
    assert result["combined"]["linear_peak"] == 0.5
    assert result["buses"]["music"]["contributors"] == 1
    assert result["buses"]["sfx"]["contributors"] == 0


def test_audio_bus_peak_estimator_rejects_invalid_values():
    from timeline import estimate_audio_bus_peaks
    for tracks, settings in (
        ([{"bus": "music", "peak": float("nan")}], {}),
        ([{"bus": "unknown", "peak": 0.5}], {}),
        ([{"bus": "music", "peak": 0.5}], {"music": {"gain": 2.1}}),
    ):
        try:
            estimate_audio_bus_peaks(tracks, settings)
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid bus peak inputs must be rejected")



def test_audio_bus_space_filter_builds_two_tap_echo():
    from timeline import build_audio_bus_space_filter
    result = build_audio_bus_space_filter(True, 120, 0.3, 0.25)
    assert result == "aecho=1.0:0.2500:120.0|240.0:0.3000|0.1500"
    assert build_audio_bus_space_filter(False, 120, 0.3, 0.25) is None


def test_audio_bus_space_filter_rejects_invalid_settings():
    from timeline import build_audio_bus_space_filter
    for values in ((True, 10, 0.3, 0.2), (True, 120, 1.2, 0.2),
                   (True, 120, 0.3, 0), (True, float("nan"), 0.3, 0.2)):
        try:
            build_audio_bus_space_filter(*values)
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid audio bus space settings must be rejected")



def test_audio_bus_stereo_width_filter_builds_mid_side_control():
    from timeline import build_audio_bus_stereo_width_filter
    assert build_audio_bus_stereo_width_filter(True, 0.0) == "stereotools=mlev=1.000000:slev=0.000000"
    assert build_audio_bus_stereo_width_filter(True, 1.0) == "stereotools=mlev=1.000000:slev=1.000000"
    assert build_audio_bus_stereo_width_filter(True, 1.5) == "stereotools=mlev=1.000000:slev=1.500000"
    assert build_audio_bus_stereo_width_filter(False, 1.5) is None


def test_audio_bus_stereo_width_filter_rejects_invalid_settings():
    from timeline import build_audio_bus_stereo_width_filter
    for value in (-0.1, 2.1, float("nan"), float("inf")):
        try:
            build_audio_bus_stereo_width_filter(True, value)
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid audio bus stereo width must be rejected")



def test_audio_bus_balance_filter_builds_left_center_right():
    from timeline import build_audio_bus_balance_filter
    assert build_audio_bus_balance_filter(True, -1.0) == "stereotools=balance_out=-1.000000"
    assert build_audio_bus_balance_filter(True, 0.0) == "stereotools=balance_out=0.000000"
    assert build_audio_bus_balance_filter(True, 1.0) == "stereotools=balance_out=1.000000"
    assert build_audio_bus_balance_filter(False, 0.5) is None


def test_audio_bus_balance_filter_rejects_invalid_values():
    from timeline import build_audio_bus_balance_filter
    for value in (-1.1, 1.1, float("nan"), float("inf")):
        try:
            build_audio_bus_balance_filter(True, value)
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid audio bus balance must be rejected")


def test_audio_bus_polarity_filter_inverts_selected_channels_only():
    from timeline import build_audio_bus_polarity_filter

    assert build_audio_bus_polarity_filter(True, True, False) == "pan=stereo|c0=-1*c0|c1=c1"
    assert build_audio_bus_polarity_filter(True, False, True) == "pan=stereo|c0=c0|c1=-1*c1"
    assert build_audio_bus_polarity_filter(True, True, True) == "pan=stereo|c0=-1*c0|c1=-1*c1"
    assert build_audio_bus_polarity_filter(True, False, False) is None
    assert build_audio_bus_polarity_filter(False, True, True) is None


def test_audio_bus_mono_compatibility_fold_down():
    from timeline import build_audio_bus_mono_compatibility_filter

    assert build_audio_bus_mono_compatibility_filter(True) == (
        "pan=stereo|c0=0.5*c0+0.5*c1|c1=0.5*c0+0.5*c1"
    )
    assert build_audio_bus_mono_compatibility_filter(False) is None


def test_audio_bus_phase_and_mono_filters_execute_with_ffmpeg():
    """Smoke-test the generated channel filters against the bundled FFmpeg binary."""
    import subprocess
    import imageio_ffmpeg
    from timeline import (
        build_audio_bus_polarity_filter,
        build_audio_bus_mono_compatibility_filter,
    )

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    filters = ",".join((
        build_audio_bus_polarity_filter(True, True, False),
        build_audio_bus_mono_compatibility_filter(True),
    ))
    result = subprocess.run(
        [
            ffmpeg, "-hide_banner", "-loglevel", "error",
            "-f", "lavfi", "-i",
            "aevalsrc=0.1*sin(2*PI*440*t)|0.1*sin(2*PI*440*t):s=44100:d=0.15",
            "-af", filters, "-f", "null", "-",
        ],
        capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, result.stderr


def test_stereo_phase_analyzer_detects_in_phase_and_anti_phase_audio():
    import numpy as np
    from timeline import analyze_stereo_phase_pcm

    t = np.arange(1200, dtype=np.float64) / 12000.0
    tone = (np.sin(2 * np.pi * 440 * t) * 12000).astype("<i2")
    in_phase = np.column_stack((tone, tone)).astype("<i2").tobytes()
    anti_phase = np.column_stack((tone, -tone)).astype("<i2").tobytes()

    good = analyze_stereo_phase_pcm(in_phase, 12000)
    bad = analyze_stereo_phase_pcm(anti_phase, 12000)
    assert good["correlation"] > 0.999
    assert abs(good["mono_loss_db"]) < 0.01
    assert good["risk"] == "low"
    assert bad["correlation"] < -0.999
    assert bad["mono_loss_db"] < -100
    assert bad["risk"] == "high"


def test_stereo_phase_analyzer_flags_uncorrelated_fold_down_loss():
    import numpy as np
    from timeline import analyze_stereo_phase_pcm

    t = np.arange(1200, dtype=np.float64) / 12000.0
    left = (np.sin(2 * np.pi * 440 * t) * 12000).astype("<i2")
    right = (np.cos(2 * np.pi * 440 * t) * 12000).astype("<i2")
    pcm = np.column_stack((left, right)).astype("<i2").tobytes()

    result = analyze_stereo_phase_pcm(pcm, 12000)
    assert abs(result["correlation"]) < 0.01
    assert -3.2 < result["mono_loss_db"] < -2.8
    assert result["risk"] == "watch"


def test_stereo_phase_analyzer_handles_silence_and_rejects_bad_pcm():
    import numpy as np
    from timeline import analyze_stereo_phase_pcm

    silent = np.zeros((16, 2), dtype="<i2").tobytes()
    result = analyze_stereo_phase_pcm(silent, 12000)
    assert result["risk"] == "silent"
    assert result["correlation"] is None
    for payload, rate in ((b"abc", 12000), (b"\\x00\\x00\\x00\\x00", 0), (b"", 12000)):
        try:
            analyze_stereo_phase_pcm(payload, rate)
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid PCM or sample rate must be rejected")



def test_stereo_phase_history_tracks_changes_across_windows():
    import numpy as np
    from timeline import analyze_stereo_phase_history_pcm

    t = np.arange(24000, dtype=np.float64) / 12000.0
    tone = (np.sin(2 * np.pi * 440 * t) * 12000).astype("<i2")
    left = tone.copy()
    right = tone.copy()
    right[12000:] *= -1
    pcm = np.column_stack((left, right)).astype("<i2").tobytes()

    history = analyze_stereo_phase_history_pcm(pcm, 12000, 1.0)
    assert len(history) == 2
    assert history[0]["correlation"] > 0.999
    assert history[0]["risk"] == "low"
    assert history[1]["correlation"] < -0.999
    assert history[1]["risk"] == "high"
    assert history[0]["mid_seconds"] == 0.5
    assert history[1]["mid_seconds"] == 1.5


def test_stereo_phase_history_handles_silent_windows_and_invalid_inputs():
    import numpy as np
    from timeline import analyze_stereo_phase_history_pcm

    silence = np.zeros((12000, 2), dtype="<i2")
    tone = (np.sin(2 * np.pi * 440 * np.arange(12000) / 12000) * 12000).astype("<i2")
    pcm = np.column_stack((tone, tone)).astype("<i2").tobytes() + silence.tobytes()
    history = analyze_stereo_phase_history_pcm(pcm, 12000, 1.0)
    assert history[1]["risk"] == "silent"
    assert history[1]["correlation"] is None
    for payload, rate, window in ((b"abc", 12000, 1), (b"", 12000, 1),
                                   (tone.tobytes(), 0, 1), (tone.tobytes(), 12000, 0.1)):
        try:
            analyze_stereo_phase_history_pcm(payload, rate, window)
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid phase history inputs must be rejected")



def test_video_frame_scopes_reports_rgb_luma_histograms_and_clipping():
    import io
    import numpy as np
    from PIL import Image
    from timeline import analyze_video_frame_scopes

    pixels = np.array([
        [[255, 0, 0], [0, 255, 0]],
        [[0, 0, 255], [0, 0, 0]],
    ], dtype=np.uint8)
    buffer = io.BytesIO()
    Image.fromarray(pixels, "RGB").save(buffer, format="PNG")
    result = analyze_video_frame_scopes(buffer.getvalue())

    assert (result["width"], result["height"], result["pixels"]) == (2, 2, 4)
    assert result["rgb_histogram"]["red"][255] == 1
    assert result["rgb_histogram"]["green"][255] == 1
    assert result["rgb_histogram"]["blue"][255] == 1
    assert sum(result["luma_histogram"]) == 4
    assert result["highlight_clip_percent"] == 75.0
    assert result["shadow_clip_percent"] == 25.0
    assert len(result["rgb_histogram"]["red"]) == 256


def test_video_frame_scopes_rejects_empty_and_invalid_images():
    from timeline import analyze_video_frame_scopes

    for payload in (b"", b"not an image", None):
        try:
            analyze_video_frame_scopes(payload)
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid image data must be rejected")



def test_exposure_false_color_preview_maps_shadows_midtones_and_zebra_highlights():
    import io
    import numpy as np
    from PIL import Image
    from timeline import build_exposure_false_color_preview

    pixels = np.zeros((2, 8, 3), dtype=np.uint8)
    pixels[:, 0] = (0, 0, 0)
    pixels[:, 1] = (128, 128, 128)
    pixels[:, 2:] = (255, 255, 255)
    buffer = io.BytesIO()
    Image.fromarray(pixels, "RGB").save(buffer, format="PNG")

    result = build_exposure_false_color_preview(buffer.getvalue(), 24, 235)
    with Image.open(io.BytesIO(result)) as preview:
        rgb = np.asarray(preview.convert("RGB"))
    assert tuple(rgb[0, 0]) == (35, 95, 235)
    assert tuple(rgb[0, 1]) == (40, 190, 130)
    assert tuple(rgb[0, 2]) == (255, 255, 255)
    assert tuple(rgb[0, 6]) == (235, 65, 55)


def test_exposure_false_color_preview_rejects_invalid_thresholds_and_images():
    from timeline import build_exposure_false_color_preview

    for payload, shadow, highlight in (
        (b"", 24, 235), (b"bad image", 24, 235),
        (b"x", 235, 24), (b"x", -1, 235), (b"x", 24, 256),
        (b"x", 24.5, 235),
    ):
        try:
            build_exposure_false_color_preview(payload, shadow, highlight)
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid false-color inputs must be rejected")

def test_luma_waveform_preview_has_expected_dimensions_and_signal():
    import io
    import numpy as np
    from PIL import Image
    from timeline import build_luma_waveform_preview

    pixels = np.zeros((16, 32, 3), dtype=np.uint8)
    pixels[:, :16] = (32, 32, 32)
    pixels[:, 16:] = (220, 220, 220)
    buffer = io.BytesIO()
    Image.fromarray(pixels, "RGB").save(buffer, format="PNG")

    result = build_luma_waveform_preview(buffer.getvalue(), 320, 128)
    with Image.open(io.BytesIO(result)) as waveform:
        assert waveform.size == (320, 128)
        data = np.asarray(waveform.convert("RGB"))
    assert np.count_nonzero(data[:, :, 1] > 70) > 0


def test_luma_waveform_preview_rejects_invalid_input():
    from timeline import build_luma_waveform_preview

    for payload, width, height in (
        (b"", 640, 256), (b"not an image", 640, 256),
        (b"x", 32, 256), (b"x", 640, 1200), (b"x", 640.5, 256),
    ):
        try:
            build_luma_waveform_preview(payload, width, height)
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid waveform inputs must be rejected")

def test_vectorscope_preview_renders_requested_dimensions():
    import io
    import numpy as np
    from PIL import Image
    from timeline import build_vectorscope_preview

    pixels = np.zeros((12, 12, 3), dtype=np.uint8)
    pixels[:4] = (255, 0, 0)
    pixels[4:8] = (0, 255, 0)
    pixels[8:] = (0, 0, 255)
    buffer = io.BytesIO()
    Image.fromarray(pixels, "RGB").save(buffer, format="PNG")

    result = build_vectorscope_preview(buffer.getvalue(), 256)
    with Image.open(io.BytesIO(result)) as scope:
        assert scope.size == (256, 256)
        data = np.asarray(scope.convert("RGB"))
    assert np.count_nonzero(data[:, :, 1] > 55) > 0


def test_vectorscope_preview_rejects_invalid_input():
    from timeline import build_vectorscope_preview

    for payload, size in ((b"", 320), (b"bad image", 320), (b"x", 64), (b"x", 1025), (b"x", 320.5)):
        try:
            build_vectorscope_preview(payload, size)
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid vectorscope inputs must be rejected")

def test_rgb_parade_preview_renders_three_channel_panels():
    import io
    import numpy as np
    from PIL import Image
    from timeline import build_rgb_parade_preview

    pixels = np.zeros((12, 24, 3), dtype=np.uint8)
    pixels[:, :, 0] = 220
    pixels[:, :, 1] = 128
    pixels[:, :, 2] = 32
    buffer = io.BytesIO()
    Image.fromarray(pixels, "RGB").save(buffer, format="PNG")

    result = build_rgb_parade_preview(buffer.getvalue(), 300, 128)
    with Image.open(io.BytesIO(result)) as parade:
        assert parade.size == (300, 128)
        data = np.asarray(parade.convert("RGB"))
    assert np.count_nonzero(data[:, :100, 0] > 0) > 0
    assert np.count_nonzero(data[:, 100:200, 1] > 0) > 0
    assert np.count_nonzero(data[:, 200:, 2] > 0) > 0


def test_rgb_parade_preview_rejects_invalid_input():
    from timeline import build_rgb_parade_preview

    for payload, width, height in (
        (b"", 640, 256), (b"bad image", 640, 256),
        (b"x", 128, 256), (b"x", 640, 32), (b"x", 640.5, 256),
    ):
        try:
            build_rgb_parade_preview(payload, width, height)
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid RGB parade inputs must be rejected")

def test_video_color_filter_validates_and_builds_adjustments():
    import pytest
    from timeline import build_video_color_filter

    assert build_video_color_filter() is None
    assert build_video_color_filter(0.1, 1.2, 1.3, 0.9) == (
        "eq=brightness=0.10000:contrast=1.20000:saturation=1.30000:gamma=0.90000"
    )
    for values in (
        (1.1, 1.0, 1.0, 1.0),
        (0.0, 2.1, 1.0, 1.0),
        (0.0, 1.0, 3.1, 1.0),
        (0.0, 1.0, 1.0, 0.05),
        (float("nan"), 1.0, 1.0, 1.0),
        (0.0, float("inf"), 1.0, 1.0),
    ):
        with pytest.raises(ValueError):
            build_video_color_filter(*values)


def test_build_clip_video_filter_combines_base_global_and_clip_adjustments():
    from timeline import build_clip_video_filter

    assert build_clip_video_filter("scale=1280:720") == "scale=1280:720"
    assert build_clip_video_filter("scale=1280:720", "eq=brightness=0.1", "eq=saturation=1.2") == (
        "scale=1280:720,eq=brightness=0.1,eq=saturation=1.2"
    )


def test_build_clip_video_filter_rejects_empty_filters():
    import pytest
    from timeline import build_clip_video_filter

    for args in (("", None, None), ("scale=1:1", "", None), ("scale=1:1", None, "  ")):
        with pytest.raises(ValueError):
            build_clip_video_filter(*args)


def test_video_color_presets_return_independent_valid_values():
    import pytest
    from timeline import get_video_color_preset, build_video_color_filter

    expected = {"Neutral", "High Contrast", "Soft", "Vivid", "Desaturated", "Black & White"}
    for name in expected:
        preset = get_video_color_preset(name)
        assert set(preset) == {"brightness", "contrast", "saturation", "gamma"}
        build_video_color_filter(**preset)
    preset = get_video_color_preset("Vivid")
    preset["saturation"] = 0.0
    assert get_video_color_preset("Vivid")["saturation"] == 1.35
    with pytest.raises(ValueError):
        get_video_color_preset("Unknown")


def test_video_color_balance_filter_builds_temperature_and_tint():
    import pytest
    from timeline import build_video_color_balance_filter

    assert build_video_color_balance_filter() is None
    warm = build_video_color_balance_filter(40, 0)
    assert warm.startswith("colorbalance=") and "rs=0.10000" in warm and "bs=-0.10000" in warm
    magenta = build_video_color_balance_filter(0, 40)
    assert "gs=-0.10000" in magenta
    for values in ((101, 0), (0, -101), (float("nan"), 0), (0, float("inf"))):
        with pytest.raises(ValueError):
            build_video_color_balance_filter(*values)


def test_validate_cube_lut_accepts_valid_small_cube():
    from timeline import validate_cube_lut

    data = b"TITLE \"Identity\"\nLUT_3D_SIZE 2\n" + b"".join(
        f"{r} {g} {b}\n".encode()
        for r in (0, 1) for g in (0, 1) for b in (0, 1)
    )
    result = validate_cube_lut(data)
    assert result["size"] == 2
    assert result["entries"] == 8


def test_validate_cube_lut_rejects_bad_headers_rows_and_values():
    import pytest
    from timeline import validate_cube_lut

    invalid = (
        b"", b"0 0 0\n", b"LUT_3D_SIZE 2\n0 0 0\n",
        b"LUT_3D_SIZE 66\n", b"LUT_3D_SIZE 2\n" + b"nan 0 0\n" * 8,
        b"LUT_3D_SIZE 2\n" + b"0 0 0\n" * 9,
    )
    for data in invalid:
        with pytest.raises(ValueError):
            validate_cube_lut(data)


def test_build_lut3d_filter_quotes_and_validates_path():
    import pytest
    from timeline import build_lut3d_filter

    assert build_lut3d_filter("/tmp/lut.cube") == "lut3d=file='/tmp/lut.cube'"
    with pytest.raises(ValueError):
        build_lut3d_filter("/tmp/bad,lut.cube")


def test_video_color_filters_execute_in_ffmpeg(tmp_path):
    import subprocess
    import pytest
    imageio_ffmpeg = pytest.importorskip("imageio_ffmpeg")
    from timeline import (
        build_video_color_filter,
        build_video_color_balance_filter,
        build_lut3d_filter,
        build_video_transform_filter,
        build_video_reframe_filter,
        build_export_canvas_filter,
    )

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    cube_path = tmp_path / "identity lut.cube"
    cube_rows = "".join(
        f"{r} {g} {b}\n"
        for r in (0, 1) for g in (0, 1) for b in (0, 1)
    )
    cube_path.write_text("LUT_3D_SIZE 2\n" + cube_rows, encoding="utf-8")
    for width, height in ((1280, 720), (1920, 1080), (720, 1280), (1080, 1920), (1080, 1080), (1080, 1350)):
        filters = [
            build_video_transform_filter(90, True, False),
            build_export_canvas_filter(width, height),
            build_video_reframe_filter(0.8, 0.2, -0.2, width, height),
            build_video_color_filter(0.05, 1.1, 1.2, 0.95),
            build_video_color_balance_filter(25, -10),
            build_lut3d_filter(str(cube_path)),
        ]
        filter_chain = ",".join(item for item in filters if item)
        result = subprocess.run(
            [
                ffmpeg, "-hide_banner", "-loglevel", "error", "-f", "lavfi",
                "-i", "color=c=red:s=32x32:d=0.1", "-vf", filter_chain,
                "-frames:v", "1", "-f", "null", "-",
            ],
            capture_output=True, timeout=30,
        )
        assert result.returncode == 0, result.stderr.decode("utf-8", "replace")


def test_video_transform_filter_rotation_and_flips():
    import pytest
    from timeline import build_video_transform_filter

    assert build_video_transform_filter() is None
    assert build_video_transform_filter(90) == "transpose=clock"
    assert build_video_transform_filter(180) == "hflip,vflip"
    assert build_video_transform_filter(270, True) == "transpose=cclock,hflip"
    assert build_video_transform_filter(0, False, True) == "vflip"
    for rotation in (-90, 45, 360):
        with pytest.raises(ValueError):
            build_video_transform_filter(rotation)
    with pytest.raises(ValueError):
        build_video_transform_filter(0, 1, False)


def test_video_reframe_filter_zoom_and_pan():
    import pytest
    from timeline import build_video_reframe_filter

    assert build_video_reframe_filter() is None
    crop = build_video_reframe_filter(1.5, 0.5, -0.5)
    assert crop.startswith("scale=trunc(iw*1.50000/2)*2:trunc(ih*1.50000/2)*2,crop=1280:720:")
    assert "0.5+0.50000*0.5" in crop
    zoom_out = build_video_reframe_filter(0.75, -0.5, 0.5)
    assert "pad=1280:720" in zoom_out
    for args in ((0.4, 0, 0), (2.6, 0, 0), (1.2, 1.1, 0), (1.2, 0, -1.1), (1.2, 0, 0, 0, 720)):
        with pytest.raises(ValueError):
            build_video_reframe_filter(*args)


def test_build_export_canvas_filter_validates_portrait_landscape_and_square():
    import pytest
    from timeline import build_export_canvas_filter

    assert build_export_canvas_filter(1280, 720) == (
        "scale=1280:720:force_original_aspect_ratio=decrease,"
        "pad=1280:720:(ow-iw)/2:(oh-ih)/2,fps=30"
    )
    assert "scale=720:1280" in build_export_canvas_filter(720, 1280)
    assert "scale=1920:1080" in build_export_canvas_filter(1920, 1080)
    assert "scale=1080:1920" in build_export_canvas_filter(1080, 1920)
    assert "scale=1080:1080" in build_export_canvas_filter(1080, 1080)
    for args in ((63, 720), (1280, 4097), (1279, 720), (1280, 720, 0), (1280, 720, 121)):
        with pytest.raises(ValueError):
            build_export_canvas_filter(*args)


def test_animated_reframe_filter_builds_frame_accurate_motion_expression():
    from timeline import build_animated_reframe_filter
    filt=build_animated_reframe_filter(1.0,1.4,0.0,0.5,0.0,-0.25,1920,1080,4.0,30)
    assert filt.startswith("zoompan=z='1.00000+(0.40000)*(min(max(on/119,0),1))'")
    assert ":d=1:s=1920x1080:fps=30" in filt


def test_animated_reframe_filter_supports_easing_curves():
    from timeline import build_animated_reframe_filter
    linear=build_animated_reframe_filter(duration=2, fps=30, easing="linear")
    ease_in=build_animated_reframe_filter(duration=2, fps=30, easing="ease-in")
    ease_out=build_animated_reframe_filter(duration=2, fps=30, easing="ease-out")
    ease_both=build_animated_reframe_filter(duration=2, fps=30, easing="ease-in-out")
    assert "min(max(on/59,0),1)" in linear
    assert "pow(1-" in ease_out
    assert "if(lt(" in ease_both
    assert "*(" in ease_in

def test_animated_reframe_filter_validates_ranges():
    import pytest
    from timeline import build_animated_reframe_filter
    for args in ((0.4,1.2),(1,2.6),(1,1.2,2,0),(1,1.2,0,0,0,0,127,720),(1,1.2,0,0,0,0,128,720,5,0)):
        with pytest.raises(ValueError): build_animated_reframe_filter(*args)


def test_video_fade_filter_builds_in_and_out():
    from timeline import build_video_fade_filter
    assert build_video_fade_filter(6,1.0,2.0) == "fade=t=in:st=0:d=1.00000,fade=t=out:st=4.00000:d=2.00000:alpha=0"
    assert build_video_fade_filter(3,0,0) == ""

def test_video_fade_filter_rejects_invalid_duration():
    import pytest
    from timeline import build_video_fade_filter
    for vals in ((0,0,0),(-2,1,1),(4,5,0),(4,0,5),(4,2,3),(4,float('nan'),0)):
        with pytest.raises(ValueError): build_video_fade_filter(*vals)



def test_xfade_transition_filter_builds_supported_effects():
    from timeline import build_xfade_transition_filter
    assert build_xfade_transition_filter("fade", 0.5, 2.25) == "xfade=transition=fade:duration=0.500:offset=2.250"
    for effect in ("dissolve", "wipeleft", "slideup", "circleopen", "smoothright", "fadeblack", "pixelize"):
        assert f"transition={effect}" in build_xfade_transition_filter(effect, 0.4, 1.0)


def test_xfade_transition_filter_rejects_unsupported_and_invalid_values():
    import pytest
    from timeline import build_xfade_transition_filter
    for args in (("not-a-transition", 0.5, 1), ("fade", 0, 1),
                 ("fade", float("nan"), 1), ("fade", 0.5, -1),
                 ("fade", 0.5, float("inf"))):
        with pytest.raises(ValueError):
            build_xfade_transition_filter(*args)


def test_title_overlay_validation_accepts_valid_config():
    from timeline import validate_title_overlay
    result = validate_title_overlay("Hello", 1, 4, 10, 64, 80, "bottom")
    assert result["text"] == "Hello" and result["font_size"] == 64
    assert result["start"] == 1 and result["end"] == 4 and result["position"] == "bottom"


def test_title_overlay_validation_rejects_bad_config():
    import pytest
    from timeline import validate_title_overlay
    for args in (("", 1, 4, 10), ("x", -1, 4, 10), ("x", 4, 4, 10),
                 ("x", 1, 11, 10), ("x", 1, 4, 10, 201), ("x", 1, 4, 10, 48, 101),
                 ("x", 1, 4, 10, 48, 100, "bad"), ("x", 1, 4, 10, 7)):
        with pytest.raises(ValueError):
            validate_title_overlay(*args)


def test_srt_conversion_produces_ass_dialogue_and_style():
    srt = "1\n00:00:01,000 --> 00:00:02,500\nHello world"
    ass = srt_to_ass_content(srt, font_size=40, position="bottom", duration=3)
    assert "Style: Default,Arial,40" in ass
    assert "Dialogue: 0,0:00:01.00,0:00:02.50" in ass
    assert "Hello world" in ass


def test_srt_conversion_rejects_bad_time_or_overrun():
    bad = "1\n00:00:03,000 --> 00:00:02,000\nBad cue"
    try:
        srt_to_ass_content(bad, duration=4)
    except ValueError:
        pass
    else:
        raise AssertionError("Invalid subtitle timing should be rejected")
    over = "1\n00:00:01,000 --> 00:00:05,000\nOverrun"
    try:
        srt_to_ass_content(over, duration=4)
    except ValueError:
        pass
    else:
        raise AssertionError("Subtitle exceeding duration should be rejected")


def test_srt_offset_shifts_cues_and_clamps_to_zero():
    srt = "1\n00:00:01,000 --> 00:00:02,000\nHello"
    shifted = srt_to_ass_content(srt, duration=5, offset=1.5)
    assert "Dialogue: 0,0:00:02.50,0:00:03.50" in shifted
    early = srt_to_ass_content(srt, duration=5, offset=-1.5)
    assert "Dialogue: 0,0:00:00.00,0:00:00.50" in early


def test_srt_ass_resolution_is_customizable_and_validated():
    import pytest
    from timeline import srt_to_ass_content
    srt = "1\n00:00:00,000 --> 00:00:01,000\nResolution"
    ass = srt_to_ass_content(srt, duration=2, play_res_x=720, play_res_y=1280)
    assert "PlayResX: 720" in ass and "PlayResY: 1280" in ass
    with pytest.raises(ValueError): srt_to_ass_content(srt, duration=2, play_res_x=9000, play_res_y=1280)


def test_srt_ass_color_options_and_validation():
    import pytest
    from timeline import srt_to_ass_content
    srt = "1\n00:00:00,000 --> 00:00:01,000\nColor"
    ass=srt_to_ass_content(srt,duration=2,primary_color="#12AB34",outline_color="#FF0080")
    assert "&H0034AB12" in ass and "&H008000FF" in ass
    with pytest.raises(ValueError): srt_to_ass_content(srt,duration=2,primary_color="red")


def test_srt_bold_style_option():
    from timeline import srt_to_ass_content
    srt = "1\n00:00:00,000 --> 00:00:01,000\nBold"
    assert ",1,0,0,0,100,100" in srt_to_ass_content(srt,duration=2,bold=True)
    assert ",0,0,0,0,100,100" in srt_to_ass_content(srt,duration=2,bold=False)


def test_srt_outline_shadow_controls():
    import pytest
    from timeline import srt_to_ass_content
    srt = "1\n00:00:00,000 --> 00:00:01,000\nOutline"
    ass=srt_to_ass_content(srt,duration=2,outline_width=5,shadow=3)
    assert ",1,5,3,2,60,60,45" in ass
    with pytest.raises(ValueError): srt_to_ass_content(srt,duration=2,outline_width=11)


def test_srt_text_escapes_ass_override_sequences():
    from timeline import srt_to_ass_content
    srt = "1\n00:00:00,000 --> 00:00:01,000\n\\N {\\an7} safe"
    ass = srt_to_ass_content(srt, duration=2)
    assert "\\\\N" in ass
    assert "\\{\\\\an7\\}" in ass
    assert "safe" in ass


def test_srt_subtitle_outline_and_shadow_range_validation():
    import pytest
    from timeline import srt_to_ass_content
    srt = "1\n00:00:00,000 --> 00:00:01,000\nTest"
    for outline, shadow in ((-1, 0), (0, -1), (10, 11), (11, 0)):
        with pytest.raises(ValueError):
            srt_to_ass_content(srt, duration=2, outline_width=outline, shadow=shadow)


def test_subtitle_ass_burn_in_executes_with_ffmpeg(tmp_path):
    import subprocess
    import pytest
    imageio_ffmpeg = pytest.importorskip("imageio_ffmpeg")
    from timeline import srt_to_ass_content

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    filters = subprocess.run([ffmpeg, "-hide_banner", "-filters"], capture_output=True, text=True, timeout=30)
    if " subtitles " not in (filters.stdout or "") and " subtitles" not in (filters.stdout or ""):
        pytest.skip("Bundled FFmpeg does not include the subtitles filter")

    ass_path = tmp_path / "ZENITH subtitle integration.ass"
    ass_path.write_text(
        srt_to_ass_content("1\n00:00:00,000 --> 00:00:00,800\nSubtitle integration", duration=1),
        encoding="utf-8",
    )
    escaped_path = str(ass_path).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")
    result = subprocess.run(
        [
            ffmpeg, "-hide_banner", "-loglevel", "error", "-f", "lavfi",
            "-i", "color=c=black:s=320x240:d=1:r=30",
            "-vf", f"subtitles=filename='{escaped_path}'",
            "-frames:v", "1", "-f", "null", "-",
        ],
        capture_output=True, timeout=30,
    )
    assert result.returncode == 0, result.stderr.decode("utf-8", "replace")


def test_xfade_transition_executes_with_ffmpeg(tmp_path):
    import subprocess
    import pytest
    imageio_ffmpeg = pytest.importorskip("imageio_ffmpeg")
    from timeline import build_xfade_transition_filter

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    filters = subprocess.run([ffmpeg, "-hide_banner", "-filters"], capture_output=True, text=True, timeout=30)
    if " xfade " not in (filters.stdout or "") and " xfade" not in (filters.stdout or ""):
        pytest.skip("Bundled FFmpeg does not include xfade filter")

    output = tmp_path / "transition integration.mp4"
    filtergraph = f"[0:v][1:v]{build_xfade_transition_filter('fade',0.2,0.8)}[v]"
    result = subprocess.run(
        [
            ffmpeg, "-hide_banner", "-loglevel", "error", "-f", "lavfi",
            "-i", "color=c=red:s=320x240:d=1:r=30",
            "-f", "lavfi", "-i", "color=c=blue:s=320x240:d=1:r=30",
            "-filter_complex", filtergraph, "-map", "[v]", "-t", "1.8",
            "-pix_fmt", "yuv420p", "-c:v", "libx264", "-y", str(output),
        ],
        capture_output=True, timeout=60,
    )
    assert result.returncode == 0, result.stderr.decode("utf-8", "replace")
    assert output.exists() and output.stat().st_size > 0



def test_animated_title_overlay_executes_with_ffmpeg(tmp_path):
    import subprocess
    import pytest
    imageio_ffmpeg = pytest.importorskip("imageio_ffmpeg")
    from PIL import Image

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    title_png = tmp_path / "title card.png"
    Image.new("RGBA", (160, 60), (255, 255, 255, 220)).save(title_png)
    output = tmp_path / "title overlay integration.mp4"
    graph = (
        "[1:v]format=rgba,setpts=PTS-STARTPTS,"
        "fade=t=in:st=0:d=0.3:alpha=1[tit];"
        "[0:v][tit]overlay=x='if(lt(t,0.3),320*(1-min(max(t/0.3,0),1)),0)':"
        "y=90:enable='between(t,0,1)':eof_action=repeat[v]"
    )
    result = subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error", "-f", "lavfi",
         "-i", "color=c=black:s=320x240:d=1.2:r=30", "-loop", "1", "-i", str(title_png),
         "-filter_complex", graph, "-map", "[v]", "-t", "1.2", "-c:v", "libx264",
         "-pix_fmt", "yuv420p", "-y", str(output)],
        capture_output=True, timeout=60,
    )
    assert result.returncode == 0, result.stderr.decode("utf-8", "replace")
    assert output.exists() and output.stat().st_size > 0



def test_multitrack_audio_mix_renders_with_gain_fade_and_offset(tmp_path):
    import subprocess
    import pytest
    imageio_ffmpeg = pytest.importorskip("imageio_ffmpeg")
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    output = tmp_path / "audio mix integration.wav"
    graph = (
        "[0:a]volume=0.5,atrim=duration=1.5,asetpts=PTS-STARTPTS[a0];"
        "[1:a]afade=t=in:st=0:d=0.25,volume=0.35,"
        "adelay=500|500,apad,atrim=duration=1.5[a1];"
        "[a0][a1]amix=inputs=2:duration=longest:dropout_transition=0:normalize=0[out]"
    )
    result = subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
         "sine=frequency=440:duration=1.5:sample_rate=44100", "-f", "lavfi", "-i",
         "sine=frequency=880:duration=1:sample_rate=44100", "-filter_complex", graph,
         "-map", "[out]", "-t", "1.5", "-c:a", "pcm_s16le", "-y", str(output)],
        capture_output=True, timeout=60,
    )
    assert result.returncode == 0, result.stderr.decode("utf-8", "replace")
    assert output.exists() and output.stat().st_size > 10000
    probe = subprocess.run(
        [ffmpeg, "-hide_banner", "-i", str(output), "-f", "null", "-"],
        capture_output=True, timeout=30,
    )
    assert probe.returncode == 0



def test_multitrack_audio_mix_works_when_video_has_no_source_audio(tmp_path):
    import subprocess
    import pytest
    imageio_ffmpeg = pytest.importorskip("imageio_ffmpeg")
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    output = tmp_path / "external audio over silent video.mp4"
    graph = (
        "[1:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,"
        "asetpts=PTS-STARTPTS,volume=1[base];"
        "[2:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,"
        "pan=stereo|c0=1*c0|c1=1*c1,asetpts=PTS-STARTPTS,atrim=duration=1.0,"
        "volume='0.5*(1)':eval=frame,afade=t=in:st=0:d=0.2,"
        "adelay=500:all=1,apad,atrim=duration=1.5[track];"
        "[base][track]amix=inputs=2:duration=longest:dropout_transition=0:normalize=0[out]"
    )
    result = subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error",
         "-f", "lavfi", "-i", "color=c=black:s=320x240:r=30:d=1.5",
         "-f", "lavfi", "-t", "1.5", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100",
         "-f", "lavfi", "-i", "sine=frequency=660:duration=1:sample_rate=44100",
         "-filter_complex", graph, "-map", "0:v:0", "-map", "[out]",
         "-t", "1.5", "-c:v", "libx264", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "128k", "-y", str(output)],
        capture_output=True, timeout=60,
    )
    assert result.returncode == 0, result.stderr.decode("utf-8", "replace")
    assert output.exists() and output.stat().st_size > 10000
    probe = subprocess.run(
        [ffmpeg, "-hide_banner", "-i", str(output), "-f", "null", "-"],
        capture_output=True, timeout=30,
    )
    assert probe.returncode == 0


def test_audio_bus_effect_chain_executes_in_ffmpeg(tmp_path):
    import subprocess
    import pytest
    imageio_ffmpeg = pytest.importorskip("imageio_ffmpeg")
    from timeline import (
        build_audio_bus_space_filter,
        build_audio_bus_stereo_width_filter,
        build_audio_bus_balance_filter,
        build_audio_bus_mono_compatibility_filter,
    )
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    output = tmp_path / "audio bus effects.wav"
    effects = [
        build_audio_bus_space_filter(True, 90, 0.25, 0.2),
        build_audio_bus_stereo_width_filter(True, 1.1),
        build_audio_bus_balance_filter(True, 0.1),
        build_audio_bus_mono_compatibility_filter(True),
    ]
    graph = "[0:a]" + ",".join(effects) + "[out]"
    result = subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
         "sine=frequency=440:duration=1.2:sample_rate=44100", "-filter_complex", graph,
         "-map", "[out]", "-t", "1.2", "-c:a", "pcm_s16le", "-y", str(output)],
        capture_output=True, timeout=60,
    )
    assert result.returncode == 0, result.stderr.decode("utf-8", "replace")
    assert output.exists() and output.stat().st_size > 10000

def test_voice_processing_chain_executes_in_ffmpeg(tmp_path):
    import subprocess
    import pytest
    imageio_ffmpeg = pytest.importorskip("imageio_ffmpeg")
    from timeline import (
        build_noise_gate_filter,
        build_parametric_eq_filter,
        build_voice_cleanup_filter,
        build_compressor_filter,
        build_limiter_filter,
    )

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    output = tmp_path / "voice processing chain.wav"
    effects = [
        build_voice_cleanup_filter(True, 80.0, 0.0),
        build_noise_gate_filter(True, -42.0, 4.0, 10.0, 250.0, -36.0, 2.0),
        build_parametric_eq_filter(True, low_freq=120.0, low_gain_db=1.5,
                                   mid_freq=1000.0, mid_gain_db=-1.0,
                                   high_freq=8000.0, high_gain_db=1.0),
        build_compressor_filter(True, -18.0, 3.0, 20.0, 250.0, 1.0, 2.0),
        build_limiter_filter(True, 0.95),
    ]
    graph = "[0:a]" + ",".join(effect for effect in effects if effect) + "[out]"
    result = subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
         "sine=frequency=440:duration=1.5:sample_rate=44100", "-filter_complex", graph,
         "-map", "[out]", "-t", "1.5", "-c:a", "pcm_s16le", "-y", str(output)],
        capture_output=True, timeout=60,
    )
    assert result.returncode == 0, result.stderr.decode("utf-8", "replace")
    assert output.exists() and output.stat().st_size > 10000

def test_voice_ducking_and_deesser_execute_in_ffmpeg(tmp_path):
    import subprocess
    import pytest
    imageio_ffmpeg = pytest.importorskip("imageio_ffmpeg")
    from timeline import build_voice_ducking_filter, build_deesser_filter

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    output = tmp_path / "ducked deessed voice.wav"
    ducking = build_voice_ducking_filter(True, -28.0, 6.0, 15.0, 350.0, 1.0)
    deesser = build_deesser_filter(True, 0.35, 0.5, 0.5)
    graph = f"[0:a][1:a]{ducking}[ducked];[ducked]{deesser}[out]"
    result = subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error",
         "-f", "lavfi", "-i", "sine=frequency=440:duration=1.5:sample_rate=44100",
         "-f", "lavfi", "-i", "sine=frequency=120:duration=1.5:sample_rate=44100",
         "-filter_complex", graph, "-map", "[out]", "-t", "1.5",
         "-c:a", "pcm_s16le", "-y", str(output)],
        capture_output=True, timeout=60,
    )
    assert result.returncode == 0, result.stderr.decode("utf-8", "replace")
    assert output.exists() and output.stat().st_size > 10000

def test_ffmpeg_rendered_stereo_pcm_is_analyzed_for_phase_risk():
    import subprocess
    import imageio_ffmpeg
    from timeline import analyze_stereo_phase_pcm

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    result = subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
         "aevalsrc=0.1*sin(2*PI*440*t)|-0.1*sin(2*PI*440*t):s=12000:d=0.5",
         "-ac", "2", "-ar", "12000", "-f", "s16le", "-"],
        capture_output=True, timeout=30,
    )
    assert result.returncode == 0, result.stderr.decode("utf-8", "replace")
    analysis = analyze_stereo_phase_pcm(result.stdout, 12000)
    assert analysis["correlation"] < -0.999
    assert analysis["mono_loss_db"] < -100
    assert analysis["risk"] == "high"

def test_two_pass_loudness_normalization_executes_in_ffmpeg(tmp_path):
    import subprocess
    import imageio_ffmpeg
    from timeline import parse_loudnorm_stats, build_two_pass_loudnorm_filter

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    source = "sine=frequency=440:duration=2:sample_rate=44100"
    measured = subprocess.run(
        [ffmpeg, "-hide_banner", "-nostats", "-f", "lavfi", "-i", source,
         "-af", "loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json",
         "-f", "null", "-"],
        capture_output=True, text=True, timeout=60,
    )
    assert measured.returncode == 0, measured.stderr
    stats = parse_loudnorm_stats(measured.stderr)
    second_pass = build_two_pass_loudnorm_filter(stats, -16.0, -1.5, 11.0)
    output = tmp_path / "normalized two pass.wav"
    rendered = subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", source,
         "-af", second_pass, "-c:a", "pcm_s16le", "-y", str(output)],
        capture_output=True, timeout=60,
    )
    assert rendered.returncode == 0, rendered.stderr.decode("utf-8", "replace")
    assert output.exists() and output.stat().st_size > 10000

def test_all_supported_scene_transitions_execute_in_ffmpeg():
    import subprocess
    import pytest
    imageio_ffmpeg = pytest.importorskip("imageio_ffmpeg")
    from timeline import build_xfade_transition_filter

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    transitions = (
        "fade", "dissolve", "wipeleft", "wiperight", "wipeup", "wipedown",
        "slideleft", "slideright", "slideup", "slidedown", "circleopen",
        "circleclose", "smoothleft", "smoothright", "smoothup", "smoothdown",
        "fadeblack", "fadewhite", "radial", "pixelize",
    )
    for transition in transitions:
        graph = f"[0:v][1:v]{build_xfade_transition_filter(transition, 0.2, 0.5)}[out]"
        result = subprocess.run(
            [ffmpeg, "-hide_banner", "-loglevel", "error",
             "-f", "lavfi", "-i", "color=c=red:s=64x64:r=25:d=1",
             "-f", "lavfi", "-i", "color=c=blue:s=64x64:r=25:d=1",
             "-filter_complex", graph, "-map", "[out]", "-f", "null", "-"],
            capture_output=True, timeout=30,
        )
        assert result.returncode == 0, (
            f"Transition {transition} failed: "
            + result.stderr.decode("utf-8", "replace")
        )

def test_three_scene_sequential_crossfades_render_with_ffmpeg(tmp_path):
    import subprocess
    import pytest
    imageio_ffmpeg = pytest.importorskip("imageio_ffmpeg")
    from timeline import build_transition_plan, build_xfade_transition_filter

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    plan = build_transition_plan([1.5, 1.5, 1.5], 0.2)
    assert plan["offsets"] == [1.3, 2.6]
    assert plan["total_duration"] == pytest.approx(4.1)

    graph = (
        f"[0:v][1:v]{build_xfade_transition_filter('fade', plan['duration'], plan['offsets'][0])}[v1];"
        f"[v1][2:v]{build_xfade_transition_filter('wipeleft', plan['duration'], plan['offsets'][1])}[v]"
    )
    output = tmp_path / "three scene crossfades.mp4"
    result = subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error",
         "-f", "lavfi", "-i", "color=c=red:s=160x120:r=25:d=1.5",
         "-f", "lavfi", "-i", "color=c=green:s=160x120:r=25:d=1.5",
         "-f", "lavfi", "-i", "color=c=blue:s=160x120:r=25:d=1.5",
         "-filter_complex", graph, "-map", "[v]", "-t", "4.1",
         "-pix_fmt", "yuv420p", "-c:v", "libx264", "-y", str(output)],
        capture_output=True, timeout=60,
    )
    assert result.returncode == 0, result.stderr.decode("utf-8", "replace")
    assert output.exists() and output.stat().st_size > 0

def test_animated_reframe_easing_modes_render_with_ffmpeg(tmp_path):
    import subprocess
    import pytest
    imageio_ffmpeg = pytest.importorskip("imageio_ffmpeg")
    from timeline import build_animated_reframe_filter

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    for easing in ("linear", "ease-in", "ease-out", "ease-in-out"):
        output = tmp_path / f"animated reframe {easing}.mp4"
        motion = build_animated_reframe_filter(
            1.0, 1.35, -0.2, 0.25, 0.1, -0.15,
            width=160, height=120, duration=1.2, fps=25, easing=easing,
        )
        result = subprocess.run(
            [ffmpeg, "-hide_banner", "-loglevel", "error",
             "-f", "lavfi", "-i", "testsrc2=s=320x240:r=25:d=1.2",
             "-vf", motion, "-frames:v", "30", "-pix_fmt", "yuv420p",
             "-c:v", "libx264", "-y", str(output)],
            capture_output=True, timeout=60,
        )
        assert result.returncode == 0, (
            f"Easing {easing} failed: "
            + result.stderr.decode("utf-8", "replace")
        )
        assert output.exists() and output.stat().st_size > 0

def test_video_color_grading_chain_executes_in_ffmpeg(tmp_path):
    import subprocess
    import pytest
    imageio_ffmpeg = pytest.importorskip("imageio_ffmpeg")
    from timeline import (
        build_video_color_filter, build_video_color_balance_filter,
        build_clip_video_filter, build_export_canvas_filter,
    )

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    eq = build_video_color_filter(
        brightness=0.03, contrast=1.12, saturation=1.18, gamma=0.96,
    )
    balance = build_video_color_balance_filter(temperature=18, tint=-8)
    graph = build_clip_video_filter(
        build_export_canvas_filter(160, 120, 25), eq, balance,
    )
    output = tmp_path / "graded video.mp4"
    result = subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error",
         "-f", "lavfi", "-i", "testsrc2=s=320x240:r=25:d=1",
         "-vf", graph, "-frames:v", "25", "-pix_fmt", "yuv420p",
         "-c:v", "libx264", "-y", str(output)],
        capture_output=True, timeout=60,
    )
    assert result.returncode == 0, result.stderr.decode("utf-8", "replace")
    assert output.exists() and output.stat().st_size > 0



def test_transform_canvas_animated_reframe_color_chain_executes_with_ffmpeg(tmp_path):
    """Exercise rotation, export sizing, animated pan/zoom, and grading in one render."""
    import subprocess
    import pytest
    imageio_ffmpeg = pytest.importorskip("imageio_ffmpeg")
    from timeline import (
        build_animated_reframe_filter,
        build_export_canvas_filter,
        build_video_color_filter,
        build_video_transform_filter,
    )

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    transform = build_video_transform_filter(90, True, False)
    canvas = build_export_canvas_filter(160, 120, 25)
    motion = build_animated_reframe_filter(
        1.0, 1.3, -0.2, 0.25, 0.1, -0.15,
        width=160, height=120, duration=1.2, fps=25, easing="ease-in-out",
    )
    grade = build_video_color_filter(
        brightness=0.02, contrast=1.08, saturation=1.12, gamma=0.98,
    )
    graph = ",".join(part for part in (transform, canvas, motion, grade) if part)
    output = tmp_path / "combined transform motion grade.mp4"
    result = subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error",
         "-f", "lavfi", "-i", "testsrc2=s=320x240:r=25:d=1.2",
         "-vf", graph, "-frames:v", "30", "-pix_fmt", "yuv420p",
         "-c:v", "libx264", "-y", str(output)],
        capture_output=True, timeout=60,
    )
    assert result.returncode == 0, result.stderr.decode("utf-8", "replace")
    assert output.exists() and output.stat().st_size > 0



def test_three_scene_video_and_audio_crossfades_mux_in_sync_with_ffmpeg(tmp_path):
    """Render three scenes with matching video xfade and audio acrossfade chains."""
    import subprocess
    import pytest
    imageio_ffmpeg = pytest.importorskip("imageio_ffmpeg")
    from timeline import build_transition_plan, build_xfade_transition_filter

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    plan = build_transition_plan([1.5, 1.5, 1.5], 0.2)
    video_graph = (
        f"[0:v][1:v]{build_xfade_transition_filter('fade', plan['duration'], plan['offsets'][0])}[v1];"
        f"[v1][2:v]{build_xfade_transition_filter('wipeleft', plan['duration'], plan['offsets'][1])}[v]"
    )
    audio_graph = (
        f"[3:a][4:a]acrossfade=d={plan['duration']:.3f}:c1=tri:c2=tri[a1];"
        f"[a1][5:a]acrossfade=d={plan['duration']:.3f}:c1=tri:c2=tri[a]"
    )
    output = tmp_path / "three scene audio video synchronized.mp4"
    result = subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error",
         "-f", "lavfi", "-i", "color=c=red:s=160x120:r=25:d=1.5",
         "-f", "lavfi", "-i", "color=c=green:s=160x120:r=25:d=1.5",
         "-f", "lavfi", "-i", "color=c=blue:s=160x120:r=25:d=1.5",
         "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100:duration=1.5",
         "-f", "lavfi", "-i", "sine=frequency=660:sample_rate=44100:duration=1.5",
         "-f", "lavfi", "-i", "sine=frequency=880:sample_rate=44100:duration=1.5",
         "-filter_complex", video_graph + ";" + audio_graph,
         "-map", "[v]", "-map", "[a]", "-t", str(plan["total_duration"]),
         "-pix_fmt", "yuv420p", "-c:v", "libx264", "-c:a", "aac",
         "-movflags", "+faststart", "-y", str(output)],
        capture_output=True, timeout=90,
    )
    assert result.returncode == 0, result.stderr.decode("utf-8", "replace")
    assert output.exists() and output.stat().st_size > 10000
    probe = subprocess.run(
        [ffmpeg, "-hide_banner", "-i", str(output), "-f", "null", "-"],
        capture_output=True, timeout=30,
    )
    assert probe.returncode == 0



def test_audio_bus_space_width_balance_chain_executes_in_ffmpeg(tmp_path):
    """Run the audio-bus spatial chain on stereo test audio and inspect rendered PCM."""
    import subprocess
    import pytest
    imageio_ffmpeg = pytest.importorskip("imageio_ffmpeg")
    from timeline import (
        build_audio_bus_balance_filter,
        build_audio_bus_space_filter,
        build_audio_bus_stereo_width_filter,
    )

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    filters = [
        build_audio_bus_space_filter(True, delay_ms=75, decay=0.2, wet=0.15),
        build_audio_bus_stereo_width_filter(True, width=1.15),
        build_audio_bus_balance_filter(True, balance=-0.1),
    ]
    graph = ",".join(item for item in filters if item)
    output = tmp_path / "audio bus processed stereo.wav"
    result = subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error",
         "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100:duration=2",
         "-af", "pan=stereo|c0=c0|c1=c0," + graph,
         "-c:a", "pcm_s16le", "-y", str(output)],
        capture_output=True, timeout=60,
    )
    assert result.returncode == 0, result.stderr.decode("utf-8", "replace")
    assert output.exists() and output.stat().st_size > 100000
    pcm = subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error", "-i", str(output),
         "-f", "s16le", "-ac", "2", "-ar", "12000", "-"],
        capture_output=True, timeout=30,
    )
    assert pcm.returncode == 0, pcm.stderr.decode("utf-8", "replace")
    assert len(pcm.stdout) > 40000



def test_audio_bus_polarity_and_mono_compatibility_execute_in_ffmpeg(tmp_path):
    """Render channel polarity and mono fold-down and verify the resulting stereo PCM."""
    import subprocess
    import pytest
    imageio_ffmpeg = pytest.importorskip("imageio_ffmpeg")
    from timeline import (
        build_audio_bus_mono_compatibility_filter,
        build_audio_bus_polarity_filter,
    )

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    output = tmp_path / "polarity mono compatibility.wav"
    filters = [
        build_audio_bus_polarity_filter(True, invert_left=True, invert_right=False),
        build_audio_bus_mono_compatibility_filter(True),
    ]
    graph = ",".join(item for item in filters if item)
    result = subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error",
         "-f", "lavfi", "-i",
         "aevalsrc=sin(2*PI*440*t)|sin(2*PI*660*t):s=44100:d=2",
         "-af", graph, "-c:a", "pcm_s16le", "-y", str(output)],
        capture_output=True, timeout=60,
    )
    assert result.returncode == 0, result.stderr.decode("utf-8", "replace")
    assert output.exists() and output.stat().st_size > 100000
    probe = subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error", "-i", str(output),
         "-f", "s16le", "-ac", "2", "-ar", "12000", "-"],
        capture_output=True, timeout=30,
    )
    assert probe.returncode == 0, probe.stderr.decode("utf-8", "replace")
    assert len(probe.stdout) > 40000



def test_encoded_and_decoded_stereo_mix_retains_phase_risk_analysis(tmp_path):
    """Check that the analyzer can inspect the actual decoded AAC mix from an MP4 render."""
    import subprocess
    import pytest
    imageio_ffmpeg = pytest.importorskip("imageio_ffmpeg")
    from timeline import analyze_stereo_phase_pcm

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    rendered = tmp_path / "phase risk render.mp4"
    encode = subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
         "color=c=black:s=320x240:r=25:d=1",
         "-f", "lavfi", "-i",
         "aevalsrc=0.1*sin(2*PI*440*t)|-0.1*sin(2*PI*440*t):s=44100:d=1",
         "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "128k", "-y", str(rendered)],
        capture_output=True, timeout=60,
    )
    assert encode.returncode == 0, encode.stderr.decode("utf-8", "replace")
    assert rendered.exists() and rendered.stat().st_size > 10000
    decoded = subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error", "-i", str(rendered),
         "-vn", "-ac", "2", "-ar", "12000", "-f", "s16le", "-"],
        capture_output=True, timeout=30,
    )
    assert decoded.returncode == 0, decoded.stderr.decode("utf-8", "replace")
    analysis = analyze_stereo_phase_pcm(decoded.stdout, 12000)
    assert analysis["sample_frames"] > 8000
    assert analysis["risk"] == "high"
    assert analysis["correlation"] < -0.9



def test_final_audio_mix_loudness_and_true_peak_are_measured_after_encoding(tmp_path):
    """Measure integrated loudness and true peak from decoded AAC in a rendered MP4."""
    import json
    import re
    import subprocess
    import pytest
    imageio_ffmpeg = pytest.importorskip("imageio_ffmpeg")

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    output = tmp_path / "final mix loudness.mp4"
    source = "sine=frequency=997:sample_rate=48000:duration=3"
    rendered = subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
         "color=c=black:s=320x240:r=25:d=3",
         "-f", "lavfi", "-i", source,
         "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "192k", "-y", str(output)],
        capture_output=True, timeout=60,
    )
    assert rendered.returncode == 0, rendered.stderr.decode("utf-8", "replace")
    measured = subprocess.run(
        [ffmpeg, "-hide_banner", "-nostats", "-i", str(output),
         "-map", "0:a:0", "-af", "loudnorm=I=-14:TP=-1:LRA=11:print_format=json",
         "-f", "null", "-"],
        capture_output=True, text=True, timeout=60,
    )
    assert measured.returncode == 0, measured.stderr
    matches = re.findall(r"\{\s*\"input_i\".*?\}", measured.stderr, flags=re.DOTALL)
    assert matches, measured.stderr
    stats = json.loads(matches[-1])
    integrated = float(stats["input_i"])
    true_peak = float(stats["input_tp"])
    assert -40.0 < integrated < -5.0
    assert -20.0 < true_peak < 0.0



def test_final_mp4_contains_expected_video_and_stereo_audio_streams(tmp_path):
    """Probe a rendered delivery file and verify its essential video/audio streams."""
    import re
    import subprocess
    import pytest
    imageio_ffmpeg = pytest.importorskip("imageio_ffmpeg")

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    output = tmp_path / "delivery validation.mp4"
    rendered = subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error",
         "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=30:duration=2",
         "-f", "lavfi", "-i",
         "aevalsrc=0.08*sin(2*PI*440*t)|0.08*sin(2*PI*660*t):s=48000:d=2",
         "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "160k", "-ar", "48000",
         "-movflags", "+faststart", "-y", str(output)],
        capture_output=True, timeout=60,
    )
    assert rendered.returncode == 0, rendered.stderr.decode("utf-8", "replace")
    assert output.exists() and output.stat().st_size > 20000

    probe = subprocess.run(
        [ffmpeg, "-hide_banner", "-i", str(output), "-f", "null", "-"],
        capture_output=True, text=True, timeout=30,
    )
    metadata = probe.stderr
    assert "Video: h264" in metadata, metadata
    assert re.search(r"640x360", metadata), metadata
    assert "Audio: aac" in metadata, metadata
    assert re.search(r"48000 Hz, stereo", metadata), metadata
    assert re.search(r"Duration: 00:00:02", metadata), metadata


def test_final_mp4_decoded_video_frames_and_audio_samples_stay_in_sync(tmp_path):
    """Decode both final streams and verify their media lengths match the 2s timeline."""
    import subprocess
    import pytest
    imageio_ffmpeg = pytest.importorskip("imageio_ffmpeg")

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    output = tmp_path / "av sync delivery.mp4"
    rendered = subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error",
         "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=30:duration=2",
         "-f", "lavfi", "-i",
         "aevalsrc=0.06*sin(2*PI*440*t)|0.06*sin(2*PI*660*t):s=48000:d=2",
         "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "128k", "-ar", "48000",
         "-movflags", "+faststart", "-y", str(output)],
        capture_output=True, timeout=60,
    )
    assert rendered.returncode == 0, rendered.stderr.decode("utf-8", "replace")
    assert output.exists() and output.stat().st_size > 10000

    video = subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error", "-i", str(output),
         "-map", "0:v:0", "-f", "framemd5", "-"],
        capture_output=True, timeout=30,
    )
    assert video.returncode == 0, video.stderr.decode("utf-8", "replace")
    decoded_frames = [
        line for line in video.stdout.decode("utf-8", "replace").splitlines()
        if line and not line.startswith("#")
    ]
    assert len(decoded_frames) == 60

    audio = subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error", "-i", str(output),
         "-map", "0:a:0", "-ac", "2", "-ar", "48000",
         "-f", "s16le", "-acodec", "pcm_s16le", "-"],
        capture_output=True, timeout=30,
    )
    assert audio.returncode == 0, audio.stderr.decode("utf-8", "replace")
    decoded_audio_frames = len(audio.stdout) // (2 * 2)
    assert 94000 <= decoded_audio_frames <= 97000


def test_visual_overlay_width_uses_selected_export_canvas():
    from timeline import calculate_visual_overlay_width

    assert calculate_visual_overlay_width(1920, 25) == 480
    assert calculate_visual_overlay_width(1080, 25) == 270
    assert calculate_visual_overlay_width(720, 50) == 360
    assert calculate_visual_overlay_width(1080, 100) == 1080


def test_visual_overlay_width_rejects_invalid_dimensions():
    import pytest
    from timeline import calculate_visual_overlay_width

    for width, scale in ((0, 50), (-1, 50), (1080, 0), (1080, -10),
                         (float("inf"), 50), (1080, float("nan"))):
        with pytest.raises(ValueError):
            calculate_visual_overlay_width(width, scale)


def test_portrait_and_square_visual_overlays_render_at_canvas_relative_width(tmp_path):
    import subprocess
    import pytest
    imageio_ffmpeg = pytest.importorskip("imageio_ffmpeg")
    from timeline import calculate_visual_overlay_width

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    cases = ((1080, 1920, 25), (1080, 1080, 25), (720, 1280, 50))
    for index, (canvas_width, canvas_height, scale) in enumerate(cases):
        expected_width = calculate_visual_overlay_width(canvas_width, scale)
        output = tmp_path / f"overlay-{index}.png"
        result = subprocess.run(
            [ffmpeg, "-hide_banner", "-loglevel", "error",
             "-f", "lavfi", "-i", "color=c=white:s=640x360:d=0.1",
             "-vf", f"scale={expected_width}:-1", "-frames:v", "1",
             "-y", str(output)],
            capture_output=True, timeout=30,
        )
        assert result.returncode == 0, result.stderr.decode("utf-8", "replace")
        probe = subprocess.run(
            [ffmpeg, "-hide_banner", "-loglevel", "info", "-i", str(output),
             "-f", "null", "-"],
            capture_output=True, text=True, timeout=30,
        )
        metadata = probe.stderr
        import re
        dimensions = re.search(r"Video: png,.*?, (\d+)x(\d+)", metadata)
        assert dimensions, metadata
        rendered_width, rendered_height = map(int, dimensions.groups())
        assert rendered_width == expected_width, metadata
        assert abs(rendered_height - (expected_width * 360 / 640)) <= 0.5, metadata

def test_full_picture_titles_subtitles_and_multitrack_audio_render_together(tmp_path):
    """Exercise a synthetic final render with sequential visual and audio layers."""
    import subprocess
    import pytest
    imageio_ffmpeg = pytest.importorskip("imageio_ffmpeg")
    from timeline import srt_to_ass_content

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    base = tmp_path / "base.mp4"
    overlay = tmp_path / "visual.png"
    title = tmp_path / "title.png"
    subtitles = tmp_path / "captions.ass"
    output = tmp_path / "complete-composite.mp4"

    def run(args):
        result = subprocess.run(args, capture_output=True, timeout=90)
        assert result.returncode == 0, result.stderr.decode("utf-8", "replace")

    run([
        ffmpeg, "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=30:duration=2",
        "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100:duration=2",
        "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-shortest", "-y", str(base),
    ])
    run([
        ffmpeg, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
        "color=c=red:s=64x64:d=0.1", "-frames:v", "1", "-y", str(overlay),
    ])
    run([
        ffmpeg, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
        "color=c=white:s=180x40:d=0.1", "-frames:v", "1", "-y", str(title),
    ])
    srt = "1\n00:00:00,700 --> 00:00:01,500\nIntegrated subtitle\n"
    subtitles.write_text(
        srt_to_ass_content(srt, 18, "bottom", 2.0, 0.0, 320, 240),
        encoding="utf-8",
    )
    graph = (
        "[1:v]format=rgba,colorchannelmixer=aa=0.5[ov];"
        "[0:v][ov]overlay=x=12:y=12:eof_action=repeat:"
        "enable='between(t,0.4,1.6)'[v1];"
        "[2:v]format=rgba,colorchannelmixer=aa=0.8[ti];"
        "[v1][ti]overlay=x=(W-w)/2:y=H-70:"
        "enable='between(t,0.5,1.7)'[v2];"
        f"[v2]subtitles=filename='{subtitles.as_posix()}'[vout];"
        "[0:a]volume=0.5,aresample=44100[baseaudio];"
        "[3:a]aresample=44100,volume=0.35,afade=t=in:st=0:d=0.2,"
        "adelay=500|500,apad,atrim=duration=2[music];"
        "[baseaudio][music]amix=inputs=2:duration=longest:"
        "dropout_transition=0:normalize=0[aout]"
    )
    run([
        ffmpeg, "-hide_banner", "-loglevel", "error", "-i", str(base),
        "-loop", "1", "-i", str(overlay), "-loop", "1", "-i", str(title),
        "-f", "lavfi", "-i",
        "sine=frequency=880:sample_rate=44100:duration=1.2",
        "-filter_complex", graph, "-map", "[vout]", "-map", "[aout]",
        "-t", "2", "-c:v", "libx264", "-preset", "ultrafast",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k",
        "-ar", "44100", "-ac", "2", "-movflags", "+faststart",
        "-y", str(output),
    ])
    assert output.exists() and output.stat().st_size > 10000

    decoded_video = subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error", "-i", str(output),
         "-map", "0:v:0", "-f", "framemd5", "-"],
        capture_output=True, timeout=30,
    )
    assert decoded_video.returncode == 0, decoded_video.stderr.decode("utf-8", "replace")
    frame_lines = [
        line for line in decoded_video.stdout.decode("utf-8", "replace").splitlines()
        if line and not line.startswith("#")
    ]
    assert len(frame_lines) == 60

    decoded_audio = subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error", "-i", str(output),
         "-map", "0:a:0", "-ac", "2", "-ar", "44100",
         "-f", "s16le", "-acodec", "pcm_s16le", "-"],
        capture_output=True, timeout=30,
    )
    assert decoded_audio.returncode == 0, decoded_audio.stderr.decode("utf-8", "replace")
    audio_samples = len(decoded_audio.stdout) // (2 * 2)
    assert 86000 <= audio_samples <= 89000

def test_external_audio_mix_succeeds_when_video_source_has_no_audio(tmp_path):
    """The renderer's silent-base fallback must preserve externally supplied audio."""
    import subprocess
    import pytest
    imageio_ffmpeg = pytest.importorskip("imageio_ffmpeg")
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    output = tmp_path / "silent-video-with-music.mp4"

    result = subprocess.run(
        [
            ffmpeg, "-hide_banner", "-loglevel", "error",
            "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=30:duration=2",
            "-f", "lavfi", "-t", "2", "-i",
            "anullsrc=channel_layout=stereo:sample_rate=44100",
            "-f", "lavfi", "-i", "sine=frequency=880:sample_rate=44100:duration=1.2",
            "-filter_complex",
            "[1:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,asetpts=PTS-STARTPTS[base];"
            "[2:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,"
            "volume=0.35,adelay=500:all=1,apad,atrim=duration=2[track];"
            "[base][track]amix=inputs=2:duration=longest:dropout_transition=0:normalize=0[aout]",
            "-map", "0:v:0", "-map", "[aout]", "-t", "2",
            "-c:v", "libx264", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-ac", "2",
            "-y", str(output),
        ],
        capture_output=True, timeout=90,
    )
    assert result.returncode == 0, result.stderr.decode("utf-8", "replace")
    assert output.exists() and output.stat().st_size > 10000

    decoded_audio = subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error", "-i", str(output),
         "-map", "0:a:0", "-ac", "2", "-ar", "44100",
         "-f", "s16le", "-acodec", "pcm_s16le", "-"],
        capture_output=True, timeout=30,
    )
    assert decoded_audio.returncode == 0, decoded_audio.stderr.decode("utf-8", "replace")
    assert len(decoded_audio.stdout) > 100000
    assert any(decoded_audio.stdout)

def test_safe_file_suffix_only_returns_allowed_extensions():
    from download_utils import safe_file_suffix

    allowed = {".mp4", ".mov", ".mkv"}
    assert safe_file_suffix("clip.MOV", allowed, ".mp4") == ".mov"
    assert safe_file_suffix("../../outside.txt", allowed, ".mp4") == ".mp4"
    assert safe_file_suffix("bad.name/../../x", allowed, ".mp4") == ".mp4"


def test_save_bounded_fileobj_copies_in_chunks_and_restores_position(tmp_path):
    import io
    from download_utils import save_bounded_fileobj

    source = io.BytesIO(b"0123456789")
    source.seek(3)
    destination = tmp_path / "uploaded media.bin"
    total = save_bounded_fileobj(source, destination, max_bytes=10, chunk_size=3)
    assert total == 10
    assert destination.read_bytes() == b"0123456789"
    assert source.tell() == 3


def test_save_bounded_fileobj_rejects_oversize_and_cleans_partial_file(tmp_path):
    import io
    from download_utils import DownloadTooLargeError, save_bounded_fileobj

    source = io.BytesIO(b"0123456789")
    destination = tmp_path / "too large.bin"
    try:
        save_bounded_fileobj(source, destination, max_bytes=5, chunk_size=2)
        assert False, "Expected oversized upload to be rejected"
    except DownloadTooLargeError:
        pass
    assert not destination.exists()
    assert source.tell() == 0


def test_save_bounded_fileobj_rejects_empty_file(tmp_path):
    import io
    from download_utils import save_bounded_fileobj

    destination = tmp_path / "empty.bin"
    try:
        save_bounded_fileobj(io.BytesIO(b""), destination, max_bytes=5)
        assert False, "Expected empty upload to be rejected"
    except ValueError as exc:
        assert "empty" in str(exc).lower()
    assert not destination.exists()


def test_validate_audio_input_accepts_audio_stream_diagnostic(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import download_utils

    def fake_run(*args, **kwargs):
        return SimpleNamespace(
            stderr="Input #0, mp3, from 'voice.mp3':\\n  Stream #0:0: Audio: mp3, 44100 Hz, stereo",
            stdout="",
            returncode=1,
        )

    monkeypatch.setattr(download_utils.subprocess, "run", fake_run)
    assert download_utils.validate_audio_input("ffmpeg", tmp_path / "voice.mp3")


def test_validate_audio_input_rejects_video_only_or_invalid_file(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import download_utils

    def fake_run(*args, **kwargs):
        return SimpleNamespace(
            stderr="Input #0, mov, from 'silent.mp4':\\n  Stream #0:0: Video: h264",
            stdout="",
            returncode=1,
        )

    monkeypatch.setattr(download_utils.subprocess, "run", fake_run)
    try:
        download_utils.validate_audio_input("ffmpeg", tmp_path / "silent.mp4")
        assert False, "Expected file without an audio stream to be rejected"
    except ValueError as exc:
        assert "no detectable audio stream" in str(exc).lower()


def test_save_streaming_response_enforces_size_limit_and_cleans_partial_file(tmp_path):
    from download_utils import DownloadTooLargeError, save_streaming_response

    class FakeResponse:
        def __init__(self, chunks):
            self.chunks = chunks

        def iter_content(self, chunk_size):
            yield from self.chunks

    destination = tmp_path / "oversized.mp4"
    try:
        save_streaming_response(
            FakeResponse([b"a" * 4, b"b" * 4, b"c" * 4]),
            destination,
            max_bytes=10,
            chunk_size=4,
        )
        assert False, "Expected oversized download to be rejected"
    except DownloadTooLargeError:
        pass
    assert not destination.exists()


def test_save_streaming_response_writes_bounded_download(tmp_path):
    from download_utils import save_streaming_response

    class FakeResponse:
        def iter_content(self, chunk_size):
            yield b"video"
            yield b""
            yield b"data"

    destination = tmp_path / "clip.mp4"
    total = save_streaming_response(FakeResponse(), destination, max_bytes=20)
    assert total == 9
    assert destination.read_bytes() == b"videodata"


def test_save_streaming_response_rejects_empty_response(tmp_path):
    from download_utils import save_streaming_response

    class FakeResponse:
        def iter_content(self, chunk_size):
            yield b""
            yield b""

    destination = tmp_path / "empty.mp4"
    try:
        save_streaming_response(FakeResponse(), destination, max_bytes=20)
        assert False, "Expected empty download to be rejected"
    except ValueError as exc:
        assert "empty" in str(exc).lower()
    assert not destination.exists()


def test_validate_output_file_accepts_nonempty_file_and_returns_size(tmp_path):
    from download_utils import validate_output_file

    output = tmp_path / "render.mp4"
    output.write_bytes(b"mp4-data")
    assert validate_output_file(output) == len(b"mp4-data")


def test_validate_output_file_rejects_empty_file(tmp_path):
    from download_utils import validate_output_file

    output = tmp_path / "empty.mp4"
    output.write_bytes(b"")
    try:
        validate_output_file(output)
    except ValueError as exc:
        assert "empty" in str(exc).lower()
    else:
        raise AssertionError("Empty render output must be rejected")


def test_validate_output_file_rejects_missing_file(tmp_path):
    from download_utils import validate_output_file

    try:
        validate_output_file(tmp_path / "missing.mp4")
    except FileNotFoundError:
        pass
    else:
        raise AssertionError("Missing render output must be rejected")


def test_validate_output_file_decodes_render_with_ffmpeg(tmp_path, monkeypatch):
    import subprocess
    from download_utils import validate_output_file

    output = tmp_path / "render.mp4"
    output.write_bytes(b"nonempty")
    calls = []

    def fake_run(command, **kwargs):
        calls.append((command, kwargs))
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    assert validate_output_file(output, ffmpeg="/usr/bin/ffmpeg") == len(b"nonempty")
    assert calls[0][0][0] == "/usr/bin/ffmpeg"
    assert "-xerror" in calls[0][0]
    assert "-map" in calls[0][0] and "0:v:0" in calls[0][0]
    assert calls[0][1]["timeout"] == 900


def test_validate_output_file_rejects_ffmpeg_decode_errors(tmp_path, monkeypatch):
    import subprocess
    from download_utils import validate_output_file

    output = tmp_path / "broken.mp4"
    output.write_bytes(b"not-a-real-video")

    def fake_run(command, **kwargs):
        return subprocess.CompletedProcess(command, 1, stdout="", stderr="moov atom not found")

    monkeypatch.setattr(subprocess, "run", fake_run)
    try:
        validate_output_file(output, ffmpeg="ffmpeg")
    except ValueError as exc:
        assert "moov atom not found" in str(exc)
    else:
        raise AssertionError("Undecodable render output must be rejected")


def test_validate_output_file_reports_decode_timeout(tmp_path, monkeypatch):
    import subprocess
    from download_utils import validate_output_file

    output = tmp_path / "slow.mp4"
    output.write_bytes(b"nonempty")

    def fake_run(command, **kwargs):
        raise subprocess.TimeoutExpired(command, kwargs["timeout"])

    monkeypatch.setattr(subprocess, "run", fake_run)
    try:
        validate_output_file(output, ffmpeg="ffmpeg", timeout=12)
    except RuntimeError as exc:
        assert "validation timed out" in str(exc)
    else:
        raise AssertionError("A decode timeout must prevent output approval")



def test_validate_output_file_decodes_real_ffmpeg_mp4(tmp_path):
    import subprocess
    import pytest
    imageio_ffmpeg = pytest.importorskip("imageio_ffmpeg")
    from download_utils import validate_output_file

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    output = tmp_path / "synthetic-valid.mp4"
    rendered = subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
         "testsrc2=size=320x240:rate=24:duration=1", "-f", "lavfi", "-i",
         "sine=frequency=440:duration=1", "-c:v", "libx264", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-shortest", "-movflags", "+faststart", "-y", str(output)],
        capture_output=True, timeout=90,
    )
    assert rendered.returncode == 0, rendered.stderr.decode("utf-8", "replace")
    assert validate_output_file(output, ffmpeg=ffmpeg) == output.stat().st_size


def test_validate_output_file_rejects_real_corrupt_mp4(tmp_path):
    import pytest
    imageio_ffmpeg = pytest.importorskip("imageio_ffmpeg")
    from download_utils import validate_output_file

    corrupt = tmp_path / "corrupt.mp4"
    corrupt.write_bytes(b"this is not an mp4 container")
    with pytest.raises(ValueError, match="not valid or fully decodable"):
        validate_output_file(corrupt, ffmpeg=imageio_ffmpeg.get_ffmpeg_exe())


def test_validate_image_file_accepts_normal_image_and_reports_dimensions(tmp_path):
    from PIL import Image
    from download_utils import validate_image_file

    path = tmp_path / "normal.png"
    Image.new("RGB", (320, 240), "white").save(path)
    assert validate_image_file(path) == (320, 240)


def test_validate_image_file_rejects_excessive_pixel_dimensions(tmp_path):
    from PIL import Image
    from download_utils import validate_image_file

    path = tmp_path / "large_dimensions.png"
    Image.new("RGB", (100, 80), "white").save(path)
    try:
        validate_image_file(path, max_pixels=5000)
        assert False, "Expected excessive pixel dimensions to be rejected"
    except ValueError as exc:
        assert "pixel" in str(exc).lower()


def test_validate_image_file_rejects_invalid_image(tmp_path):
    from download_utils import validate_image_file

    path = tmp_path / "not_an_image.png"
    path.write_bytes(b"not an image")
    try:
        validate_image_file(path)
        assert False, "Expected invalid image to be rejected"
    except ValueError as exc:
        assert "invalid" in str(exc).lower()


def test_validate_image_fileobj_preserves_stream_position_and_checks_dimensions():
    import io
    from PIL import Image
    from download_utils import validate_image_fileobj

    encoded = io.BytesIO()
    Image.new("RGB", (160, 90), "white").save(encoded, format="PNG")
    encoded.seek(7)
    assert validate_image_fileobj(encoded) == (160, 90)
    assert encoded.tell() == 7


def test_validate_image_fileobj_rejects_excessive_dimensions_without_consuming_stream():
    import io
    from PIL import Image
    from download_utils import validate_image_fileobj

    encoded = io.BytesIO()
    Image.new("RGB", (100, 80), "white").save(encoded, format="PNG")
    encoded.seek(3)
    try:
        validate_image_fileobj(encoded, max_pixels=5000)
        assert False, "Expected excessive pixel dimensions to be rejected"
    except ValueError as exc:
        assert "pixel" in str(exc).lower()
    assert encoded.tell() == 3


def test_validate_image_fileobj_rejects_invalid_stream():
    import io
    from download_utils import validate_image_fileobj

    try:
        validate_image_fileobj(io.BytesIO(b"not an image"))
        assert False, "Expected invalid image stream to be rejected"
    except ValueError as exc:
        assert "invalid" in str(exc).lower()


def test_set_bounded_cache_item_evicts_oldest_and_refreshes_existing_key():
    from timeline import set_bounded_cache_item

    cache = {"first": [1], "second": [2], "third": [3]}
    set_bounded_cache_item(cache, "first", [10], max_entries=3)
    assert list(cache) == ["second", "third", "first"]
    assert cache["first"] == [10]
    set_bounded_cache_item(cache, "fourth", [4], max_entries=3)
    assert list(cache) == ["third", "first", "fourth"]
    assert "second" not in cache


def test_set_bounded_cache_item_validates_limit():
    import pytest
    from timeline import set_bounded_cache_item

    with pytest.raises(ValueError, match="positive integer"):
        set_bounded_cache_item({}, "x", [], max_entries=0)
    with pytest.raises(ValueError, match="positive integer"):
        set_bounded_cache_item({}, "x", [], max_entries=True)


def test_prune_cache_items_removes_deleted_media_entries():
    from timeline import prune_cache_items

    cache = {"asset-a": [0.1], "asset-b": [0.2], "asset-c": [0.3]}
    result = prune_cache_items(cache, {"asset-a", "asset-c"})
    assert result is cache
    assert list(cache) == ["asset-a", "asset-c"]


def test_prune_cache_items_handles_empty_active_media_set():
    from timeline import prune_cache_items

    cache = {"deleted": [0.5]}
    prune_cache_items(cache, set())
    assert cache == {}


def test_timeline_history_copies_nested_volume_points_but_keeps_media_reference():
    from timeline import push_timeline_history, undo_timeline_history

    media = object()
    state = {
        "audio": [{
            "name": "music.mp3",
            "source": media,
            "volume_points": [{"time": 1.0, "gain": 0.5}],
        }]
    }
    undo, redo = [], []
    push_timeline_history(undo, redo, state)

    # Mutating nested automation after the checkpoint must not rewrite history.
    state["audio"][0]["volume_points"][0]["gain"] = 1.8
    restored = undo_timeline_history(undo, redo, state)

    assert restored["audio"][0]["volume_points"] == [{"time": 1.0, "gain": 0.5}]
    assert restored["audio"][0]["source"] is media
    assert restored["audio"][0]["source"] is state["audio"][0]["source"]



def test_prune_track_widget_state_removes_only_deleted_track_keys():
    from timeline import prune_track_widget_state

    state = {
        "aud_gain_audio_a": 0.5,
        "aud_fi_audio_a": 1.0,
        "aud_gain_audio_b": 0.8,
        "visual_position_visual_a": "بالا راست",
        "visual_fade_visual_b": 0.4,
        "unrelated_setting": True,
    }

    removed = prune_track_widget_state(
        state,
        active_audio_ids={"audio_a"},
        active_visual_ids={"visual_a"},
    )

    assert removed == 2
    assert state == {
        "aud_gain_audio_a": 0.5,
        "aud_fi_audio_a": 1.0,
        "visual_position_visual_a": "بالا راست",
        "unrelated_setting": True,
    }


def test_prune_track_widget_state_handles_empty_timeline():
    from timeline import prune_track_widget_state

    state = {"aud_gain_audio_a": 0.5, "visual_position_visual_a": "بالا راست"}
    assert prune_track_widget_state(state, set(), set()) == 2
    assert state == {}



def test_prune_clip_widget_state_removes_only_deleted_clip_keys():
    from timeline import prune_clip_widget_state

    active_id = "b" * 32
    removed_id = "a" * 32
    state = {
        f"clip_lut_upload_{removed_id}": "old-lut",
        f"clip_grade_brightness_{removed_id}": 1.2,
        f"delete{removed_id}": True,
        f"tin{removed_id}": 0.2,
        f"timeline_pick_{active_id}": True,
        f"motion_sz_{active_id}": 1.4,
        "upload_music_asset": "keep-this",
        f"upload_{removed_id}": "unrelated-upload-state",
        "audio_bus_music_gain": 0.8,
        "unrelated_setting": "keep",
    }

    removed = prune_clip_widget_state(state, {active_id})

    assert removed == 4
    assert state == {
        f"timeline_pick_{active_id}": True,
        f"motion_sz_{active_id}": 1.4,
        "upload_music_asset": "keep-this",
        f"upload_{removed_id}": "unrelated-upload-state",
        "audio_bus_music_gain": 0.8,
        "unrelated_setting": "keep",
    }


def test_prune_clip_widget_state_handles_all_compact_clip_controls():
    from timeline import prune_clip_widget_state

    removed_id = "d" * 32
    active_id = "e" * 32
    state = {
        f"up{removed_id}": True,
        f"down{removed_id}": True,
        f"split{removed_id}": True,
        f"vstart{removed_id}": 1.0,
        f"nudge_start_1_{removed_id}": True,
        f"ripple_delete{removed_id}": True,
        f"duplicate_{removed_id}": True,
        f"snap_start_{removed_id}": True,
        f"clip_rotation_{removed_id}": 90,
        f"up{active_id}": True,
        f"clip_rotation_{active_id}": 0,
        f"upload_{removed_id}": "preserve",
        "upload_music_asset": "preserve",
        "update_status": "preserve",
    }

    removed = prune_clip_widget_state(state, {active_id})

    assert removed == 9
    assert state == {
        f"up{active_id}": True,
        f"clip_rotation_{active_id}": 0,
        f"upload_{removed_id}": "preserve",
        "upload_music_asset": "preserve",
        "update_status": "preserve",
    }


def test_prune_clip_widget_state_handles_empty_timeline():
    from timeline import prune_clip_widget_state

    removed_id = "c" * 32
    state = {f"delete{removed_id}": True, f"tin{removed_id}": 0.0, "unrelated_setting": 1}
    assert prune_clip_widget_state(state, set()) == 2
    assert state == {"unrelated_setting": 1}

def test_ffmpeg_has_audio_stream_detects_audio_stream_metadata():
    from timeline import ffmpeg_has_audio_stream

    assert ffmpeg_has_audio_stream(
        "Input #0, mp3: Duration: 00:00:10.00\\n"
        "  Stream #0:0: Audio: mp3, 44100 Hz, stereo"
    )


def test_ffmpeg_has_audio_stream_rejects_video_only_input():
    from timeline import ffmpeg_has_audio_stream

    assert not ffmpeg_has_audio_stream(
        "Input #0, mp4: Duration: 00:00:10.00\\n"
        "  Stream #0:0: Video: h264, yuv420p, 1920x1080"
    )


def test_ffmpeg_has_audio_stream_ignores_unrelated_audio_word():
    from timeline import ffmpeg_has_audio_stream

    assert not ffmpeg_has_audio_stream("Audio: mp3 is mentioned in an error summary")


def test_ffmpeg_has_audio_stream_handles_empty_diagnostics():
    from timeline import ffmpeg_has_audio_stream

    assert not ffmpeg_has_audio_stream("")

def test_calculate_unique_media_bytes_counts_video_audio_and_visual_assets_once():
    from timeline import calculate_unique_media_bytes

    video = [{"upload_id": "video-a", "size": 100}]
    audio = [{"upload_id": "audio-b", "size": 200}]
    visual = [
        {"upload_id": "video-a", "size": 100},
        {"upload_id": "image-c", "size": 300},
    ]

    assert calculate_unique_media_bytes(video, audio, visual) == 600


def test_calculate_unique_media_bytes_counts_legacy_items_without_upload_ids():
    from timeline import calculate_unique_media_bytes

    source = object()
    first = {"name": "clip.mp4", "size": 125, "source": source}
    duplicate = dict(first)

    assert calculate_unique_media_bytes([first], [duplicate]) == 125


def test_calculate_unique_media_bytes_ignores_negative_sizes():
    from timeline import calculate_unique_media_bytes

    assert calculate_unique_media_bytes(
        [{"upload_id": "bad", "size": -20}, {"upload_id": "ok", "size": 50}]
    ) == 50

