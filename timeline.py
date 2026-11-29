"""Timeline planning helpers used before rendering clips with FFmpeg."""
from __future__ import annotations

import math



def calculate_visual_overlay_width(output_width: int, scale_percent: float) -> int:
    """Return a visual overlay width relative to the selected export canvas."""
    width, scale = float(output_width), float(scale_percent)
    if not math.isfinite(width) or not math.isfinite(scale) or width <= 0 or scale <= 0:
        raise ValueError("Output width and visual scale must be finite positive values.")
    return max(1, int(width * scale / 100))


def calculate_unique_media_bytes(*track_groups: list[dict]) -> int:
    """Count each imported media asset once across video, audio and visual tracks."""
    total = 0
    seen = set()
    for group in track_groups:
        for item in group or []:
            identity = item.get("upload_id")
            if identity is None:
                source = item.get("source")
                identity = (
                    "fallback",
                    str(item.get("name", "")),
                    int(item.get("size", 0) or 0),
                    id(source) if source is not None else id(item),
                )
            if identity in seen:
                continue
            seen.add(identity)
            total += max(0, int(item.get("size", 0) or 0))
    return total


def ffmpeg_has_video_stream(diagnostic: str) -> bool:
    """Return whether FFmpeg input diagnostics describe at least one video stream."""
    import re

    return any(
        "Stream #" in line and re.search(r"\bVideo:", line, re.IGNORECASE)
        for line in (diagnostic or "").splitlines()
    )



def ffmpeg_has_audio_stream(diagnostic: str) -> bool:
    """Return whether FFmpeg input diagnostics describe at least one audio stream."""
    import re

    return any(
        "Stream #" in line and re.search(r"\bAudio:", line, re.IGNORECASE)
        for line in (diagnostic or "").splitlines()
    )


def parse_ffmpeg_duration(stderr: str) -> float | None:
    """Extract the container duration reported by ffmpeg, or return None."""
    import re

    match = re.search(r"Duration:\s*(\d{2}):(\d{2}):(\d{2}(?:\.\d+)?)", stderr or "")
    if not match:
        return None
    hours, minutes, seconds = (float(part) for part in match.groups())
    duration = hours * 3600 + minutes * 60 + seconds
    return duration if math.isfinite(duration) and duration > 0 else None


def validate_trim_range(trim_in: float, trim_out: float, source_duration: float | None = None) -> dict:
    """Validate source-relative trim points and return a normalized duration."""
    trim_in, trim_out = float(trim_in), float(trim_out)
    if not all(math.isfinite(value) for value in (trim_in, trim_out)):
        raise ValueError("Trim points must be finite numbers.")
    if trim_in < 0 or trim_out <= trim_in:
        raise ValueError("Trim out must be greater than trim in, and trim in cannot be negative.")
    if source_duration is not None:
        source_duration = float(source_duration)
        if not math.isfinite(source_duration) or source_duration <= 0:
            raise ValueError("Source duration must be a finite positive number.")
        if trim_out > source_duration + 0.001:
            raise ValueError("Trim out exceeds the source media duration.")
    return {"trim_in": trim_in, "trim_out": trim_out, "duration": trim_out - trim_in}




def adjust_clip_edit(clip: dict, field: str, frame_delta: int, fps: float = 30.0) -> dict:
    """Nudge a trim edge or timeline start by whole frames, preserving a valid edit."""
    fps = float(fps)
    if not math.isfinite(fps) or fps <= 0:
        raise ValueError("Frame rate must be a finite positive number.")
    if field not in {"trim_in", "trim_out", "start"}:
        raise ValueError("Editable field must be trim_in, trim_out, or start.")
    if isinstance(frame_delta, bool) or int(frame_delta) != frame_delta:
        raise ValueError("Frame adjustment must be a whole number.")
    updated = dict(clip)
    step = int(frame_delta) / fps
    trim_in = float(updated.get("trim_in", 0.0))
    trim_out = float(updated.get("trim_out", updated.get("duration", 0.0)))
    start = float(updated.get("start", 0.0))
    source_duration = updated.get("source_duration")
    if field == "trim_in":
        trim_in = max(0.0, min(trim_in + step, trim_out - 1.0 / fps))
    elif field == "trim_out":
        upper = float(source_duration) if source_duration is not None else math.inf
        trim_out = max(trim_in + 1.0 / fps, min(trim_out + step, upper))
    else:
        start = max(0.0, start + step)
    if not all(math.isfinite(value) for value in (trim_in, trim_out, start)):
        raise ValueError("Clip edit values must be finite numbers.")
    updated.update({"trim_in": trim_in, "trim_out": trim_out, "start": start, "duration": trim_out - trim_in})
    return updated


def trim_timeline_clip(clips: list[dict], clip_id: str, edge: str, delta: float, fps: float = 30.0) -> list[dict]:
    """Trim one clip edge by a frame-snapped delta without mutating source clips."""
    delta, fps = float(delta), float(fps)
    if not math.isfinite(delta) or not math.isfinite(fps) or fps <= 0:
        raise ValueError("Trim delta and frame rate must be finite; frame rate must be positive.")
    if edge not in {"left", "right"}:
        raise ValueError("Trim edge must be left or right.")
    matches = [i for i, item in enumerate(clips) if str(item.get("clip_id", "")) == str(clip_id)]
    if len(matches) != 1:
        raise ValueError("The selected clip ID is missing or ambiguous.")
    updated = [dict(item) for item in clips]
    item = updated[matches[0]]
    trim_in, trim_out = float(item.get("trim_in", 0.0)), float(item.get("trim_out", item.get("duration", 0.0)))
    start = float(item.get("start", 0.0))
    step = round(delta * fps) / fps
    if edge == "left":
        step = min(max(step, -trim_in), trim_out - trim_in - 1.0 / fps)
        item["trim_in"] = round((trim_in + step) * fps) / fps
        item["start"] = round((start + step) * fps) / fps
    else:
        upper = item.get("source_duration")
        upper = float(upper) if upper is not None else trim_out
        step = min(max(step, trim_in + 1.0 / fps - trim_out), upper - trim_out)
        item["trim_out"] = round((trim_out + step) * fps) / fps
    item["duration"] = item["trim_out"] - item["trim_in"]
    if item["duration"] < 1.0 / fps - 1e-9:
        raise ValueError("A clip must retain at least one frame.")
    build_timeline_plan(updated)
    return updated


def adjust_timed_track(tracks: list[dict], index: int, mode: str, delta: float,
                       timeline_duration: float, fps: float = 30.0) -> list[dict]:
    """Move or trim one audio/visual lane item using frame-snapped timeline seconds."""
    delta, duration, fps = float(delta), float(timeline_duration), float(fps)
    if not all(math.isfinite(v) for v in (delta, duration, fps)) or duration <= 0 or fps <= 0:
        raise ValueError("Timeline edit values must be finite and positive.")
    if isinstance(index, bool) or int(index) != index or not 0 <= int(index) < len(tracks):
        raise ValueError("Track index is outside the available tracks.")
    if mode not in {"move", "trim_left", "trim_right"}:
        raise ValueError("Unsupported track edit mode.")
    updated = [dict(item) for item in tracks]
    item = updated[int(index)]
    start, raw_end = float(item.get("start", 0.0)), float(item.get("end", 0.0))
    end = raw_end if raw_end > 0 else duration
    if not math.isfinite(start) or not math.isfinite(end) or start < 0 or end <= start:
        raise ValueError("Track has an invalid time range.")
    step, frame = round(delta * fps) / fps, 1.0 / fps
    if mode == "move":
        new_start = min(max(0.0, start + step), max(0.0, duration - (end - start)))
        shift = round((new_start - start) * fps) / fps
        item["start"] = round(new_start * fps) / fps
        item["end"] = round(min(duration, end + shift) * fps) / fps
    elif mode == "trim_left":
        item["start"] = round(min(max(0.0, start + step), end - frame) * fps) / fps
        item["end"] = round(end * fps) / fps
    else:
        item["start"] = round(start * fps) / fps
        item["end"] = round(min(max(start + frame, end + step), duration) * fps) / fps
    if item["end"] - item["start"] < frame - 1e-9:
        raise ValueError("A track must retain at least one frame.")
    return updated

def build_volume_expression(points: list[dict], duration: float) -> str:
    """Build a safe FFmpeg time-based gain expression from local-time envelope points."""
    duration = float(duration)
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("Audio envelope duration must be finite and positive.")
    normalized = []
    for point in points or []:
        time_value = float(point.get("time", 0.0))
        gain_value = float(point.get("gain", 1.0))
        if not math.isfinite(time_value) or not math.isfinite(gain_value):
            raise ValueError("Audio envelope points must contain finite values.")
        if not 0 <= time_value <= duration or not 0 <= gain_value <= 2:
            raise ValueError("Audio envelope time or gain is outside the allowed range.")
        normalized.append((time_value, gain_value))
    normalized.sort(key=lambda pair: pair[0])
    if not normalized:
        return "1"
    if len(normalized) == 1:
        return f"{normalized[0][1]:.6f}"
    expression = f"{normalized[-1][1]:.6f}"
    for (t0, g0), (t1, g1) in reversed(list(zip(normalized, normalized[1:]))):
        if t1 <= t0:
            raise ValueError("Audio envelope points must have distinct times.")
        interpolation = f"({g0:.6f}+({g1-g0:.6f})*(t-{t0:.6f})/{t1-t0:.6f})"
        expression = f"if(lt(t,{t1:.6f}),{interpolation},{expression})"
    expression = f"if(lt(t,{normalized[0][0]:.6f}),{normalized[0][1]:.6f},{expression})"
    return expression




def estimate_audio_mix_peak(contributors: list[dict]) -> dict:
    """Conservative upper-bound estimate: sum each enabled track's peak after gain."""
    prepared = []
    for item in contributors:
        peak = float(item.get("peak", 0.0))
        gain = float(item.get("gain", 1.0))
        if not math.isfinite(peak) or not 0.0 <= peak <= 1.0:
            raise ValueError("Track peak must be finite and between 0 and 1.")
        if not math.isfinite(gain) or not 0.0 <= gain <= 2.0:
            raise ValueError("Track gain must be finite and between 0 and 2.")
        prepared.append(peak * gain)
    linear_peak = sum(prepared)
    dbfs = 20.0 * math.log10(max(linear_peak, 1e-6))
    return {
        "linear_peak": linear_peak,
        "dbfs": dbfs,
        "risk": "high" if linear_peak >= 1.0 else ("watch" if linear_peak >= 0.8 else "low"),
        "contributors": len(prepared),
    }



