"""Timeline planning helpers used before rendering clips with FFmpeg."""
from __future__ import annotations

import math


def build_timeline_plan(clips: list[dict]) -> list[dict]:
    """Return clip/gap segments in timeline order; reject overlaps and invalid trims."""
    ordered = sorted(
        enumerate(clips),
        key=lambda pair: float(pair[1].get("start", 0.0)),
    )
    plan: list[dict] = []
    cursor = 0.0

    for clip_index, clip in ordered:
        start = float(clip.get("start", 0.0))
        trim_in = float(clip.get("trim_in", 0.0))
        trim_out = float(clip.get("trim_out", 0.0))
        if not all(math.isfinite(value) for value in (start, trim_in, trim_out)):
            raise ValueError("Timeline times must be finite numbers.")
        if start < 0 or trim_in < 0 or trim_out <= trim_in:
            raise ValueError(f"Invalid trim or start time for {clip.get('name', 'clip')}.")
        if start < cursor - 0.001:
            raise ValueError(
                f"Clip {clip.get('name', 'clip')} overlaps the previous clip. "
                "Move it later or shorten the previous clip."
            )

        gap = start - cursor
        if gap > 0.001:
            plan.append({"kind": "gap", "duration": gap, "start": cursor})
        duration = trim_out - trim_in
        plan.append({
            "kind": "clip",
            "clip_index": clip_index,
            "name": clip.get("name", "clip"),
            "start": start,
            "trim_in": trim_in,
            "duration": duration,
        })
        cursor = start + duration

    return plan