def estimate_audio_bus_peaks(contributors: list[dict], bus_settings: dict) -> dict:
    """Estimate conservative per-bus and combined peaks after track and bus gain."""
    allowed = ("music", "sfx", "ambience", "dialogue")
    settings = {}
    for bus in allowed:
        raw = (bus_settings or {}).get(bus, {})
        gain = float(raw.get("gain", 1.0))
        enabled = bool(raw.get("enabled", True))
        solo = bool(raw.get("solo", False))
        if not math.isfinite(gain) or not 0.0 <= gain <= 2.0:
            raise ValueError(f"Audio bus {bus} gain must be between 0 and 2.")
        settings[bus] = {"gain": gain, "enabled": enabled, "solo": solo}
    solo_buses = {bus for bus, cfg in settings.items() if cfg["enabled"] and cfg["solo"]}
    solo_tracks = any(bool(item.get("solo", False)) for item in contributors)
    prepared = {bus: [] for bus in allowed}
    for position, item in enumerate(contributors):
        bus = str(item.get("bus", "music")).strip().lower()
        if bus not in settings:
            raise ValueError(f"Audio track {position + 1} has an unsupported audio bus.")
        if not bool(item.get("enabled", True)):
            continue
        if solo_tracks and not bool(item.get("solo", False)):
            continue
        cfg = settings[bus]
        if not cfg["enabled"] or (solo_buses and bus not in solo_buses):
            continue
        peak = float(item.get("peak", 0.0))
        gain = float(item.get("gain", 1.0))
        if not math.isfinite(peak) or not 0.0 <= peak <= 1.0:
            raise ValueError("Track peak must be finite and between 0 and 1.")
        if not math.isfinite(gain) or not 0.0 <= gain <= 2.0:
            raise ValueError("Track gain must be finite and between 0 and 2.")
        prepared[bus].append(peak * gain * cfg["gain"])

    def summarize(values):
        linear = sum(values)
        return {
            "linear_peak": linear,
            "dbfs": 20.0 * math.log10(max(linear, 1e-6)),
            "risk": "high" if linear >= 1.0 else ("watch" if linear >= 0.8 else "low"),
            "contributors": len(values),
        }

    per_bus = {bus: summarize(values) for bus, values in prepared.items()}
    combined = summarize([value for values in prepared.values() for value in values])
    return {"buses": per_bus, "combined": combined}


def parse_loudnorm_stats(stderr: str) -> dict:
    """Parse measured input loudness values from FFmpeg loudnorm JSON output."""
    import json
    import re

    matches = re.findall(r"\{\s*\"input_i\".*?\}", stderr or "", flags=re.DOTALL)
    if not matches:
        raise ValueError("FFmpeg loudnorm measurement JSON was not found.")
    try:
        payload = json.loads(matches[-1])
        values = {
            "integrated_lufs": float(payload["input_i"]),
            "true_peak_dbtp": float(payload["input_tp"]),
            "loudness_range_lu": float(payload["input_lra"]),
            "threshold_lufs": float(payload["input_thresh"]),
            "target_offset_lu": float(payload["target_offset"]),
        }
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise ValueError("FFmpeg loudnorm measurement data is incomplete or invalid.") from exc
    if not all(math.isfinite(value) for value in values.values()):
        raise ValueError("FFmpeg loudnorm measurement values must be finite.")
    return values


def build_two_pass_loudnorm_filter(stats: dict, target_lufs: float = -14.0,
                                    target_true_peak: float = -1.0,
                                    target_lra: float = 11.0) -> str:
    """Build FFmpeg's second-pass loudnorm filter from a prior measurement."""
    targets = [float(target_lufs), float(target_true_peak), float(target_lra)]
    if not all(math.isfinite(value) for value in targets):
        raise ValueError("Loudness targets must be finite.")
    if not -36.0 <= targets[0] <= -5.0:
        raise ValueError("Target integrated loudness must be between -36 and -5 LUFS.")
    if not -9.0 <= targets[1] <= 0.0:
        raise ValueError("Target true peak must be between -9 and 0 dBTP.")
    if not 1.0 <= targets[2] <= 20.0:
        raise ValueError("Target loudness range must be between 1 and 20 LU.")
    required = ("integrated_lufs", "true_peak_dbtp", "loudness_range_lu",
                "threshold_lufs", "target_offset_lu")
    try:
        measured = {key: float(stats[key]) for key in required}
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("Complete first-pass loudness measurements are required.") from exc
    if not all(math.isfinite(value) for value in measured.values()):
        raise ValueError("Measured loudness values must be finite.")
    return (
        f"loudnorm=I={targets[0]:.2f}:TP={targets[1]:.2f}:LRA={targets[2]:.2f}:"
        f"measured_I={measured['integrated_lufs']:.6f}:"
        f"measured_TP={measured['true_peak_dbtp']:.6f}:"
        f"measured_LRA={measured['loudness_range_lu']:.6f}:"
        f"measured_thresh={measured['threshold_lufs']:.6f}:"
        f"offset={measured['target_offset_lu']:.6f}:linear=true:print_format=summary"
    )



def build_noise_gate_filter(enabled: bool = True, threshold_db: float = -42.0,
                            ratio: float = 4.0, attack_ms: float = 10.0,
                            release_ms: float = 250.0, range_db: float = -36.0,
                            knee: float = 2.0) -> str | None:
    """Build a validated FFmpeg noise gate; threshold/range are specified in dB."""
    values = [float(threshold_db), float(ratio), float(attack_ms),
              float(release_ms), float(range_db), float(knee)]
    if not all(math.isfinite(value) for value in values):
        raise ValueError("Noise gate settings must be finite numbers.")
    threshold_db, ratio, attack_ms, release_ms, range_db, knee = values
    if not -80.0 <= threshold_db <= -1.0:
        raise ValueError("Noise gate threshold must be between -80 and -1 dB.")
    if not 1.0 <= ratio <= 20.0:
        raise ValueError("Noise gate ratio must be between 1:1 and 20:1.")
    if not 0.1 <= attack_ms <= 200.0:
        raise ValueError("Noise gate attack must be between 0.1 and 200 ms.")
    if not 1.0 <= release_ms <= 2000.0:
        raise ValueError("Noise gate release must be between 1 and 2000 ms.")
    if not -80.0 <= range_db <= 0.0:
        raise ValueError("Noise gate range must be between -80 and 0 dB.")
    if not 1.0 <= knee <= 8.0:
        raise ValueError("Noise gate knee must be between 1 and 8.")
    if not enabled:
        return None
    threshold = 10.0 ** (threshold_db / 20.0)
    range_gain = 10.0 ** (range_db / 20.0)
    return (f"agate=threshold={threshold:.10f}:ratio={ratio:.4f}:"
            f"attack={attack_ms:.3f}:release={release_ms:.3f}:"
            f"range={range_gain:.10f}:knee={knee:.4f}:"
            "detection=rms:link=average")


def build_parametric_eq_filter(enabled: bool = True,
                               low_freq: float = 120.0, low_gain_db: float = 0.0, low_q: float = 1.0,
                               mid_freq: float = 1000.0, mid_gain_db: float = 0.0, mid_q: float = 1.0,
                               high_freq: float = 8000.0, high_gain_db: float = 0.0, high_q: float = 1.0) -> str | None:
    """Build a three-band parametric peaking EQ for FFmpeg, with validated Hz/dB/Q controls."""
    bands = [
        (float(low_freq), float(low_gain_db), float(low_q)),
        (float(mid_freq), float(mid_gain_db), float(mid_q)),
        (float(high_freq), float(high_gain_db), float(high_q)),
    ]
    for frequency, gain, q_value in bands:
        if not all(math.isfinite(value) for value in (frequency, gain, q_value)):
            raise ValueError("Parametric EQ settings must be finite numbers.")
        if not 20.0 <= frequency <= 20000.0:
            raise ValueError("EQ frequency must be between 20 and 20000 Hz.")
        if not -18.0 <= gain <= 18.0:
            raise ValueError("EQ gain must be between -18 and 18 dB.")
        if not 0.1 <= q_value <= 10.0:
            raise ValueError("EQ Q must be between 0.1 and 10.")
    if not enabled:
        return None
    return ",".join(
        f"equalizer=f={frequency:.2f}:t=q:w={q_value:.3f}:g={gain:.2f}"
        for frequency, gain, q_value in bands
        if abs(gain) > 1e-9
    ) or "anull"


def build_voice_cleanup_filter(enabled: bool = True, rumble_cutoff_hz: float = 80.0,
                               noise_reduction_db: float = 0.0) -> str | None:
    """Build gentle voice cleanup: optional low-frequency rumble removal and FFT denoising."""
    cutoff = float(rumble_cutoff_hz)
    reduction = float(noise_reduction_db)
    if not math.isfinite(cutoff) or not 40.0 <= cutoff <= 180.0:
        raise ValueError("Voice rumble cutoff must be between 40 and 180 Hz.")
    if not math.isfinite(reduction) or not 0.0 <= reduction <= 30.0:
        raise ValueError("Voice noise reduction must be between 0 and 30 dB.")
    if not enabled:
        return None
    filters = [f"highpass=f={cutoff:.2f}:p=2"]
    if reduction > 0.0:
        filters.append(f"afftdn=nr={reduction:.2f}:nf=-50:tn=1")
    return ",".join(filters)


def build_deesser_filter(enabled: bool = True, trigger_intensity: float = 0.35,
                         treble_ducking: float = 0.5,
                         frequency_content: float = 0.5) -> str | None:
    """Build a validated FFmpeg de-esser using FFmpeg's documented controls."""
    trigger = float(trigger_intensity)
    ducking = float(treble_ducking)
    content = float(frequency_content)
    if not all(math.isfinite(value) for value in (trigger, ducking, content)):
        raise ValueError("De-esser settings must be finite numbers.")
    if not 0.0 <= trigger <= 1.0:
        raise ValueError("De-esser trigger intensity must be between 0 and 1.")
    if not 0.0 <= ducking <= 1.0:
        raise ValueError("De-esser treble ducking must be between 0 and 1.")
    if not 0.0 <= content <= 1.0:
        raise ValueError("De-esser frequency content must be between 0 and 1.")
    if not enabled or trigger == 0.0 or ducking == 0.0:
        return None
    return f"deesser=i={trigger:.3f}:m={ducking:.3f}:f={content:.3f}:s=o"


def build_voice_ducking_filter(enabled: bool = True, threshold_db: float = -28.0,
                               ratio: float = 6.0, attack_ms: float = 15.0,
                               release_ms: float = 350.0, makeup_db: float = 1.0) -> str | None:
    """Build FFmpeg sidechain compression settings for lowering external audio under narration."""
    values = [float(threshold_db), float(ratio), float(attack_ms),
              float(release_ms), float(makeup_db)]
    if not all(math.isfinite(value) for value in values):
        raise ValueError("Voice ducking settings must be finite numbers.")
    threshold_db, ratio, attack_ms, release_ms, makeup_db = values
    if not -60.0 <= threshold_db <= 0.0:
        raise ValueError("Voice ducking threshold must be between -60 and 0 dB.")
    if not 1.0 <= ratio <= 20.0:
        raise ValueError("Voice ducking ratio must be between 1:1 and 20:1.")
    if not 0.1 <= attack_ms <= 200.0:
        raise ValueError("Voice ducking attack must be between 0.1 and 200 ms.")
    if not 1.0 <= release_ms <= 2000.0:
        raise ValueError("Voice ducking release must be between 1 and 2000 ms.")
    if not 0.0 <= makeup_db <= 12.0:
        raise ValueError("Voice ducking makeup gain must be between 0 and 12 dB.")
    if not enabled:
        return None
    threshold = 10.0 ** (threshold_db / 20.0)
    makeup = 10.0 ** (makeup_db / 20.0)
    return (f"sidechaincompress=threshold={threshold:.8f}:ratio={ratio:.4f}:"
            f"attack={attack_ms:.3f}:release={release_ms:.3f}:"
            f"makeup={makeup:.8f}:link=average:detection=rms")

def build_compressor_filter(enabled: bool = True, threshold_db: float = -18.0,
                            ratio: float = 3.0, attack_ms: float = 20.0,
                            release_ms: float = 250.0, makeup_db: float = 0.0,
                            knee: float = 2.0) -> str | None:
    """Build a validated FFmpeg downward compressor filter from human-friendly controls."""
    values = [float(threshold_db), float(ratio), float(attack_ms),
              float(release_ms), float(makeup_db), float(knee)]
    if not all(math.isfinite(value) for value in values):
        raise ValueError("Compressor settings must be finite numbers.")
    threshold_db, ratio, attack_ms, release_ms, makeup_db, knee = values
    if not -60.0 <= threshold_db <= 0.0:
        raise ValueError("Compressor threshold must be between -60 and 0 dB.")
    if not 1.0 <= ratio <= 20.0:
        raise ValueError("Compressor ratio must be between 1:1 and 20:1.")
    if not 0.1 <= attack_ms <= 200.0:
        raise ValueError("Compressor attack must be between 0.1 and 200 ms.")
    if not 1.0 <= release_ms <= 2000.0:
        raise ValueError("Compressor release must be between 1 and 2000 ms.")
    if not 0.0 <= makeup_db <= 24.0:
        raise ValueError("Compressor makeup gain must be between 0 and 24 dB.")
    if not 1.0 <= knee <= 8.0:
        raise ValueError("Compressor knee must be between 1 and 8.")
    if not enabled:
        return None
    threshold = 10.0 ** (threshold_db / 20.0)
    makeup = 10.0 ** (makeup_db / 20.0)
    return (f"acompressor=threshold={threshold:.8f}:ratio={ratio:.4f}:"
            f"attack={attack_ms:.3f}:release={release_ms:.3f}:"
            f"makeup={makeup:.8f}:knee={knee:.4f}:link=average:detection=rms")

def build_limiter_filter(enabled: bool = True, ceiling: float = 0.95) -> str | None:
    """Return a validated FFmpeg limiter filter, or None when protection is disabled."""
    ceiling = float(ceiling)
    if not math.isfinite(ceiling) or not 0.1 <= ceiling <= 1.0:
        raise ValueError("Limiter ceiling must be between 0.1 and 1.0.")
    if not enabled:
        return None
    return f"alimiter=limit={ceiling:.6f}:level=false"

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




def ripple_delete_timeline_clip(clips: list[dict], index: int) -> list[dict]:
    """Remove a clip and close only its timeline gap, preserving later gaps."""
    if not 0 <= index < len(clips):
        raise IndexError("Clip index is outside the timeline.")
    build_timeline_plan(clips)
    removed = clips[index]
    removed_start = float(removed.get("start", 0.0))
    removed_duration = float(removed.get("trim_out", 0.0)) - float(removed.get("trim_in", 0.0))
    removed_end = removed_start + removed_duration
    updated = []
    for position, clip in enumerate(clips):
        if position == index:
            continue
        item = dict(clip)
        item_start = float(item.get("start", 0.0))
        if item_start >= removed_end - 0.001:
            item["start"] = max(0.0, item_start - removed_duration)
        updated.append(item)
    build_timeline_plan(updated)
    return updated


def duplicate_timeline_clip(clips: list[dict], index: int) -> list[dict]:
    """Duplicate a clip at the end of the timeline without mutating source clips.

    The duplicate reuses the same media object and source trim, receives a
    unique clip_id, and is appended after the current timeline end.
    """
    import uuid

    if not 0 <= index < len(clips):
        raise IndexError("Clip index is outside the timeline.")
    build_timeline_plan(clips)
    duplicate = dict(clips[index])
    timeline_end = max(
        float(item.get("start", 0.0))
        + float(item.get("trim_out", 0.0))
        - float(item.get("trim_in", 0.0))
        for item in clips
    )
    source_id = str(duplicate.get("source_clip_id") or duplicate.get("clip_id") or uuid.uuid4().hex)
    duplicate_number = 1 + max(
        (int(item.get("duplicate_number", 0)) for item in clips
         if str(item.get("source_clip_id") or item.get("clip_id")) == source_id),
        default=0,
    )
    duplicate["source_clip_id"] = source_id
    duplicate["duplicate_number"] = duplicate_number
    duplicate["copy_label"] = f"COPY {duplicate_number}"
    duplicate["clip_id"] = uuid.uuid4().hex
    duplicate["start"] = timeline_end
    updated = [dict(item) for item in clips] + [duplicate]
    build_timeline_plan(updated)
    return updated

def reorder_timeline_clip(clips: list[dict], index: int, direction: int) -> list[dict]:
    """Swap a clip with its timeline neighbor while preserving all timeline slot times.

    Gaps are preserved. If the swap would create an overlap, reject it without
    mutating the caller's clip list.
    """
    if direction not in (-1, 1):
        raise ValueError("Direction must be -1 or 1.")
    if not 0 <= index < len(clips):
        raise IndexError("Clip index is outside the timeline.")

    ordered = sorted(range(len(clips)), key=lambda i: (float(clips[i].get("start", 0.0)), i))
    position = ordered.index(index)
    target_position = position + direction
    if not 0 <= target_position < len(ordered):
        return [dict(clip) for clip in clips]

    target_index = ordered[target_position]
    updated = [dict(clip) for clip in clips]
    updated[index]["start"], updated[target_index]["start"] = (
        float(clips[target_index].get("start", 0.0)),
        float(clips[index].get("start", 0.0)),
    )
    build_timeline_plan(updated)
    return updated




def build_xfade_transition_filter(transition: str, duration: float, offset: float) -> str:
    """Build a validated FFmpeg xfade filter for supported scene transitions."""
    supported = {
        "fade", "dissolve", "wipeleft", "wiperight", "wipeup", "wipedown",
        "slideleft", "slideright", "slideup", "slidedown", "circleopen",
        "circleclose", "smoothleft", "smoothright", "smoothup", "smoothdown",
        "fadeblack", "fadewhite", "radial", "pixelize",
    }
    if transition not in supported:
        raise ValueError("Unsupported scene transition.")
    duration, offset = float(duration), float(offset)
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("Transition duration must be finite and positive.")
    if not math.isfinite(offset) or offset < 0:
        raise ValueError("Transition offset must be finite and non-negative.")
    return f"xfade=transition={transition}:duration={duration:.3f}:offset={offset:.3f}"

def build_transition_plan(durations: list[float], transition_duration: float = 0.5) -> dict:
    """Calculate safe sequential crossfade offsets and the final output duration."""
    values = [float(value) for value in durations]
    transition_duration = float(transition_duration)
    if not values:
        raise ValueError("At least one segment is required.")
    if not all(math.isfinite(value) and value > 0 for value in values):
        raise ValueError("Segment durations must be finite positive numbers.")
    if not math.isfinite(transition_duration) or transition_duration < 0:
        raise ValueError("Transition duration must be a finite non-negative number.")
    if len(values) == 1 or transition_duration == 0:
        return {
            "duration": 0.0,
            "offsets": [],
            "total_duration": sum(values),
        }
    effective = min(transition_duration, min(values) / 2)
    offsets = []
    elapsed = values[0]
    for duration in values[1:]:
        offset = elapsed - effective
        offsets.append(round(offset, 6))
        elapsed = offset + duration
    return {
        "duration": effective,
        "offsets": offsets,
        "total_duration": round(elapsed, 6),
    }



def validate_audio_tracks(tracks: list[dict], timeline_duration: float) -> list[dict]:
    """Validate and normalize enabled external audio track settings."""
    timeline_duration = float(timeline_duration)
    if not math.isfinite(timeline_duration) or timeline_duration <= 0:
        raise ValueError("Timeline duration must be a finite positive number.")
    validated = []
    for position, track in enumerate(tracks):
        values = {
            key: float(track.get(key, default))
            for key, default in (
                ("gain", 1.0), ("start", 0.0), ("end", 0.0),
                ("fade_in", 0.0), ("fade_out", 0.0),
            )
        }
        if not all(math.isfinite(value) for value in values.values()):
            raise ValueError(f"Audio track {position + 1} contains a non-finite value.")
        if not 0.0 <= values["gain"] <= 2.0:
            raise ValueError(f"Audio track {position + 1} volume must be between 0 and 2.")
        values["pan"] = float(track.get("pan", 0.0))
        if not math.isfinite(values["pan"]) or not -1.0 <= values["pan"] <= 1.0:
            raise ValueError(f"Audio track {position + 1} pan must be between -1 and 1.")
        values["duck_strength"] = float(track.get("duck_strength", 100.0))
        if not math.isfinite(values["duck_strength"]) or not 0.0 <= values["duck_strength"] <= 100.0:
            raise ValueError(f"Audio track {position + 1} ducking strength must be between 0 and 100.")
        values["bus"] = str(track.get("bus", "music")).strip().lower()
        if values["bus"] not in {"music", "sfx", "ambience", "dialogue"}:
            raise ValueError(f"Audio track {position + 1} has an unsupported audio bus.")
        values["bus_gain"] = float(track.get("bus_gain", 1.0))
        if not math.isfinite(values["bus_gain"]) or not 0.0 <= values["bus_gain"] <= 2.0:
            raise ValueError(f"Audio track {position + 1} bus gain must be between 0 and 2.")
        if values["start"] < 0 or values["start"] >= timeline_duration:
            raise ValueError(f"Audio track {position + 1} start must be inside the timeline.")
        if values["end"] < 0 or (values["end"] > 0 and values["end"] <= values["start"]):
            raise ValueError(f"Audio track {position + 1} end must be after its start.")
        if values["fade_in"] < 0 or values["fade_out"] < 0:
            raise ValueError(f"Audio track {position + 1} fades cannot be negative.")
        effective_end = min(values["end"] or timeline_duration, timeline_duration)
        track_duration = effective_end - values["start"]
        if track_duration <= 0:
            raise ValueError(f"Audio track {position + 1} has no audible duration.")
        values["end"] = effective_end
        values["index"] = int(track["index"])
        values["fade_in"] = min(values["fade_in"], track_duration)
        values["fade_out"] = min(values["fade_out"], track_duration)
        points = []
        for point in track.get("volume_points", []):
            point_time = float(point.get("time", 0.0))
            point_gain = float(point.get("gain", 1.0))
            if not math.isfinite(point_time) or not math.isfinite(point_gain):
                raise ValueError(f"Audio track {position + 1} envelope contains non-finite values.")
            points.append({"time": min(track_duration, max(0.0, point_time)),
                           "gain": min(2.0, max(0.0, point_gain))})
        if "volume_points" in track:
            values["volume_expression"] = build_volume_expression(points, track_duration)
        validated.append(values)
    return validated



def apply_audio_bus_settings(tracks: list[dict], bus_settings: dict) -> list[dict]:
    """Apply logical bus mute/solo/gain controls to a list of audio tracks."""
    allowed = {"music", "sfx", "ambience", "dialogue"}
    normalized = {}
    for bus in allowed:
        settings = (bus_settings or {}).get(bus, {})
        gain = float(settings.get("gain", 1.0))
        enabled = bool(settings.get("enabled", True))
        solo = bool(settings.get("solo", False))
        if not math.isfinite(gain) or not 0.0 <= gain <= 2.0:
            raise ValueError(f"Audio bus {bus} gain must be between 0 and 2.")
        normalized[bus] = {"gain": gain, "enabled": enabled, "solo": solo}
    solo_buses = {name for name, cfg in normalized.items() if cfg["solo"] and cfg["enabled"]}
    active = []
    for position, source in enumerate(tracks):
        track = dict(source)
        bus = str(track.get("bus", "music")).strip().lower()
        if bus not in allowed:
            raise ValueError(f"Audio track {position + 1} has an unsupported audio bus.")
        cfg = normalized[bus]
        if not cfg["enabled"] or (solo_buses and bus not in solo_buses):
            continue
        track["bus"] = bus
        track["bus_gain"] = cfg["gain"]
        active.append(track)
    return active



def validate_visual_tracks(tracks: list[dict], timeline_duration: float) -> list[dict]:
    """Validate independent visual overlay timing and presentation settings."""
    timeline_duration = float(timeline_duration)
    if not math.isfinite(timeline_duration) or timeline_duration <= 0:
        raise ValueError("Timeline duration must be a finite positive number.")
    allowed_positions = {"top_right", "top_left", "center", "bottom_right", "bottom_left"}
    validated = []
    for position, track in enumerate(tracks):
        values = {
            key: float(track.get(key, default))
            for key, default in (
                ("start", 0.0), ("end", 0.0), ("scale", 25.0),
                ("opacity", 100.0), ("fade", 0.0),
            )
        }
        if not all(math.isfinite(value) for value in values.values()):
            raise ValueError(f"Visual track {position + 1} contains a non-finite value.")
        if values["start"] < 0 or values["start"] >= timeline_duration:
            raise ValueError(f"Visual track {position + 1} starts outside the timeline.")
        if values["end"] < 0 or (values["end"] > 0 and values["end"] <= values["start"]):
            raise ValueError(f"Visual track {position + 1} end must be after its start.")
        if not 5 <= values["scale"] <= 80:
            raise ValueError(f"Visual track {position + 1} width must be between 5 and 80 percent.")
        if not 10 <= values["opacity"] <= 100:
            raise ValueError(f"Visual track {position + 1} opacity must be between 10 and 100 percent.")
        if not 0 <= values["fade"] <= 5:
            raise ValueError(f"Visual track {position + 1} fade must be between 0 and 5 seconds.")
        effective_end = min(values["end"] or timeline_duration, timeline_duration)
        duration = effective_end - values["start"]
        if duration <= 0:
            raise ValueError(f"Visual track {position + 1} has no visible duration.")
        values["end"] = effective_end
        values["fade"] = min(values["fade"], duration / 2)
        values["index"] = int(track["index"])
        values["position"] = str(track.get("position", "top_right"))
        if values["position"] not in allowed_positions:
            raise ValueError(f"Visual track {position + 1} has an unsupported position.")
        validated.append(values)
    return validated




def build_visual_timing_filters(start: float, end: float, fade: float) -> dict:
    """Build timeline-aligned PTS and alpha fades for a visual overlay."""
    start, end, fade = float(start), float(end), float(fade)
    if not all(math.isfinite(value) for value in (start, end, fade)):
        raise ValueError("Visual timing values must be finite numbers.")
    if start < 0 or end <= start or fade < 0:
        raise ValueError("Visual timing range and fade must be non-negative and ordered.")
    fade = min(fade, (end - start) / 2)
    filters = []
    if fade > 0:
        filters = [
            f"fade=t=in:st={start:.3f}:d={fade:.3f}:alpha=1",
            f"fade=t=out:st={max(start, end - fade):.3f}:d={fade:.3f}:alpha=1",
        ]
    return {"setpts": f"PTS-STARTPTS+{start:.6f}/TB", "alpha_filters": filters}

def split_clip_at_playhead(clip: dict, playhead: float) -> tuple[dict, dict]:
    """Split one timeline clip at an absolute playhead time without changing its source."""
    start = float(clip.get("start", 0.0))
    trim_in = float(clip.get("trim_in", 0.0))
    trim_out = float(clip.get("trim_out", 0.0))
    playhead = float(playhead)
    if not all(math.isfinite(value) for value in (start, trim_in, trim_out, playhead)):
        raise ValueError("Clip and playhead times must be finite numbers.")
    if start < 0 or trim_in < 0 or trim_out <= trim_in:
        raise ValueError("The clip has an invalid timeline or trim range.")
    duration = trim_out - trim_in
    end = start + duration
    if not start < playhead < end:
        raise ValueError("The playhead must be strictly inside the selected clip.")
    local_offset = playhead - start
    source_split = trim_in + local_offset
    left = dict(clip)
    right = dict(clip)
    left.update({"trim_out": source_split, "duration": local_offset, "segment_label": "A"})
    right.update({"trim_in": source_split, "start": playhead, "duration": end - playhead, "segment_label": "B"})
    import uuid
    right["id"] = uuid.uuid4().hex
    right["clip_id"] = right["id"]
    return left, right


def snap_clip_start(
    clips: list[dict],
    index: int,
    proposed_start: float,
    threshold: float = 0.15,
) -> dict:
    """Snap one clip's start to the nearest valid timeline edge within threshold.

    Candidate edges are timeline zero and the start/end of every other clip.
    The clip duration and source trim remain unchanged. The caller's list is
    never mutated; candidates that would create an overlap are ignored.
    """
    if not 0 <= index < len(clips):
        raise IndexError("Clip index is outside the timeline.")
    proposed_start = float(proposed_start)
    threshold = float(threshold)
    if not math.isfinite(proposed_start) or proposed_start < 0:
        raise ValueError("Proposed start must be a finite non-negative number.")
    if not math.isfinite(threshold) or threshold < 0:
        raise ValueError("Snap threshold must be a finite non-negative number.")

    build_timeline_plan(clips)
    own_duration = float(clips[index].get("trim_out", 0.0)) - float(clips[index].get("trim_in", 0.0))
    candidates = {0.0}
    for other_index, other in enumerate(clips):
        if other_index == index:
            continue
        other_start = float(other.get("start", 0.0))
        other_end = other_start + float(other.get("trim_out", 0.0)) - float(other.get("trim_in", 0.0))
        # Align this clip's end to the other clip's start, or its start
        # to the other clip's end. These are the two true edit-point snaps.
        candidates.add(other_start - own_duration)
        candidates.add(other_end)

    eligible = sorted(
        (abs(edge - proposed_start), edge)
        for edge in candidates
        if abs(edge - proposed_start) <= threshold + 1e-9
    )
    for _, edge in eligible:
        updated = [dict(clip) for clip in clips]
        updated[index]["start"] = edge
        try:
            build_timeline_plan(updated)
        except ValueError:
            continue
        return updated[index]
    return dict(clips[index], start=proposed_start)



def snapshot_timeline(state):
    """Copy editable records without duplicating uploaded media objects or their bytes."""
    def copy_record(record):
        copied = dict(record)
        # Automation points are mutable nested records; isolate them between
        # history states while keeping UploadedFile/source references intact.
        if isinstance(copied.get("volume_points"), list):
            copied["volume_points"] = [
                dict(point) if isinstance(point, dict) else point
                for point in copied["volume_points"]
            ]
        return copied

    if isinstance(state, dict):
        return {
            key: [copy_record(item) for item in value] if isinstance(value, list) else value
            for key, value in state.items()
        }
    return [copy_record(clip) for clip in state]


def push_timeline_history(undo_stack: list, redo_stack: list, state, limit: int = 50) -> None:
    """Save the current timeline state before an edit and invalidate the redo branch."""
    if isinstance(limit, bool) or int(limit) < 1:
        raise ValueError("History limit must be a positive integer.")
    undo_stack.append(snapshot_timeline(state))
    if len(undo_stack) > int(limit):
        del undo_stack[:len(undo_stack) - int(limit)]
    redo_stack.clear()


def undo_timeline_history(undo_stack: list, redo_stack: list, state):
    """Restore the previous timeline state and preserve the current state for redo."""
    if not undo_stack:
        return snapshot_timeline(state)
    redo_stack.append(snapshot_timeline(state))
    return snapshot_timeline(undo_stack.pop())


def redo_timeline_history(undo_stack: list, redo_stack: list, state):
    """Reapply the most recently undone timeline state."""
    if not redo_stack:
        return snapshot_timeline(state)
    undo_stack.append(snapshot_timeline(state))
    return snapshot_timeline(redo_stack.pop())


def reorder_timeline_clips_by_ids(clips: list[dict], ordered_clip_ids: list[str]) -> list[dict]:
    """Apply a drag-sorted clip order while preserving source trims and existing gap pattern.

    The first clip keeps the original first timeline position. Gaps between
    timeline slots are retained, and later clips are placed sequentially so
    the reorder cannot introduce accidental overlaps.
    """
    if not clips:
        if ordered_clip_ids:
            raise ValueError("Cannot reorder an empty timeline.")
        return []
    ids = [str(clip.get("clip_id", "")) for clip in clips]
    requested = [str(value) for value in ordered_clip_ids]
    if len(set(ids)) != len(ids) or any(not value for value in ids):
        raise ValueError("Every timeline clip must have a unique clip ID.")
    if len(requested) != len(ids) or set(requested) != set(ids):
        raise ValueError("Dragged clip order must contain every clip exactly once.")

    by_id = {str(clip["clip_id"]): clip for clip in clips}
    chronological = sorted(clips, key=lambda clip: (float(clip.get("start", 0.0)), ids.index(str(clip["clip_id"]))))
    gaps = []
    for current, following in zip(chronological, chronological[1:]):
        current_end = float(current.get("start", 0.0)) + float(current.get("duration", float(current.get("trim_out", 0.0)) - float(current.get("trim_in", 0.0))))
        gaps.append(max(0.0, float(following.get("start", 0.0)) - current_end))

    cursor = float(chronological[0].get("start", 0.0))
    updated = []
    for position, clip_id in enumerate(requested):
        item = dict(by_id[clip_id])
        duration = float(item.get("duration", float(item.get("trim_out", 0.0)) - float(item.get("trim_in", 0.0))))
        if not math.isfinite(duration) or duration <= 0:
            raise ValueError("Every clip must have a valid positive duration before drag reordering.")
        item["start"] = round(cursor, 9)
        item["duration"] = duration
        updated.append(item)
        cursor += duration
        if position < len(gaps):
            cursor += gaps[position]
    build_timeline_plan(updated)
    return updated


def move_timeline_clip_to_start(clips: list[dict], clip_id: str, start: float) -> list[dict]:
    """Move one clip to an absolute timeline position without mutating sources."""
    start = float(start)
    if not math.isfinite(start) or start < 0:
        raise ValueError("Timeline start must be a finite non-negative number.")
    matches = [index for index, item in enumerate(clips) if str(item.get("clip_id", "")) == str(clip_id)]
    if len(matches) != 1:
        raise ValueError("The selected clip ID is missing or ambiguous.")
    updated = [dict(item) for item in clips]
    updated[matches[0]]["start"] = round(start * 30) / 30
    build_timeline_plan(updated)
    return updated


def build_audio_bus_space_filter(enabled: bool = True, delay_ms: float = 90.0,
                                 decay: float = 0.25, wet: float = 0.2) -> str | None:
    """Build a subtle two-tap echo/room-space effect for a summed audio bus."""
    delay_ms = float(delay_ms)
    decay = float(decay)
    wet = float(wet)
    if not all(math.isfinite(value) for value in (delay_ms, decay, wet)):
        raise ValueError("Audio bus space settings must be finite.")
    if not 20.0 <= delay_ms <= 500.0:
        raise ValueError("Audio bus delay must be between 20 and 500 ms.")
    if not 0.05 <= decay <= 0.9:
        raise ValueError("Audio bus echo decay must be between 0.05 and 0.9.")
    if not 0.05 <= wet <= 1.0:
        raise ValueError("Audio bus wet level must be between 0.05 and 1.")
    if not enabled:
        return None
    second_delay = delay_ms * 2.0
    return (
        f"aecho=1.0:{wet:.4f}:"
        f"{delay_ms:.1f}|{second_delay:.1f}:"
        f"{decay:.4f}|{decay * 0.5:.4f}"
    )



def build_audio_bus_stereo_width_filter(enabled: bool = True, width: float = 1.0) -> str | None:
    """Build a mid/side stereo-width control for a summed stereo audio bus.

    width=0 collapses the side channel (mono-compatible center), 1 preserves
    the original width, and values above 1 increase the side level.
    """
    width = float(width)
    if not math.isfinite(width):
        raise ValueError("Audio bus stereo width must be finite.")
    if not 0.0 <= width <= 2.0:
        raise ValueError("Audio bus stereo width must be between 0 and 2.")
    if not enabled:
        return None
    return f"stereotools=mlev=1.000000:slev={width:.6f}"



def build_audio_bus_balance_filter(enabled: bool = True, balance: float = 0.0) -> str | None:
    """Build a stereo balance control for a summed audio bus (-1 left, +1 right)."""
    balance = float(balance)
    if not math.isfinite(balance):
        raise ValueError("Audio bus balance must be finite.")
    if not -1.0 <= balance <= 1.0:
        raise ValueError("Audio bus balance must be between -1 and 1.")
    if not enabled:
        return None
    return f"stereotools=balance_out={balance:.6f}"


def build_audio_bus_polarity_filter(enabled: bool = True, invert_left: bool = False,
                                    invert_right: bool = False) -> str | None:
    """Invert the polarity of selected channels on a summed stereo audio bus."""
    if not enabled or not (invert_left or invert_right):
        return None
    left = "-1*c0" if invert_left else "c0"
    right = "-1*c1" if invert_right else "c1"
    return f"pan=stereo|c0={left}|c1={right}"


def build_audio_bus_mono_compatibility_filter(enabled: bool = True) -> str | None:
    """Fold stereo to a centered dual-mono signal for mono-compatibility output."""
    if not enabled:
        return None
    return "pan=stereo|c0=0.5*c0+0.5*c1|c1=0.5*c0+0.5*c1"


def analyze_stereo_phase_pcm(pcm_bytes: bytes, sample_rate: float = 12000.0) -> dict:
    """Measure L/R correlation and mono fold-down loss from interleaved stereo s16le PCM."""
    import numpy as np

    sample_rate = float(sample_rate)
    if not math.isfinite(sample_rate) or sample_rate <= 0:
        raise ValueError("Sample rate must be a finite positive number.")
    if not isinstance(pcm_bytes, (bytes, bytearray, memoryview)):
        raise ValueError("PCM input must be bytes.")
    if len(pcm_bytes) % 4:
        raise ValueError("Stereo s16le PCM must contain complete 4-byte sample frames.")
    samples = np.frombuffer(pcm_bytes, dtype="<i2")
    if samples.size < 4:
        raise ValueError("At least two stereo sample frames are required.")

    stereo = samples.astype(np.float32).reshape(-1, 2) / 32768.0
    left, right = stereo[:, 0], stereo[:, 1]
    left_rms = float(np.sqrt(np.mean(left * left)))
    right_rms = float(np.sqrt(np.mean(right * right)))
    stereo_rms = float(np.sqrt((np.mean(left * left) + np.mean(right * right)) / 2.0))
    mono = (left + right) / 2.0
    mono_rms = float(np.sqrt(np.mean(mono * mono)))
    mono_loss_db = 20.0 * math.log10(max(mono_rms, 1e-12) / max(stereo_rms, 1e-12))

    left_centered = left - np.mean(left)
    right_centered = right - np.mean(right)
    denominator = float(np.sqrt(np.sum(left_centered ** 2) * np.sum(right_centered ** 2)))
    correlation = None
    if denominator > 1e-15:
        correlation = float(np.clip(np.sum(left_centered * right_centered) / denominator, -1.0, 1.0))

    if stereo_rms < 1e-8:
        risk = "silent"
    elif (correlation is not None and correlation <= -0.5) or mono_loss_db <= -6.0:
        risk = "high"
    elif (correlation is not None and correlation < 0.25) or mono_loss_db <= -3.0:
        risk = "watch"
    else:
        risk = "low"

    return {
        "correlation": correlation,
        "left_rms": left_rms,
        "right_rms": right_rms,
        "stereo_rms": stereo_rms,
        "mono_rms": mono_rms,
        "mono_loss_db": mono_loss_db,
        "risk": risk,
        "sample_rate": sample_rate,
        "sample_frames": int(stereo.shape[0]),
        "duration_seconds": float(stereo.shape[0] / sample_rate),
    }

def analyze_stereo_phase_history_pcm(pcm_bytes: bytes, sample_rate: float = 12000.0,
                                     window_seconds: float = 1.0) -> list[dict]:
    """Measure stereo phase correlation in sequential windows for a history graph."""
    import numpy as np

    sample_rate = float(sample_rate)
    window_seconds = float(window_seconds)
    if not math.isfinite(sample_rate) or sample_rate <= 0:
        raise ValueError("Sample rate must be a finite positive number.")
    if not math.isfinite(window_seconds) or not 0.25 <= window_seconds <= 30.0:
        raise ValueError("Phase history window must be between 0.25 and 30 seconds.")
    if not isinstance(pcm_bytes, (bytes, bytearray, memoryview)):
        raise ValueError("PCM input must be bytes.")
    if len(pcm_bytes) % 4:
        raise ValueError("Stereo s16le PCM must contain complete 4-byte sample frames.")
    samples = np.frombuffer(pcm_bytes, dtype="<i2")
    frames_per_window = max(2, int(round(sample_rate * window_seconds)))
    if samples.size < 4:
        raise ValueError("At least two stereo sample frames are required.")

    stereo = samples.astype(np.float64).reshape(-1, 2) / 32768.0
    history = []
    min_frames = max(2, int(sample_rate * min(window_seconds, 0.25)))
    for offset in range(0, stereo.shape[0], frames_per_window):
        chunk = stereo[offset:offset + frames_per_window]
        if chunk.shape[0] < min_frames:
            break
        left, right = chunk[:, 0], chunk[:, 1]
        left_centered = left - np.mean(left)
        right_centered = right - np.mean(right)
        denominator = float(np.sqrt(np.sum(left_centered ** 2) * np.sum(right_centered ** 2)))
        correlation = None
        if denominator > 1e-15:
            correlation = float(np.clip(np.sum(left_centered * right_centered) / denominator, -1.0, 1.0))
        left_rms = float(np.sqrt(np.mean(left * left)))
        right_rms = float(np.sqrt(np.mean(right * right)))
        stereo_rms = float(np.sqrt((np.mean(left * left) + np.mean(right * right)) / 2.0))
        mono = (left + right) / 2.0
        mono_rms = float(np.sqrt(np.mean(mono * mono)))
        mono_loss_db = 20.0 * math.log10(max(mono_rms, 1e-12) / max(stereo_rms, 1e-12))
        if stereo_rms < 1e-8:
            risk = "silent"
        elif (correlation is not None and correlation <= -0.5) or mono_loss_db <= -6.0:
            risk = "high"
        elif (correlation is not None and correlation < 0.25) or mono_loss_db <= -3.0:
            risk = "watch"
        else:
            risk = "low"
        history.append({
            "start_seconds": offset / sample_rate,
            "end_seconds": (offset + chunk.shape[0]) / sample_rate,
            "mid_seconds": (offset + chunk.shape[0] / 2.0) / sample_rate,
            "correlation": correlation,
            "mono_loss_db": mono_loss_db,
            "risk": risk,
            "sample_frames": int(chunk.shape[0]),
        })
    if not history:
        raise ValueError("The PCM input is too short for the selected history window.")
    return history




def build_exposure_false_color_preview(
    image_bytes: bytes, shadow_threshold: int = 24, highlight_threshold: int = 235
) -> bytes:
    """Create a false-color exposure preview with zebra stripes on bright highlights."""
    import io
    import numpy as np
    from PIL import Image

    if not isinstance(shadow_threshold, (int, np.integer)) or not isinstance(highlight_threshold, (int, np.integer)):
        raise ValueError("Exposure thresholds must be integers")
    if not 0 <= shadow_threshold <= 253 or not 1 <= highlight_threshold <= 255:
        raise ValueError("Exposure thresholds must be within 0..255")
    if shadow_threshold >= highlight_threshold:
        raise ValueError("Shadow threshold must be lower than highlight threshold")
    if not isinstance(image_bytes, (bytes, bytearray)) or not image_bytes:
        raise ValueError("A non-empty encoded image is required")
    try:
        with Image.open(io.BytesIO(image_bytes)) as source:
            rgb = np.asarray(source.convert("RGB"), dtype=np.uint8)
    except Exception as exc:
        raise ValueError("Could not decode the video frame image") from exc

    luma = (
        0.2126 * rgb[:, :, 0].astype(np.float32)
        + 0.7152 * rgb[:, :, 1].astype(np.float32)
        + 0.0722 * rgb[:, :, 2].astype(np.float32)
    )
    preview = np.empty_like(rgb)
    preview[:] = (40, 190, 130)  # midtones: green
    preview[luma < shadow_threshold] = (35, 95, 235)  # deep shadows: blue
    preview[luma >= max(shadow_threshold, highlight_threshold - 35)] = (245, 205, 45)  # bright: yellow
    clipped = luma >= highlight_threshold
    preview[clipped] = (235, 65, 55)  # near-clipped highlights: red
    yy, xx = np.indices(luma.shape)
    zebra = clipped & (((xx + yy) % 8) < 3)
    preview[zebra] = (255, 255, 255)
    output = io.BytesIO()
    Image.fromarray(preview, mode="RGB").save(output, format="PNG")
    return output.getvalue()

def build_luma_waveform_preview(image_bytes: bytes, width: int = 640, height: int = 256) -> bytes:
    """Render a luma waveform monitor from one encoded RGB frame."""
    import io
    import numpy as np
    from PIL import Image, ImageDraw

    if not isinstance(width, int) or not isinstance(height, int):
        raise ValueError("Waveform dimensions must be integers")
    if not 64 <= width <= 1920 or not 64 <= height <= 1080:
        raise ValueError("Waveform dimensions are outside the supported range")
    if not isinstance(image_bytes, (bytes, bytearray)) or not image_bytes:
        raise ValueError("A non-empty encoded image is required")
    try:
        with Image.open(io.BytesIO(image_bytes)) as source:
            rgb = np.asarray(source.convert("RGB"), dtype=np.uint8)
    except Exception as exc:
        raise ValueError("Could not decode the video frame image") from exc

    luma = (0.2126 * rgb[:, :, 0].astype(np.float32)
            + 0.7152 * rgb[:, :, 1].astype(np.float32)
            + 0.0722 * rgb[:, :, 2].astype(np.float32))
    x_idx = np.minimum(width - 1, (np.arange(luma.shape[1]) * width / luma.shape[1]).astype(np.int32))
    y_idx = np.minimum(height - 1, ((255.0 - luma) * (height - 1) / 255.0).astype(np.int32))
    x_grid = np.broadcast_to(x_idx[None, :], luma.shape)
    density = np.zeros((height, width), dtype=np.float32)
    np.add.at(density, (y_idx.ravel(), x_grid.ravel()), 1.0)
    peak = float(density.max())
    normalized = np.log1p(density) / np.log1p(peak) if peak > 0 else density
    image = np.zeros((height, width, 3), dtype=np.uint8)
    image[:] = (13, 16, 20)
    glow = (normalized * 220).astype(np.uint8)
    active = density > 0
    image[:, :, 0][active] = glow[active] // 5
    image[:, :, 1][active] = np.minimum(255, 70 + glow[active].astype(np.uint16)).astype(np.uint8)
    image[:, :, 2][active] = np.minimum(255, 90 + glow[active].astype(np.uint16)).astype(np.uint8)
    output = Image.fromarray(image, mode="RGB")
    draw = ImageDraw.Draw(output)
    for level in (0, 64, 128, 192, 255):
        y = int((255 - level) * (height - 1) / 255)
        draw.line((0, y, width - 1, y), fill=(42, 47, 53), width=1)
    buffer = io.BytesIO()
    output.save(buffer, format="PNG")
    return buffer.getvalue()

def build_vectorscope_preview(image_bytes: bytes, size: int = 320) -> bytes:
    """Render a compact Cb/Cr chroma vectorscope from one encoded RGB frame."""
    import io
    import numpy as np
    from PIL import Image, ImageDraw

    if not isinstance(size, int) or not 128 <= size <= 1024:
        raise ValueError("Vectorscope size must be an integer from 128 to 1024")
    if not isinstance(image_bytes, (bytes, bytearray)) or not image_bytes:
        raise ValueError("A non-empty encoded image is required")
    try:
        with Image.open(io.BytesIO(image_bytes)) as source:
            rgb = np.asarray(source.convert("RGB"), dtype=np.float32)
    except Exception as exc:
        raise ValueError("Could not decode the video frame image") from exc

    red, green, blue = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
    cb = 128.0 - 0.168736 * red - 0.331264 * green + 0.5 * blue
    cr = 128.0 + 0.5 * red - 0.418688 * green - 0.081312 * blue
    x = np.clip(((cb - 128.0) / 128.0 * (size * 0.43) + size / 2).astype(np.int32), 0, size - 1)
    y = np.clip(((128.0 - cr) / 128.0 * (size * 0.43) + size / 2).astype(np.int32), 0, size - 1)
    density = np.zeros((size, size), dtype=np.float32)
    np.add.at(density, (y.ravel(), x.ravel()), 1.0)
    peak = float(density.max())
    normalized = np.log1p(density) / np.log1p(peak) if peak > 0 else density
    pixels = np.zeros((size, size, 3), dtype=np.uint8)
    pixels[:] = (12, 15, 19)
    active = density > 0
    intensity = (normalized * 230).astype(np.uint8)
    pixels[:, :, 0][active] = intensity[active] // 2
    pixels[:, :, 1][active] = np.minimum(255, 55 + intensity[active].astype(np.uint16)).astype(np.uint8)
    pixels[:, :, 2][active] = np.minimum(255, 35 + (intensity[active] // 3).astype(np.uint16)).astype(np.uint8)
    output = Image.fromarray(pixels, mode="RGB")
    draw = ImageDraw.Draw(output)
    center = size / 2
    radius = size * 0.43
    draw.ellipse((center-radius, center-radius, center+radius, center+radius), outline=(65, 72, 78), width=1)
    draw.line((center, center-radius, center, center+radius), fill=(55, 62, 68), width=1)
    draw.line((center-radius, center, center+radius, center), fill=(55, 62, 68), width=1)
    buffer = io.BytesIO()
    output.save(buffer, format="PNG")
    return buffer.getvalue()

def build_rgb_parade_preview(image_bytes: bytes, width: int = 640, height: int = 256) -> bytes:
    """Render separate red, green, and blue channel waveforms."""
    import io
    import numpy as np
    from PIL import Image, ImageDraw

    if not isinstance(width, int) or not isinstance(height, int):
        raise ValueError("RGB parade dimensions must be integers")
    if not 192 <= width <= 1920 or not 64 <= height <= 1080:
        raise ValueError("RGB parade dimensions are outside the supported range")
    if not isinstance(image_bytes, (bytes, bytearray)) or not image_bytes:
        raise ValueError("A non-empty encoded image is required")
    try:
        with Image.open(io.BytesIO(image_bytes)) as source:
            rgb = np.asarray(source.convert("RGB"), dtype=np.uint8)
    except Exception as exc:
        raise ValueError("Could not decode the video frame image") from exc

    panel_width = width // 3
    output = np.zeros((height, width, 3), dtype=np.uint8)
    output[:] = (13, 16, 20)
    colors = ((0, 0), (1, 1), (2, 2))
    for channel, color_index in enumerate(colors):
        values = rgb[:, :, channel]
        x_idx = np.minimum(panel_width - 1, (np.arange(values.shape[1]) * panel_width / values.shape[1]).astype(np.int32))
        y_idx = np.minimum(height - 1, ((255.0 - values.astype(np.float32)) * (height - 1) / 255.0).astype(np.int32))
        x_grid = np.broadcast_to(x_idx[None, :], values.shape)
        density = np.zeros((height, panel_width), dtype=np.float32)
        np.add.at(density, (y_idx.ravel(), x_grid.ravel()), 1.0)
        peak = float(density.max())
        normalized = np.log1p(density) / np.log1p(peak) if peak > 0 else density
        glow = (normalized * 230).astype(np.uint8)
        active = density > 0
        start = channel * panel_width
        panel = output[:, start:start + panel_width, :]
        if channel == 0:
            panel[:, :, 0][active] = glow[active]
            panel[:, :, 1][active] = glow[active] // 8
            panel[:, :, 2][active] = glow[active] // 8
        elif channel == 1:
            panel[:, :, 0][active] = glow[active] // 8
            panel[:, :, 1][active] = glow[active]
            panel[:, :, 2][active] = glow[active] // 8
        else:
            panel[:, :, 0][active] = glow[active] // 8
            panel[:, :, 1][active] = glow[active] // 8
            panel[:, :, 2][active] = glow[active]
    output_image = Image.fromarray(output, mode="RGB")
    draw = ImageDraw.Draw(output_image)
    for level in (0, 64, 128, 192, 255):
        y = int((255 - level) * (height - 1) / 255)
        draw.line((0, y, width - 1, y), fill=(42, 47, 53), width=1)
    for x in (panel_width, panel_width * 2):
        draw.line((x, 0, x, height - 1), fill=(90, 96, 103), width=2)
    buffer = io.BytesIO()
    output_image.save(buffer, format="PNG")
    return buffer.getvalue()

def build_video_color_filter(
    brightness: float = 0.0,
    contrast: float = 1.0,
    saturation: float = 1.0,
    gamma: float = 1.0,
) -> str | None:
    """Build a validated FFmpeg eq filter for timeline video color adjustments."""
    values = (brightness, contrast, saturation, gamma)
    if any(not isinstance(value, (int, float)) or not math.isfinite(float(value)) for value in values):
        raise ValueError("Video color values must be finite numbers")
    brightness, contrast, saturation, gamma = map(float, values)
    if not -1.0 <= brightness <= 1.0:
        raise ValueError("Brightness must be between -1 and 1")
    if not 0.0 <= contrast <= 2.0:
        raise ValueError("Contrast must be between 0 and 2")
    if not 0.0 <= saturation <= 3.0:
        raise ValueError("Saturation must be between 0 and 3")
    if not 0.1 <= gamma <= 10.0:
        raise ValueError("Gamma must be between 0.1 and 10")
    if (abs(brightness) < 1e-9 and abs(contrast - 1.0) < 1e-9
            and abs(saturation - 1.0) < 1e-9 and abs(gamma - 1.0) < 1e-9):
        return None
    return (
        f"eq=brightness={brightness:.5f}:contrast={contrast:.5f}:"
        f"saturation={saturation:.5f}:gamma={gamma:.5f}"
    )



VIDEO_COLOR_PRESETS = {
    "Neutral": {"brightness": 0.0, "contrast": 1.0, "saturation": 1.0, "gamma": 1.0},
    "High Contrast": {"brightness": 0.0, "contrast": 1.18, "saturation": 1.0, "gamma": 0.96},
    "Soft": {"brightness": 0.04, "contrast": 0.90, "saturation": 0.92, "gamma": 1.08},
    "Vivid": {"brightness": 0.0, "contrast": 1.08, "saturation": 1.35, "gamma": 1.0},
    "Desaturated": {"brightness": 0.0, "contrast": 1.02, "saturation": 0.55, "gamma": 1.0},
    "Black & White": {"brightness": 0.0, "contrast": 1.08, "saturation": 0.0, "gamma": 1.0},
}


def get_video_color_preset(name: str) -> dict:
    """Return a fresh copy of a supported basic video color preset."""
    if not isinstance(name, str) or name not in VIDEO_COLOR_PRESETS:
        raise ValueError("Unknown video color preset")
    return dict(VIDEO_COLOR_PRESETS[name])


def build_video_color_balance_filter(temperature: float = 0.0, tint: float = 0.0) -> str | None:
    """Build a validated FFmpeg color-balance filter for temperature and tint."""
    if any(not isinstance(value, (int, float)) or not math.isfinite(float(value))
           for value in (temperature, tint)):
        raise ValueError("Temperature and tint must be finite numbers")
    temperature, tint = float(temperature), float(tint)
    if not -100.0 <= temperature <= 100.0 or not -100.0 <= tint <= 100.0:
        raise ValueError("Temperature and tint must be between -100 and 100")
    if abs(temperature) < 1e-9 and abs(tint) < 1e-9:
        return None
    red = temperature / 400.0
    blue = -temperature / 400.0
    green = -tint / 400.0
    parts = []
    for band in ("s", "m", "h"):
        parts.extend((f"r{band}={red:.5f}", f"g{band}={green:.5f}", f"b{band}={blue:.5f}"))
    return "colorbalance=" + ":".join(parts) + ":pl=1"


def validate_cube_lut(data: bytes, max_size: int = 65) -> dict:
    """Validate a .cube 3D LUT header and all RGB table entries."""
    import re

    if not isinstance(data, (bytes, bytearray)) or not data:
        raise ValueError("A non-empty .cube file is required")
    if not isinstance(max_size, int) or not 2 <= max_size <= 65:
        raise ValueError("Maximum LUT size must be from 2 to 65")
    try:
        text = bytes(data).decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("The .cube file must be UTF-8 text") from exc
    size = None
    entries = 0
    domain_min = [0.0, 0.0, 0.0]
    domain_max = [1.0, 1.0, 1.0]
    for raw_line in text.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line:
            continue
        parts = line.split()
        directive = parts[0].upper()
        if directive == "TITLE":
            continue
        if directive == "LUT_3D_SIZE":
            if len(parts) != 2 or size is not None:
                raise ValueError("Invalid or duplicate LUT_3D_SIZE")
            try:
                size = int(parts[1])
            except ValueError as exc:
                raise ValueError("LUT_3D_SIZE must be an integer") from exc
            if not 2 <= size <= max_size:
                raise ValueError("LUT_3D_SIZE is outside the supported range")
            continue
        if directive in ("DOMAIN_MIN", "DOMAIN_MAX"):
            if len(parts) != 4:
                raise ValueError(f"{directive} requires three values")
            try:
                values = [float(value) for value in parts[1:]]
            except ValueError as exc:
                raise ValueError(f"Invalid {directive} values") from exc
            if not all(math.isfinite(value) for value in values):
                raise ValueError(f"{directive} values must be finite")
            if directive == "DOMAIN_MIN":
                domain_min = values
            else:
                domain_max = values
            continue
        if len(parts) != 3:
            raise ValueError("Each LUT row must contain exactly three numbers")
        try:
            values = [float(value) for value in parts]
        except ValueError as exc:
            raise ValueError("Invalid LUT RGB table value") from exc
        if not all(math.isfinite(value) for value in values):
            raise ValueError("LUT RGB values must be finite")
        entries += 1
        if size is not None and entries > size ** 3:
            raise ValueError("The LUT contains too many RGB rows")
    if size is None:
        raise ValueError("Missing LUT_3D_SIZE declaration")
    if entries != size ** 3:
        raise ValueError(f"Expected {size ** 3} LUT rows, found {entries}")
    if any(low >= high for low, high in zip(domain_min, domain_max)):
        raise ValueError("Each DOMAIN_MAX value must exceed DOMAIN_MIN")
    return {"size": size, "entries": entries, "domain_min": domain_min, "domain_max": domain_max}


def build_lut3d_filter(path: str) -> str:
    """Build an FFmpeg lut3d filter for a safely quoted local .cube path."""
    if not isinstance(path, str) or not path.strip():
        raise ValueError("A LUT file path is required")
    normalized = path.replace("\\", "/")
    if any(char in normalized for char in ("'", "\n", "\r", ",", "[", "]", ";")):
        raise ValueError("The LUT path contains unsupported filter characters")
    escaped = normalized.replace(":", "\\:")
    return f"lut3d=file='{escaped}'"


def build_video_transform_filter(
    rotation: int = 0, flip_horizontal: bool = False, flip_vertical: bool = False
) -> str | None:
    """Build validated 90-degree rotation and flip filters for a video clip."""
    if not isinstance(rotation, int) or rotation not in (0, 90, 180, 270):
        raise ValueError("Rotation must be 0, 90, 180, or 270 degrees")
    if not isinstance(flip_horizontal, bool) or not isinstance(flip_vertical, bool):
        raise ValueError("Flip settings must be booleans")
    filters = []
    if rotation == 90:
        filters.append("transpose=clock")
    elif rotation == 180:
        filters.extend(("hflip", "vflip"))
    elif rotation == 270:
        filters.append("transpose=cclock")
    if flip_horizontal:
        filters.append("hflip")
    if flip_vertical:
        filters.append("vflip")
    return ",".join(filters) if filters else None



def build_export_canvas_filter(width: int = 1280, height: int = 720, fps: int = 30) -> str:
    """Build a validated scale-and-pad filter for a fixed export canvas."""
    if not isinstance(width, int) or not isinstance(height, int):
        raise ValueError("Export dimensions must be integers")
    if not 64 <= width <= 4096 or not 64 <= height <= 4096:
        raise ValueError("Export dimensions must be from 64 to 4096 pixels")
    if width % 2 or height % 2:
        raise ValueError("Export dimensions must be even for yuv420p")
    if not isinstance(fps, int) or not 1 <= fps <= 120:
        raise ValueError("Export frame rate must be from 1 to 120")
    return (
        f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,fps={fps}"
    )

def build_video_reframe_filter(
    zoom: float = 1.0, pan_x: float = 0.0, pan_y: float = 0.0,
    width: int = 1280, height: int = 720,
) -> str | None:
    """Build a centered or panned crop/letterbox filter after the base canvas is made."""
    values = (zoom, pan_x, pan_y)
    if any(not isinstance(value, (int, float)) or not math.isfinite(float(value)) for value in values):
        raise ValueError("Reframe values must be finite numbers")
    zoom, pan_x, pan_y = map(float, values)
    if not 0.5 <= zoom <= 2.5:
        raise ValueError("Zoom must be between 0.5 and 2.5")
    if not -1.0 <= pan_x <= 1.0 or not -1.0 <= pan_y <= 1.0:
        raise ValueError("Pan values must be between -1 and 1")
    if not isinstance(width, int) or not isinstance(height, int) or width < 2 or height < 2:
        raise ValueError("Canvas dimensions must be positive integers")
    if abs(zoom - 1.0) < 1e-9 and abs(pan_x) < 1e-9 and abs(pan_y) < 1e-9:
        return None
    scaled_w = f"trunc(iw*{zoom:.5f}/2)*2"
    scaled_h = f"trunc(ih*{zoom:.5f}/2)*2"
    if zoom >= 1.0:
        return (
            f"scale={scaled_w}:{scaled_h},"
            f"crop={width}:{height}:"
            f"x='(iw-{width})*(0.5+{pan_x:.5f}*0.5)':"
            f"y='(ih-{height})*(0.5+{pan_y:.5f}*0.5)'"
        )
    return (
        f"scale={scaled_w}:{scaled_h},"
        f"pad={width}:{height}:"
        f"x='(ow-iw)*(0.5+{pan_x:.5f}*0.5)':"
        f"y='(oh-ih)*(0.5+{pan_y:.5f}*0.5)'"
    )

def build_clip_video_filter(
    base_filter: str,
    global_adjustment: str | None = None,
    clip_adjustment: str | None = None,
) -> str:
    """Combine the base export filter with global and per-clip color adjustments."""
    if not isinstance(base_filter, str) or not base_filter.strip():
        raise ValueError("A non-empty base video filter is required")
    parts = [base_filter.strip()]
    for adjustment in (global_adjustment, clip_adjustment):
        if adjustment is not None:
            if not isinstance(adjustment, str) or not adjustment.strip():
                raise ValueError("Color adjustments must be non-empty filter strings")
            parts.append(adjustment.strip())
    return ",".join(parts)

def analyze_video_frame_scopes(image_bytes: bytes) -> dict:
    """Return RGB/luma histograms and clipping statistics for one decoded frame."""
    import io
    import numpy as np
    from PIL import Image

    if not isinstance(image_bytes, (bytes, bytearray)) or not image_bytes:
        raise ValueError("A non-empty encoded image is required")
    try:
        with Image.open(io.BytesIO(image_bytes)) as source:
            rgb = np.asarray(source.convert("RGB"), dtype=np.uint8)
    except Exception as exc:
        raise ValueError("Could not decode the video frame image") from exc
    if rgb.ndim != 3 or rgb.shape[2] != 3 or rgb.size == 0:
        raise ValueError("Decoded frame must be a non-empty RGB image")

    channels = {
        "red": np.bincount(rgb[:, :, 0].ravel(), minlength=256),
        "green": np.bincount(rgb[:, :, 1].ravel(), minlength=256),
        "blue": np.bincount(rgb[:, :, 2].ravel(), minlength=256),
    }
    luma = np.clip(
        0.2126 * rgb[:, :, 0].astype(np.float32)
        + 0.7152 * rgb[:, :, 1].astype(np.float32)
        + 0.0722 * rgb[:, :, 2].astype(np.float32),
        0, 255,
    ).astype(np.uint8)
    total = int(luma.size)
    luma_hist = np.bincount(luma.ravel(), minlength=256)
    return {
        "width": int(rgb.shape[1]),
        "height": int(rgb.shape[0]),
        "pixels": total,
        "rgb_histogram": {key: values.astype(int).tolist() for key, values in channels.items()},
        "luma_histogram": luma_hist.astype(int).tolist(),
        "mean_rgb": [round(float(rgb[:, :, channel].mean()), 2) for channel in range(3)],
        "mean_luma": round(float(luma.mean()), 2),
        "p95_luma": round(float(np.percentile(luma, 95)), 2),
        "shadow_clip_percent": round(float(np.count_nonzero(luma <= 2) * 100 / total), 3),
        "highlight_clip_percent": round(float(np.count_nonzero(np.any(rgb >= 254, axis=2)) * 100 / total), 3),
    }


def build_animated_reframe_filter(start_zoom=1.0, end_zoom=1.2, start_pan_x=0.0, end_pan_x=0.0, start_pan_y=0.0, end_pan_y=0.0, width=1280, height=720, duration=5.0, fps=30, easing="linear"):
    """Create frame-accurate zoompan motion with selectable interpolation easing."""
    vals=(start_zoom,end_zoom,start_pan_x,end_pan_x,start_pan_y,end_pan_y,duration,fps)
    if any(not isinstance(v,(int,float)) or not math.isfinite(float(v)) for v in vals): raise ValueError("Animation parameters must be finite numbers.")
    start_zoom,end_zoom,start_pan_x,end_pan_x,start_pan_y,end_pan_y,duration,fps=map(float,vals)
    if not (0.5<=start_zoom<=2.5 and 0.5<=end_zoom<=2.5): raise ValueError("Animation zoom values must be between 0.5 and 2.5.")
    if any(not -1<=v<=1 for v in (start_pan_x,end_pan_x,start_pan_y,end_pan_y)): raise ValueError("Animation pan must be between -1 and 1.")
    if not isinstance(width,int) or not isinstance(height,int) or width<64 or height<64 or width%2 or height%2: raise ValueError("Canvas dimensions must be even integers of at least 64.")
    if duration<=0 or fps<=0 or fps>120: raise ValueError("Duration and frame rate must be positive; frame rate max is 120.")
    if easing not in {"linear", "ease-in", "ease-out", "ease-in-out"}:
        raise ValueError("Animation easing must be linear, ease-in, ease-out, or ease-in-out.")
    frame_count=max(2, round(duration*fps))
    progress=f"min(max(on/{frame_count-1},0),1)"
    if easing=="ease-in":
        progress=f"({progress})*({progress})"
    elif easing=="ease-out":
        progress=f"(1-pow(1-({progress}),2))"
    elif easing=="ease-in-out":
        progress=f"if(lt(({progress}),0.5),2*({progress})*({progress}),1-pow(-2*({progress})+2,2)/2)"
    z=f'{start_zoom:.5f}+({end_zoom-start_zoom:.5f})*({progress})'
    px=f'{start_pan_x:.5f}+({end_pan_x-start_pan_x:.5f})*({progress})'
    py=f'{start_pan_y:.5f}+({end_pan_y-start_pan_y:.5f})*({progress})'
    x=f'(iw-iw/zoom)*(0.5+({px})*0.5)'; y=f'(ih-ih/zoom)*(0.5+({py})*0.5)'
    return f"zoompan=z='{z}':x='{x}':y='{y}':d=1:s={width}x{height}:fps={fps:g}"


def build_video_fade_filter(duration, fade_in=0.0, fade_out=0.0):
    """Build optional video opacity fades for a rendered clip segment."""
    vals=(duration,fade_in,fade_out)
    if any(not isinstance(v,(int,float)) or not math.isfinite(float(v)) for v in vals): raise ValueError("Fade values must be finite numbers.")
    duration,fade_in,fade_out=map(float,vals)
    if duration<=0 or fade_in<0 or fade_out<0 or fade_in>duration or fade_out>duration or fade_in+fade_out>duration: raise ValueError("Fade durations must fit within the clip duration.")
    filters=[]
    if fade_in>0: filters.append(f"fade=t=in:st=0:d={fade_in:.5f}")
    if fade_out>0: filters.append(f"fade=t=out:st={duration-fade_out:.5f}:d={fade_out:.5f}:alpha=0")
    return ",".join(filters)


def validate_title_overlay(title: str, start: float, end: float, timeline_duration: float,
                          font_size: int = 48, opacity: float = 100.0, position: str = "center") -> dict:
    """Validate a timed text/title overlay configuration."""
    title = str(title)
    start, end, timeline_duration, opacity = map(float, (start, end, timeline_duration, opacity))
    if not title.strip() or len(title) > 500:
        raise ValueError("Title text must contain 1–500 non-whitespace characters.")
    if not all(math.isfinite(v) for v in (start, end, timeline_duration, opacity)):
        raise ValueError("Title overlay values must be finite.")
    if timeline_duration <= 0 or start < 0 or end <= start or end > timeline_duration:
        raise ValueError("Title timing must be within the timeline and have positive duration.")
    if isinstance(font_size, bool) or not isinstance(font_size, int) or not 8 <= font_size <= 200:
        raise ValueError("Title font size must be an integer from 8 to 200.")
    if not 0 <= opacity <= 100:
        raise ValueError("Title opacity must be from 0 to 100.")
    positions = {"center", "top", "bottom"}
    if position not in positions:
        raise ValueError("Unsupported title position.")
    return {"text": title, "start": start, "end": end, "font_size": font_size,
            "opacity": opacity, "position": position}


def srt_to_ass_content(srt_text: str, font_size: int = 36, position: str = "bottom", duration: float | None = None, offset: float = 0.0, play_res_x: int = 1920, play_res_y: int = 1080, primary_color: str = "#FFFFFF", outline_color: str = "#000000", bold: bool = False, outline_width: int = 2, shadow: int = 1) -> str:
    """Convert basic SRT cues into a styled ASS subtitle file, validating cue timing."""
    import re
    font_size = int(font_size)
    if font_size < 8 or font_size > 120 or position not in {"bottom", "center", "top"}:
        raise ValueError("Invalid subtitle style settings.")
    outline_width, shadow = int(outline_width), int(shadow)
    if outline_width < 0 or outline_width > 10 or shadow < 0 or shadow > 10: raise ValueError("Invalid subtitle outline or shadow setting.")
    if duration is not None and (not math.isfinite(float(duration)) or float(duration) <= 0):
        raise ValueError("Timeline duration must be positive and finite.")
    def ass_color(hex_color):
        if not isinstance(hex_color,str) or not re.fullmatch(r"#[0-9A-Fa-f]{6}",hex_color): raise ValueError("Invalid subtitle color.")
        rr,gg,bb=(int(hex_color[i:i+2],16) for i in (1,3,5))
        return f"&H00{bb:02X}{gg:02X}{rr:02X}"
    primary_ass=ass_color(primary_color); outline_ass=ass_color(outline_color)
    play_res_x, play_res_y = int(play_res_x), int(play_res_y)
    if play_res_x < 1 or play_res_y < 1 or play_res_x > 8192 or play_res_y > 8192:
        raise ValueError("Invalid subtitle resolution.")
    offset = float(offset)
    if not math.isfinite(offset) or abs(offset) > 3600:
        raise ValueError("Subtitle offset must be finite and within one hour.")
    chunks = re.split(r"\n\s*\n", (srt_text or "").strip())
    cues=[]
    def stamp(value):
        match=re.fullmatch(r"(\d{2,}):(\d{2}):(\d{2}),(\d{3})", value.strip())
        if not match: raise ValueError("Invalid SRT timestamp.")
        h,m,s,ms=map(int,match.groups()); return h*3600+m*60+s+ms/1000
    for chunk in chunks:
        lines=chunk.strip().splitlines()
        if len(lines)<3: continue
        timing=lines[1].split("-->")
        if len(timing)!=2: raise ValueError("Invalid SRT cue line.")
        start,end=stamp(timing[0])+offset,stamp(timing[1].split()[0])+offset
        if end<=start: raise ValueError("Subtitle cue timing is invalid.")
        if end<=0: continue
        start=max(0.0,start)
        if duration is not None and end>float(duration)+0.01: raise ValueError("Subtitle cue exceeds timeline.")
        text="\\N".join(lines[2:]).replace("\\","\\\\").replace("{","\\{").replace("}","\\}")
        cues.append((start,end,text))
    if not cues: raise ValueError("No valid subtitle cues found.")
    align={"bottom":2,"center":5,"top":8}[position]
    def fmt(t):
        cs=int(round(t*100)); return f"{int(cs//360000):01d}:{int((cs//6000)%60):02d}:{int((cs//100)%60):02d}.{cs%100:02d}"
    header=f"""[Script Info]\nScriptType: v4.00+\nPlayResX: {play_res_x}\nPlayResY: {play_res_y}\n[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\nStyle: Default,Arial,{font_size},{primary_ass},&H000000FF,{outline_ass},&H64000000,{1 if bold else 0},0,0,0,100,100,0,0,1,{outline_width},{shadow},{align},60,60,45,1\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"""
    return header+"".join(f"Dialogue: 0,{fmt(a)},{fmt(b)},Default,,0,0,0,,{t}\n" for a,b,t in cues)


def set_bounded_cache_item(cache: dict, key, value, max_entries: int = 32) -> dict:
    """Insert or refresh one cache entry and evict oldest entries above the limit."""
    if not isinstance(cache, dict):
        raise ValueError("Cache must be a dictionary.")
    if isinstance(max_entries, bool) or not isinstance(max_entries, int) or max_entries < 1:
        raise ValueError("max_entries must be a positive integer.")
    cache.pop(key, None)
    cache[key] = value
    while len(cache) > max_entries:
        oldest_key = next(iter(cache))
        cache.pop(oldest_key, None)
    return cache


def prune_cache_items(cache: dict, valid_keys) -> dict:
    """Remove cached entries that no longer belong to active media/assets."""
    if not isinstance(cache, dict):
        raise ValueError("Cache must be a dictionary.")
    keep = set(valid_keys)
    for key in list(cache):
        if key not in keep:
            cache.pop(key, None)
    return cache



def prune_track_widget_state(session_state, active_audio_ids, active_visual_ids) -> int:
    """Drop widget state for audio/visual tracks that are no longer in the timeline."""
    active_by_prefix = {
        "aud_": {str(asset_id) for asset_id in active_audio_ids},
        "visual_": {str(visual_id) for visual_id in active_visual_ids},
    }
    removed = 0
    for key in list(session_state.keys()):
        key_text = str(key)
        for prefix, active_ids in active_by_prefix.items():
            if key_text.startswith(prefix):
                belongs_to_active_track = any(
                    key_text.endswith("_" + asset_id) for asset_id in active_ids
                )
                if not belongs_to_active_track:
                    session_state.pop(key, None)
                    removed += 1
                break
    return removed



CLIP_WIDGET_KEY_PREFIXES = (
    "clip_lut_upload_", "remove_clip_lut_", "clip_grade_preset_",
    "apply_clip_preset_", "clip_grade_", "clip_rotation_", "clip_flip_h_",
    "clip_flip_v_", "clip_reframe_zoom_", "clip_reframe_pan_x_",
    "clip_reframe_pan_y_", "motion_enabled_", "motion_sz_", "motion_ez_",
    "motion_sx_", "motion_ex_", "motion_sy_", "motion_ey_",
    "motion_easing_", "fade_in_video_", "fade_out_video_", "tin", "tout",
    "nudge_", "vstart", "snap_start_", "split", "up", "down",
    "duplicate_", "delete", "ripple_delete", "timeline_pick_",
)


def prune_clip_widget_state(session_state, active_clip_ids) -> int:
    """Drop widget state belonging to removed UUID-backed video clips only."""
    active_ids = {str(clip_id) for clip_id in active_clip_ids}
    removed = 0
    for key in list(session_state.keys()):
        key_text = str(key)
        if not key_text.startswith(CLIP_WIDGET_KEY_PREFIXES):
            continue
        # Clip IDs are UUID hex strings. Requiring that exact suffix prevents
        # broad prefixes such as "up" from deleting unrelated page state.
        candidate_id = key_text[-32:]
        if len(candidate_id) != 32 or any(char not in "0123456789abcdef" for char in candidate_id):
            continue
        # These compact widget keys have no separator; require an exact
        # prefix+UUID shape rather than matching unrelated page keys.
        if key_text.startswith(("up", "down", "split", "delete", "tin", "tout", "vstart")):
            if key_text not in {prefix + candidate_id for prefix in ("up", "down", "split", "delete", "tin", "tout", "vstart")}:
                continue
        if candidate_id not in active_ids:
            session_state.pop(key, None)
            removed += 1
    return removed
