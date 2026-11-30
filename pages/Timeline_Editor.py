import sys
from pathlib import Path

# Make repository-root modules importable even when this page is selected as
# Streamlit's main file instead of being launched through app.py.
APP_ROOT = Path(__file__).resolve().parent.parent
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

import streamlit as st

# Configure the page and render a visible startup marker before importing the
# editor's heavier modules. If an import fails, show the actual traceback
# instead of leaving the user with an unexplained blank/black page.
st.set_page_config(page_title="ZENITH Video Studio | Edit", page_icon="🎬", layout="wide")
st.title("✦ ZENITH VIDEO STUDIO")
st.caption("در حال راه‌اندازی ویرایشگر… / Starting the editing workspace…")

try:
    from studio_theme import apply_theme
    from studio_i18n import setup_language, tr
    import subprocess
    import json
    import tempfile
    from timeline import build_timeline_plan, build_transition_plan, calculate_unique_media_bytes, validate_visual_tracks, split_clip_at_playhead, build_visual_timing_filters, reorder_timeline_clip, reorder_timeline_clips_by_ids, move_timeline_clip_to_start, trim_timeline_clip, adjust_timed_track, parse_ffmpeg_duration, ffmpeg_has_video_stream, ffmpeg_has_audio_stream, validate_trim_range, build_volume_expression, ripple_delete_timeline_clip, snap_clip_start, duplicate_timeline_clip, push_timeline_history, undo_timeline_history, redo_timeline_history, set_bounded_cache_item, prune_cache_items, prune_track_widget_state, prune_clip_widget_state
    from streamlit_sortables import sort_items
    from timeline_drag_component import timeline_drag
    from download_utils import DownloadTooLargeError, save_bounded_fileobj, safe_file_suffix, validate_output_file, validate_image_fileobj, should_inline_preview, MAX_INLINE_VIDEO_PREVIEW_BYTES, MAX_INLINE_AUDIO_PREVIEW_BYTES, uploaded_file_identity
except Exception as startup_error:
    st.error("ویرایشگر هنگام بارگذاری یکی از وابستگی‌ها یا ماژول‌هایش متوقف شد. متن خطا برای تشخیص نمایش داده شده است.")
    st.exception(startup_error)
    st.stop()


def _run_timeline_editor():
    MAX_TIMELINE_MEDIA_BYTES = 200 * 1024 * 1024
    MAX_TIMELINE_TOTAL_MEDIA_BYTES = 1024 * 1024 * 1024
    MAX_TEXT_ASSET_BYTES = 10 * 1024 * 1024
    locale = setup_language()
    apply_theme(direction="rtl" if locale == "fa" else "ltr")
    
    # Premiere-inspired editing workspace with a restrained DaVinci-style finishing palette.
    st.markdown("""
    <style>
    :root { color-scheme: dark; }
    .block-container { max-width: 1900px !important; padding: .65rem 1.4rem 2.5rem !important; }
    [data-testid="stAppViewContainer"] { background: radial-gradient(ellipse at 50% -18%, #29251d 0%, #111214 42%, #090a0c 100%); }
    [data-testid="stSidebar"] { background:linear-gradient(180deg,#171719,#0d0e10); border-inline-end:1px solid #67532f; }
    .zenith-topbar { display:flex; align-items:center; justify-content:space-between; gap:16px; padding:13px 18px; margin:0 0 14px; border:1px solid #55462a; border-radius:12px; background:linear-gradient(110deg,#202124,#111214 62%,#211b11); box-shadow:0 12px 35px #0007; }
    .zenith-brand { color:#e4c577; font-size:19px; font-weight:850; letter-spacing:2px; }
    .zenith-subbrand { color:#aaa39a; font-size:10px; letter-spacing:2px; margin-top:3px; }
    .zenith-tools { display:flex; gap:6px; flex-wrap:wrap; justify-content:flex-end; }
    .zenith-tool { color:#bdb8ae; border:1px solid #393a3d; background:#151619; border-radius:6px; padding:8px 12px; font-size:11px; letter-spacing:.5px; }
    .zenith-tool.active { color:#f0d48b; border-color:#a78648; background:linear-gradient(180deg,#3a3020,#241e14); box-shadow:inset 0 1px #e6c77a22; }
    .zenith-panel { border:1px solid #393a3d; border-radius:10px; background:linear-gradient(145deg,#1c1d20,#111214); padding:12px 13px; min-height:110px; box-shadow:0 8px 22px #0004; }
    .zenith-panel-title { color:#d9bd79; font-size:11px; font-weight:800; letter-spacing:1px; margin-bottom:10px; }
    .zenith-media-item { color:#d5d5d5; padding:7px 8px; margin:4px 0; border:1px solid #303136; border-radius:5px; background:#202226; font-size:11px; overflow-wrap:anywhere; }
    .zenith-muted { color:#858991; font-size:10px; }
    .zenith-screen { border:1px solid #51452f; border-radius:9px; background:linear-gradient(135deg,#07080b,#17191e); padding:9px; box-shadow:inset 0 0 28px #0008; }
    .zenith-screen-label { text-align:center; color:#b9b2a5; font-size:10px; padding:5px; letter-spacing:1.2px; border-bottom:1px solid #34312b; margin-bottom:8px; }
    .zenith-status { display:flex; justify-content:space-between; gap:10px; flex-wrap:wrap; color:#a5a5a5; font-size:10px; padding:9px 13px; border:1px solid #343538; border-radius:7px; background:#101113; margin:12px 0; }
    .zenith-track-label { color:#cbb57e; font-size:11px; font-weight:700; margin:10px 0 5px; }
    .zenith-timeline { border:1px solid #3c3d40; border-radius:10px; overflow:hidden; background:#101114; padding:12px; box-shadow:0 12px 28px #0005; }
    .zenith-ruler { display:flex; justify-content:space-between; color:#858991; font:10px/1.5 monospace; padding:0 3px 8px 116px; border-bottom:1px solid #37383b; margin-bottom:7px; }
    .zenith-lane { display:grid; grid-template-columns:108px minmax(0,1fr); gap:8px; align-items:center; min-height:36px; border-bottom:1px solid #27292d; padding:4px 0; }
    .zenith-lane-name { color:#aaa69d; font-size:10px; font-weight:700; letter-spacing:.5px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
    .zenith-lane-track { height:25px; position:relative; border-radius:4px; background:repeating-linear-gradient(90deg,#1b1d21 0,#1b1d21 calc(25% - 1px),#303237 25%); overflow:hidden; }
    .zenith-clip { position:absolute; top:2px; height:21px; border-radius:4px; color:#f4f4f4; font:10px/21px sans-serif; text-align:center; white-space:nowrap; overflow:hidden; padding:0 5px; box-sizing:border-box; border:1px solid #ffffff22; }
    .zenith-clip.video { background:linear-gradient(90deg,#315f87,#477fae); }
    .zenith-clip.visual { background:linear-gradient(90deg,#79602f,#b08b45); }
    .zenith-clip.audio { background:linear-gradient(90deg,#315f50,#39846b); }
    .zenith-clip.selected { outline:2px solid #f0d48b; outline-offset:1px; }
    .zenith-playhead { position:absolute; z-index:5; top:0; bottom:0; width:2px; background:#f0d48b; box-shadow:0 0 7px #f0d48b; pointer-events:none; }
    .zenith-playhead:before { content:""; position:absolute; top:0; left:-4px; width:10px; height:7px; background:#f0d48b; clip-path:polygon(0 0,100% 0,50% 100%); }
    div[data-testid="stExpander"] { border:1px solid #45413a; border-radius:9px; background:linear-gradient(145deg,#191a1c,#121315); }
    div[data-testid="stFileUploader"] { border:1px dashed #75613b; border-radius:9px; padding:5px; background:#171719; }
    .stButton>button { min-height:36px; }
    [data-testid="stMetric"] { background:linear-gradient(145deg,#1c1c1e,#131416); border:1px solid #51442c; border-radius:9px; padding:12px; }
    h1 { letter-spacing:.2px; }
    </style>
    <div class="zenith-topbar">
     <div><div class="zenith-brand">✦ ZENITH VIDEO STUDIO</div><div class="zenith-subbrand">PROFESSIONAL EDITING WORKSPACE</div></div>
     <div class="zenith-tools"><span class="zenith-tool active">⌖ EDIT</span><span class="zenith-tool">▤ MEDIA</span><span class="zenith-tool">◉ COLOR</span><span class="zenith-tool">♫ AUDIO</span><span class="zenith-tool">⇧ EXPORT</span></div>
    </div>
    """, unsafe_allow_html=True)
    st.title(tr("میز تدوین حرفه‌ای", "Professional Editing Workspace"))
    st.caption(tr("چیدمان الهام‌گرفته از Premiere Pro با فضای اصلاح رنگ به سبک DaVinci؛ سبک، مستقل و سازگار با سیستم‌های معمولی.", "Premiere-inspired editing layout with DaVinci-style finishing space — lightweight and independent."))
    st.info(tr("این محیط مستقل است و به پروژه‌های Documentary Editor و Auto Studio دست نمی‌زند.", "This workspace is independent and does not modify Documentary Editor or Auto Studio."))
    st.warning(tr("توجه: تایم‌لاین فعلاً فقط در نشست فعلی نگهداری می‌شود؛ کلیپ‌ها، تنظیمات و فایل‌های منبع به‌صورت پروژه دائمی ذخیره نمی‌شوند. پیش از بستن یا تازه‌سازی صفحه، خروجی MP4 را دانلود کن و فایل‌های اصلی را جداگانه نگه دار.", "Important: this timeline is currently session-based. Clips, edits and source uploads are not saved as a persistent project. Download the MP4 export before closing or refreshing, and keep your original media separately."))
    if st.session_state.get("timeline_notice"):
        st.success(st.session_state.pop("timeline_notice"))
    
    if "timeline_video" not in st.session_state:
        st.session_state.timeline_video = []
    if "timeline_audio" not in st.session_state:
        st.session_state.timeline_audio = []
    if "timeline_visual" not in st.session_state:
        st.session_state.timeline_visual = []
    if "timeline_undo" not in st.session_state:
        st.session_state.timeline_undo = []
    if "timeline_redo" not in st.session_state:
        st.session_state.timeline_redo = []
    
    def timeline_edit_state():
        return {
            "video": [dict(item) for item in st.session_state.timeline_video],
            "audio": [dict(item) for item in st.session_state.timeline_audio],
            "visual": [dict(item) for item in st.session_state.timeline_visual],
        }
    
    def checkpoint_timeline():
        push_timeline_history(st.session_state.timeline_undo, st.session_state.timeline_redo, timeline_edit_state(), 50)
    
    def restore_timeline_edit_state(state):
        st.session_state.timeline_video = state.get("video", [])
        st.session_state.timeline_audio = state.get("audio", [])
        st.session_state.timeline_visual = state.get("visual", [])
        for i, item in enumerate(st.session_state.timeline_audio):
            for suffix, field, default in [
                ("enabled", "enabled", True), ("solo", "solo", False), ("gain", "gain", 0.35),
                ("pan", "pan", 0.0), ("start", "start", 0.0), ("end", "end", 0.0),
                ("fi", "fade_in", 0.0), ("fo", "fade_out", 0.0),
            ]:
                st.session_state[f"aud_{suffix}_{item['asset_id']}"] = item.get(field, default)
        for i, item in enumerate(st.session_state.timeline_visual):
            for suffix, field, default in [
                ("position", "position", "بالا راست"), ("scale", "scale", 25),
                ("opacity", "opacity", 100), ("start", "start", 0.0),
                ("end", "end", 0.0), ("fade", "fade", 0.3),
            ]:
                st.session_state[f"visual_{suffix}_{item['visual_id']}"] = item.get(field, default)
    
    def record_timeline_snapshot(state):
        st.session_state.timeline_undo.append({
            key: [dict(item) for item in value] if isinstance(value, list) else value
            for key, value in state.items()
        })
        if len(st.session_state.timeline_undo) > 50:
            del st.session_state.timeline_undo[:-50]
        st.session_state.timeline_redo.clear()
    
    
    import uuid
    for legacy_index, legacy_clip in enumerate(st.session_state.timeline_video):
        legacy_clip.setdefault("clip_id", f"legacy-{legacy_index}-{legacy_clip.get('name', 'clip')}")
    for video_item in st.session_state.timeline_video:
        source = video_item.get("source")
        video_item.setdefault("upload_id", uploaded_file_identity(source) if source is not None else f"legacy:{video_item.get('name', '')}:{video_item.get('size', '')}")
    for audio_item in st.session_state.timeline_audio:
        audio_item.setdefault("asset_id", uuid.uuid4().hex)
        source = audio_item.get("source")
        audio_item.setdefault("upload_id", uploaded_file_identity(source) if source is not None else f"legacy:{audio_item.get('name', '')}:{audio_item.get('size', '')}")
    for visual_item in st.session_state.timeline_visual:
        visual_item.setdefault("visual_id", uuid.uuid4().hex)
        source = visual_item.get("source")
        visual_item.setdefault("upload_id", uploaded_file_identity(source) if source is not None else f"legacy:{visual_item.get('name', '')}:{visual_item.get('size', '')}")
    
    # Clean up widget state from clips removed in a previous rerun.
    # This runs before any clip-specific widgets are instantiated on this page.
    prune_clip_widget_state(
        st.session_state,
        [item["clip_id"] for item in st.session_state.timeline_video],
    )
    
    def move_clip(index, direction):
        try:
            checkpoint_timeline()
            st.session_state.timeline_video = reorder_timeline_clip(
                st.session_state.timeline_video, index, direction
            )
        except ValueError as exc:
            st.warning(tr("جابه‌جایی انجام نشد: ", "Clip move blocked: ") + str(exc))
    
    st.subheader(tr("۱ — وارد کردن رسانه", "1 — Import media"))
    videos = st.file_uploader(tr("ویدئوها (V1)", "Videos (V1)"), type=["mp4","mov","mkv","avi","webm"], accept_multiple_files=True, key="tl_v")
    audios = st.file_uploader(tr("فایل‌های صوتی", "Audio files"), type=["mp3","wav","m4a","aac","ogg"], accept_multiple_files=True, key="tl_a")
    if st.button(tr("افزودن رسانه", "Add media")):
        existing_media_uploads = {
            x.get("upload_id")
            for x in st.session_state.timeline_video + st.session_state.timeline_audio + st.session_state.timeline_visual
            if x.get("upload_id")
        }
        pending_videos = [f for f in (videos or []) if uploaded_file_identity(f) not in existing_media_uploads]
        pending_audios = [f for f in (audios or []) if uploaded_file_identity(f) not in existing_media_uploads]
        accepted_videos = []
        accepted_audios = []
        rejected = [f for f in pending_videos + pending_audios if int(f.size) > MAX_TIMELINE_MEDIA_BYTES]
        current_media_bytes = calculate_unique_media_bytes(st.session_state.timeline_video, st.session_state.timeline_audio, st.session_state.timeline_visual)
        remaining_media_bytes = max(0, MAX_TIMELINE_TOTAL_MEDIA_BYTES - current_media_bytes)
        for asset in pending_videos + pending_audios:
            asset_size = int(asset.size)
            if asset_size > MAX_TIMELINE_MEDIA_BYTES:
                continue
            if asset_size > remaining_media_bytes:
                st.error(tr(
                    f"افزودن {asset.name} از سقف مجموع ۱ گیگابایت رسانه تایم‌لاین عبور می‌کند.",
                    f"Adding {asset.name} would exceed the 1 GiB total timeline media limit."
                ))
                continue
            (accepted_videos if asset in pending_videos else accepted_audios).append(asset)
            remaining_media_bytes -= asset_size
        for f in rejected:
            st.error(tr(
                f"فایل {f.name} از سقف ۲۰۰ مگابایت بیشتر است و اضافه نشد.",
                f"{f.name} exceeds the 200 MiB per-file limit and was not added."
            ))
        if accepted_videos or accepted_audios:
            checkpoint_timeline()
        for f in accepted_videos:
            next_start = max(
                (float(x.get("start", 0.0)) + float(x.get("duration", 5.0))
                 for x in st.session_state.timeline_video),
                default=0.0,
            )
            import uuid
            source_duration = None
            try:
                import imageio_ffmpeg
                ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
                with tempfile.TemporaryDirectory() as probe_dir:
                    probe_suffix = Path(f.name).suffix.lower()
                    if probe_suffix not in {".mp4", ".mov", ".mkv", ".avi", ".webm"}:
                        probe_suffix = ".mp4"
                    probe_path = Path(probe_dir) / f"probe{probe_suffix}"
                    save_bounded_fileobj(f, probe_path, MAX_TIMELINE_MEDIA_BYTES)
                    probe = subprocess.run([ffmpeg, "-i", str(probe_path)], capture_output=True, text=True, timeout=45)
                    probe_diagnostic = (probe.stderr or "") + "\n" + (probe.stdout or "")
                    if not ffmpeg_has_video_stream(probe_diagnostic):
                        st.error(tr(
                            f"فایل {f.name} ترک ویدئویی قابل‌شناسایی ندارد و به تایم‌لاین اضافه نشد.",
                            f"{f.name} has no detectable video stream and was not added to the timeline."
                        ))
                        continue
                    source_duration = parse_ffmpeg_duration(probe_diagnostic)
            except DownloadTooLargeError:
                st.error(tr(f"فایل {f.name} از سقف مجاز بزرگ‌تر است و اضافه نشد.",
                            f"{f.name} exceeds the allowed size and was not added."))
                continue
            except Exception as exc:
                st.error(tr(
                    f"بررسی ویدئوی {f.name} ناموفق بود و فایل اضافه نشد: {exc}",
                    f"Could not validate video file {f.name}; it was not added: {exc}"
                ))
                continue
            initial_duration = source_duration or 5.0
            st.session_state.timeline_video.append({
                "clip_id": uuid.uuid4().hex, "upload_id": uploaded_file_identity(f), "name": f.name, "size": f.size,
                "duration": initial_duration, "source_duration": source_duration,
                "start": next_start, "trim_in": 0.0, "trim_out": initial_duration,
                "source": f,
            })
            if source_duration is None:
                st.warning(tr(f"مدت واقعی {f.name} شناسایی نشد؛ مقدار موقت ۵ ثانیه ثبت شد. قبل از خروجی، محدوده برش را بررسی کن.",
                              f"Could not read the duration of {f.name}; a temporary 5-second range was set. Verify the trim before export."))
        for f in accepted_audios:
            try:
                import imageio_ffmpeg
                ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
                with tempfile.TemporaryDirectory() as probe_dir:
                    probe_suffix = Path(f.name).suffix.lower()
                    if probe_suffix not in {".mp3", ".wav", ".m4a", ".aac", ".ogg"}:
                        probe_suffix = ".mp3"
                    probe_path = Path(probe_dir) / f"audio_probe{probe_suffix}"
                    save_bounded_fileobj(f, probe_path, MAX_TIMELINE_MEDIA_BYTES)
                    probe = subprocess.run([ffmpeg, "-i", str(probe_path)], capture_output=True, text=True, timeout=45)
                    probe_diagnostic = (probe.stderr or "") + "\n" + (probe.stdout or "")
                    if not ffmpeg_has_audio_stream(probe_diagnostic):
                        st.error(tr(
                            f"فایل {f.name} ترک صوتی قابل‌شناسایی ندارد و به تایم‌لاین اضافه نشد.",
                            f"{f.name} has no detectable audio stream and was not added to the timeline."
                        ))
                        continue
            except Exception as exc:
                st.error(tr(
                    f"بررسی فایل صوتی {f.name} ناموفق بود و فایل اضافه نشد: {exc}",
                    f"Could not validate audio file {f.name}; it was not added: {exc}"
                ))
                continue
            st.session_state.timeline_audio.append({"asset_id": uuid.uuid4().hex, "upload_id": uploaded_file_identity(f), "name":f.name,"size":f.size,"source":f})
        if accepted_videos or accepted_audios:
            st.success(tr("رسانه‌های مجاز اضافه شدند.", "Accepted media added."))
    
    # Apply deferred selection before the monitor and quick-clip widgets are created.
    pending_selection = st.session_state.pop("pending_timeline_selection", None)
    if pending_selection is not None and st.session_state.timeline_video:
        selected_index = min(max(0, int(pending_selection)), len(st.session_state.timeline_video) - 1)
        st.session_state["monitor_clip"] = selected_index
        st.session_state["quick_clip_select"] = selected_index
    
    # Interactive transport: playhead navigation and precise timeline scrubbing.
    timeline_total=max((float(item.get("start",0))+float(item.get("duration",0)) for item in st.session_state.timeline_video),default=0.0)
    timeline_total=max(timeline_total,0.1)
    if "timeline_playhead" not in st.session_state:
        st.session_state.timeline_playhead=0.0
    st.session_state.timeline_playhead=min(max(0.0,float(st.session_state.timeline_playhead)),timeline_total)
    st.markdown('<div class="zenith-panel"><div class="zenith-panel-title">◀◀ TRANSPORT / کنترل پخش</div>',unsafe_allow_html=True)
    transport_cols=st.columns([1,1,1,1,1,2])
    if transport_cols[0].button("⏮",key="playhead_home",help=tr("رفتن به ابتدای تایم‌لاین","Go to timeline start")):
        st.session_state.timeline_playhead=0.0
    if transport_cols[1].button("−1f",key="playhead_back",help=tr("یک فریم عقب","Step back one frame")):
        st.session_state.timeline_playhead=max(0.0,st.session_state.timeline_playhead-(1/30))
    if transport_cols[2].button("+1f",key="playhead_forward",help=tr("یک فریم جلو","Step forward one frame")):
        st.session_state.timeline_playhead=min(timeline_total,st.session_state.timeline_playhead+(1/30))
    if transport_cols[3].button("⏭",key="playhead_end",help=tr("رفتن به انتهای تایم‌لاین","Go to timeline end")):
        st.session_state.timeline_playhead=timeline_total
    transport_cols[4].markdown('<div class="zenith-muted" style="padding-top:10px">30 FPS · FRAME STEP 1/30s</div>',unsafe_allow_html=True)
    playhead=st.slider(tr("موقعیت پخش","Playhead position"),min_value=0.0,max_value=float(timeline_total),value=float(st.session_state.timeline_playhead),step=1/30,key="timeline_playhead",format="%.2f s")
    st.markdown(f'<div class="zenith-muted">{tr("زمان فعلی","Current time")}: <b style="color:#e4c577">{playhead:.2f}s</b> / {timeline_total:.2f}s</div></div>',unsafe_allow_html=True)
    if st.session_state.timeline_video:
        # Keep the active clip index valid after split/delete operations.
        active_idx = min(max(0, int(st.session_state.get("monitor_clip", 0))), len(st.session_state.timeline_video)-1)
        st.session_state["monitor_clip"] = active_idx
        clip_at_playhead=next((i for i,item in enumerate(st.session_state.timeline_video) if float(item.get("start",0)) <= playhead < float(item.get("start",0))+float(item.get("duration",0))),None)
        if clip_at_playhead is not None:
            st.session_state["monitor_clip"]=clip_at_playhead
    
    # Three-panel editing desk: media bin / program monitor / inspector.
    left_panel, center_panel, right_panel = st.columns([1.05, 2.25, 1.0], gap="medium")
    with left_panel:
        st.markdown('<div class="zenith-panel"><div class="zenith-panel-title">▤ MEDIA BIN / رسانه‌ها</div>', unsafe_allow_html=True)
        st.markdown(f'<div class="zenith-media-item">🎞️ V1 · {len(st.session_state.timeline_video)} {tr("کلیپ ویدئویی","video clips")}</div>', unsafe_allow_html=True)
        for media_item in st.session_state.timeline_video:
            safe_media_name = __import__("html").escape(str(media_item["name"]))
            st.markdown(f'<div class="zenith-media-item">▰ {safe_media_name}</div>', unsafe_allow_html=True)
        st.markdown(f'<div class="zenith-media-item">♫ A1+ · {len(st.session_state.timeline_audio)} {tr("فایل صوتی","audio files")}</div>', unsafe_allow_html=True)
        st.markdown('<div class="zenith-muted">MP4 · MOV · MKV · MP3 · WAV</div></div>', unsafe_allow_html=True)
    with center_panel:
        st.markdown('<div class="zenith-screen"><div class="zenith-screen-label">PROGRAM MONITOR · پیش‌نمایش</div>', unsafe_allow_html=True)
        if st.session_state.timeline_video:
            monitor_idx = st.selectbox(tr("کلیپ فعال","Active clip"), range(len(st.session_state.timeline_video)),
                format_func=lambda n: st.session_state.timeline_video[n]["name"], key="monitor_clip")
            monitor_clip = st.session_state.timeline_video[monitor_idx]
            monitor_local_time=max(0.0,playhead-float(monitor_clip.get("start",0)))
            monitor_source_time=float(monitor_clip.get("trim_in",0))+monitor_local_time
            if should_inline_preview(monitor_clip.get("size", 0), MAX_INLINE_VIDEO_PREVIEW_BYTES):
                st.video(monitor_clip["source"], start_time=int(monitor_source_time))
            else:
                st.caption(tr("پیش‌نمایش درون‌صفحه‌ای برای فایل‌های بالای ۱۰۰ مگابایت غیرفعال است تا حافظه حفظ شود؛ فایل همچنان برای تدوین و خروجی در دسترس است.",
                              "Inline preview is disabled for files over 100 MiB to conserve memory; the source remains available for editing and export."))
        else:
            st.markdown('<div style="height:230px;display:flex;align-items:center;justify-content:center;color:#777;font-size:14px">ZENITH · READY FOR MEDIA</div>', unsafe_allow_html=True)
        st.markdown('</div>', unsafe_allow_html=True)
    with right_panel:
        st.markdown('<div class="zenith-panel"><div class="zenith-panel-title">⚙ INSPECTOR / تنظیمات</div>', unsafe_allow_html=True)
        if st.session_state.timeline_video:
            active = st.session_state.timeline_video[st.session_state.get("monitor_clip", 0)]
            active_id = str(active.get("clip_id", st.session_state.get("monitor_clip", 0)))
            st.markdown(f'<div class="zenith-media-item">ACTIVE · {__import__("html").escape(str(active["name"]))}</div>', unsafe_allow_html=True)
            st.metric(tr("مدت کلیپ","Clip duration"), f'{float(active.get("duration", 0)):.1f} s')
            st.metric(tr("شروع تایم‌لاین","Timeline start"), f'{float(active.get("start", 0)):.1f} s')
            st.markdown("**" + tr("اصلاح رنگ مستقل این کلیپ", "Per-clip color correction") + "**")
            st.caption(tr("این تنظیمات فقط روی همین کلیپ در خروجی اعمال می‌شوند.", "These settings affect only this clip in the rendered output."))
            from timeline import validate_cube_lut
            uploaded_lut = st.file_uploader(
                tr("فایل LUT سه‌بعدی (.cube)", "3D LUT file (.cube)"),
                type=["cube"], key=f"clip_lut_upload_{active_id}",
                help=tr("LUT فقط روی همین کلیپ اعمال می‌شود.", "The LUT is applied only to this clip.")
            )
            if uploaded_lut is not None:
                if int(uploaded_lut.size) > MAX_TEXT_ASSET_BYTES:
                    st.error(tr("فایل LUT نباید بیشتر از ۱۰ مگابایت باشد.", "LUT files must be 10 MiB or smaller."))
                else:
                    try:
                        lut_bytes = uploaded_lut.getvalue()
                        lut_info = validate_cube_lut(lut_bytes)
                        active["lut_data"] = lut_bytes
                        active["lut_name"] = uploaded_lut.name
                        st.success(tr(f"LUT معتبر · اندازه {lut_info['size']}³", f"Valid LUT · size {lut_info['size']}³"))
                    except ValueError as lut_error:
                        st.error(tr("فایل LUT نامعتبر است: ", "Invalid LUT file: ") + str(lut_error))
            if active.get("lut_data"):
                lut_remove_cols = st.columns([3, 1])
                lut_remove_cols[0].caption(tr("LUT فعال: ", "Active LUT: ") + str(active.get("lut_name", "custom.cube")))
                if lut_remove_cols[1].button(tr("حذف", "Remove"), key=f"remove_clip_lut_{active_id}"):
                    active.pop("lut_data", None)
                    active.pop("lut_name", None)
                    st.rerun()
    
            from timeline import get_video_color_preset
            preset_names = ["Neutral", "High Contrast", "Soft", "Vivid", "Desaturated", "Black & White"]
            preset_key = f"clip_grade_preset_{active_id}"
            selected_preset = st.selectbox(
                tr("پیش‌تنظیم", "Preset"), preset_names,
                key=preset_key,
            )
            if st.button(tr("اعمال پیش‌تنظیم", "Apply preset"), key=f"apply_clip_preset_{active_id}"):
                preset_values = get_video_color_preset(selected_preset)
                active.update({
                    "color_brightness": preset_values["brightness"],
                    "color_contrast": preset_values["contrast"],
                    "color_saturation": preset_values["saturation"],
                    "color_gamma": preset_values["gamma"],
                    "color_temperature": 0,
                    "color_tint": 0,
                })
                for field, value in preset_values.items():
                    state_key = f"clip_grade_{field}_{active_id}"
                    st.session_state[state_key] = value
                st.session_state[f"clip_grade_temperature_{active_id}"] = 0
                st.session_state[f"clip_grade_tint_{active_id}"] = 0
                st.rerun()
    
            active_grade_cols = st.columns(2)
            active["color_brightness"] = active_grade_cols[0].slider(
                tr("روشنایی", "Brightness"), -0.20, 0.20,
                float(active.get("color_brightness", 0.0)), 0.01,
                key=f"clip_grade_brightness_{active_id}"
            )
            active["color_contrast"] = active_grade_cols[1].slider(
                tr("کنتراست", "Contrast"), 0.50, 1.50,
                float(active.get("color_contrast", 1.0)), 0.01,
                key=f"clip_grade_contrast_{active_id}"
            )
            active_grade_cols2 = st.columns(2)
            active["color_saturation"] = active_grade_cols2[0].slider(
                tr("اشباع رنگ", "Saturation"), 0.0, 2.0,
                float(active.get("color_saturation", 1.0)), 0.01,
                key=f"clip_grade_saturation_{active_id}"
            )
            active["color_gamma"] = active_grade_cols2[1].slider(
                "Gamma", 0.50, 2.00,
                float(active.get("color_gamma", 1.0)), 0.01,
                key=f"clip_grade_gamma_{active_id}"
            )
            active["color_temperature"] = st.slider(
                tr("دمای رنگ", "Color temperature"), -100, 100,
                int(active.get("color_temperature", 0)), 1,
                key=f"clip_grade_temperature_{active_id}",
                help=tr("مقادیر مثبت گرم‌تر و منفی سردتر هستند.", "Positive values are warmer; negative values are cooler.")
            )
            active["color_tint"] = st.slider(
                tr("ته‌رنگ سبز/ارغوانی", "Green / magenta tint"), -100, 100,
                int(active.get("color_tint", 0)), 1,
                key=f"clip_grade_tint_{active_id}"
            )
            st.markdown("**" + tr("تبدیل تصویر", "Transform") + "**")
            rotation_options = {
                "0°": 0, "90° ↻": 90, "180°": 180, "270° ↺": 270
            }
            rotation_label = st.selectbox(
                tr("چرخش", "Rotation"), list(rotation_options),
                index=list(rotation_options.values()).index(int(active.get("rotation", 0))),
                key=f"clip_rotation_{active_id}",
            )
            active["rotation"] = rotation_options[rotation_label]
            transform_cols = st.columns(2)
            active["flip_horizontal"] = transform_cols[0].checkbox(
                tr("وارونگی افقی", "Flip horizontal"),
                value=bool(active.get("flip_horizontal", False)),
                key=f"clip_flip_h_{active_id}",
            )
            active["flip_vertical"] = transform_cols[1].checkbox(
                tr("وارونگی عمودی", "Flip vertical"),
                value=bool(active.get("flip_vertical", False)),
                key=f"clip_flip_v_{active_id}",
            )
            active["reframe_zoom"] = st.slider(
                tr("بزرگ‌نمایی", "Zoom"), 0.5, 2.5,
                float(active.get("reframe_zoom", 1.0)), 0.05,
                key=f"clip_reframe_zoom_{active_id}"
            )
            pan_cols = st.columns(2)
            active["reframe_pan_x"] = pan_cols[0].slider(
                tr("جابجایی افقی", "Horizontal pan"), -1.0, 1.0,
                float(active.get("reframe_pan_x", 0.0)), 0.05,
                key=f"clip_reframe_pan_x_{active_id}"
            )
            active["reframe_pan_y"] = pan_cols[1].slider(
                tr("جابجایی عمودی", "Vertical pan"), -1.0, 1.0,
                float(active.get("reframe_pan_y", 0.0)), 0.05,
                key=f"clip_reframe_pan_y_{active_id}"
            )
            active["motion_enabled"] = st.checkbox(tr("حرکت تدریجی تصویر", "Animate motion"), bool(active.get("motion_enabled", False)), key=f"motion_enabled_{active_id}")
            if active["motion_enabled"]:
                motion_cols = st.columns(2)
                active["motion_start_zoom"] = motion_cols[0].slider(tr("زوم شروع", "Start zoom"), 0.5, 2.5, float(active.get("motion_start_zoom", 1.0)), 0.05, key=f"motion_sz_{active_id}")
                active["motion_end_zoom"] = motion_cols[1].slider(tr("زوم پایان", "End zoom"), 0.5, 2.5, float(active.get("motion_end_zoom", 1.2)), 0.05, key=f"motion_ez_{active_id}")
                motion_pan = st.columns(4)
                active["motion_start_pan_x"] = motion_pan[0].slider(tr("X شروع", "Start X"), -1.0, 1.0, float(active.get("motion_start_pan_x", 0.0)), 0.05, key=f"motion_sx_{active_id}")
                active["motion_end_pan_x"] = motion_pan[1].slider(tr("X پایان", "End X"), -1.0, 1.0, float(active.get("motion_end_pan_x", 0.0)), 0.05, key=f"motion_ex_{active_id}")
                active["motion_start_pan_y"] = motion_pan[2].slider(tr("Y شروع", "Start Y"), -1.0, 1.0, float(active.get("motion_start_pan_y", 0.0)), 0.05, key=f"motion_sy_{active_id}")
                active["motion_end_pan_y"] = motion_pan[3].slider(tr("Y پایان", "End Y"), -1.0, 1.0, float(active.get("motion_end_pan_y", 0.0)), 0.05, key=f"motion_ey_{active_id}")
                active["motion_easing"] = st.selectbox(
                    tr("نرمی حرکت", "Motion easing"),
                    ["linear", "ease-in", "ease-out", "ease-in-out"],
                    index=["linear", "ease-in", "ease-out", "ease-in-out"].index(active.get("motion_easing", "linear")),
                    format_func=lambda value: {
                        "linear": tr("خطی", "Linear"),
                        "ease-in": tr("شروع آرام", "Ease in"),
                        "ease-out": tr("پایان آرام", "Ease out"),
                        "ease-in-out": tr("شروع و پایان آرام", "Ease in-out"),
                    }[value],
                    key=f"motion_easing_{active_id}",
                )
                st.caption(tr("حرکت در خروجی نهایی اعمال می‌شود، پیش‌نمایش مانیتور ثابت است.", "Animation applies during export; monitor preview is a still frame."))
            fade_cols = st.columns(2)
            max_fade = max(0.1, min(5.0, float(active.get("duration", 5.0))/2))
            active["fade_in_video"] = fade_cols[0].slider(tr("فید ورود (ثانیه)", "Video fade-in (sec)"), 0.0, max_fade, float(active.get("fade_in_video", 0.0)), 0.1, key=f"fade_in_video_{active_id}")
            active["fade_out_video"] = fade_cols[1].slider(tr("فید خروج (ثانیه)", "Video fade-out (sec)"), 0.0, max_fade, float(active.get("fade_out_video", 0.0)), 0.1, key=f"fade_out_video_{active_id}")
    
    
    
    
        else:
            st.markdown('<div class="zenith-muted">'+tr("برای نمایش تنظیمات، رسانه وارد کن.","Import media to inspect clip settings.")+'</div>', unsafe_allow_html=True)
        st.markdown('</div>', unsafe_allow_html=True)
    
    st.subheader(tr("اسکوپ‌های تصویر و تحلیل فریم", "Video scopes & frame analysis"))
    st.caption(tr(
        "هیستوگرام RGB و روشنایی فریم فعلیِ کلیپ انتخاب‌شده را بررسی کن. این ابزار یک فریم در زمان مکان‌نما را تحلیل می‌کند، نه کل ویدئو.",
        "Inspect RGB and luma histograms for the selected clip at the current playhead. This analyzes one frame, not the entire video."
    ))
    if st.session_state.timeline_video:
        if st.button(tr("تحلیل فریم فعلی", "Analyze current frame"), key="analyze_video_frame_scopes"):
            scope_clip = st.session_state.timeline_video[st.session_state.get("monitor_clip", 0)]
            scope_local = max(0.0, playhead - float(scope_clip.get("start", 0)))
            scope_source_time = float(scope_clip.get("trim_in", 0)) + scope_local
            try:
                import imageio_ffmpeg
                ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
                with tempfile.TemporaryDirectory() as scope_dir:
                    scope_path = Path(scope_dir) / ("source" + safe_file_suffix(scope_clip["name"], {".mp4", ".mov", ".mkv", ".avi", ".webm"}, ".mp4"))
                    save_bounded_fileobj(scope_clip["source"], scope_path, MAX_TIMELINE_MEDIA_BYTES)
                    frame_run = subprocess.run(
                        [ffmpeg, "-hide_banner", "-loglevel", "error", "-ss", f"{scope_source_time:.4f}",
                         "-i", str(scope_path), "-frames:v", "1", "-vf", "scale=640:-2",
                         "-f", "image2pipe", "-vcodec", "png", "pipe:1"],
                        capture_output=True, timeout=45,
                    )
                    if frame_run.returncode != 0 or not frame_run.stdout:
                        raise RuntimeError((frame_run.stderr or b"Frame extraction failed").decode("utf-8", "replace")[-1000:])
                    from timeline import analyze_video_frame_scopes
                    scope_result = analyze_video_frame_scopes(frame_run.stdout)
                    st.session_state["video_scope_result"] = {
                        "clip_id": scope_clip.get("clip_id"), "time": scope_source_time,
                        "frame": frame_run.stdout, "analysis": scope_result,
                    }
            except Exception as exc:
                st.error(tr("تحلیل فریم ناموفق بود: ", "Frame analysis failed: ") + str(exc))
        scope_saved = st.session_state.get("video_scope_result")
        if scope_saved and scope_saved.get("clip_id") == st.session_state.timeline_video[st.session_state.get("monitor_clip", 0)].get("clip_id"):
            scope_data = scope_saved["analysis"]
            scope_cols = st.columns([1, 1, 1, 1])
            scope_cols[0].metric(tr("میانگین روشنایی", "Mean luma"), f'{scope_data["mean_luma"]:.1f}/255')
            scope_cols[1].metric(tr("صدک ۹۵ روشنایی", "Luma 95th percentile"), f'{scope_data["p95_luma"]:.1f}')
            scope_cols[2].metric(tr("سایه‌های بریده", "Crushed shadows"), f'{scope_data["shadow_clip_percent"]:.2f}%')
            scope_cols[3].metric(tr("هایلایت‌های بریده", "Clipped highlights"), f'{scope_data["highlight_clip_percent"]:.2f}%')
            scope_left, scope_right = st.columns([1, 2])
            with scope_left:
                st.image(scope_saved["frame"], caption=tr("فریم تحلیل‌شده", "Analyzed frame"), use_container_width=True)
                st.caption(tr(f'اندازه: {scope_data["width"]}×{scope_data["height"]} · زمان منبع: {scope_saved["time"]:.2f}s',
                              f'Frame: {scope_data["width"]}×{scope_data["height"]} · source time: {scope_saved["time"]:.2f}s'))
            with scope_right:
                st.markdown("**RGB Parade / Histogram**")
                st.line_chart({
                    "Red": scope_data["rgb_histogram"]["red"],
                    "Green": scope_data["rgb_histogram"]["green"],
                    "Blue": scope_data["rgb_histogram"]["blue"],
                }, height=230)
                st.markdown("**Luma Histogram**")
                st.area_chart({"Luma": scope_data["luma_histogram"]}, height=150)
                st.markdown("**False Color / Exposure Preview**")
                threshold_cols = st.columns(2)
                shadow_limit = threshold_cols[0].slider(
                    tr("آستانه سایه", "Shadow threshold"), 0, 120, 24,
                    key="scope_false_color_shadow"
                )
                highlight_limit = threshold_cols[1].slider(
                    tr("آستانه هایلایت", "Highlight threshold"), 135, 255, 235,
                    key="scope_false_color_highlight"
                )
                if shadow_limit >= highlight_limit:
                    st.warning(tr("آستانه سایه باید کمتر از آستانه هایلایت باشد.", "Shadow threshold must be lower than highlight threshold."))
                else:
                    from timeline import build_exposure_false_color_preview
                    false_color_png = build_exposure_false_color_preview(
                        scope_saved["frame"], int(shadow_limit), int(highlight_limit)
                    )
                    st.image(
                        false_color_png,
                        caption=tr("آبی: سایه عمیق · سبز: میانه · زرد: روشن · قرمز/راه‌راه: هایلایت نزدیک به کلیپ",
                                   "Blue: deep shadows · Green: midtones · Yellow: bright · Red/zebra: near-clipped highlights"),
                        use_container_width=True,
                    )
                    st.markdown("**Luma Waveform Monitor**")
                    from timeline import build_luma_waveform_preview
                    waveform_png = build_luma_waveform_preview(scope_saved["frame"])
                    st.image(
                        waveform_png,
                        caption=tr("موقعیت افقی تصویر از چپ به راست؛ ارتفاع نمودار سطح روشنایی را نشان می‌دهد.",
                                   "Image position runs left to right; vertical position represents luma level."),
                        use_container_width=True,
                    )
                    st.markdown("**Vectorscope / Chroma Distribution**")
                    from timeline import build_vectorscope_preview
                    vectorscope_png = build_vectorscope_preview(scope_saved["frame"])
                    st.image(
                        vectorscope_png,
                        caption=tr("پراکندگی رنگ‌ها در فضای Cb/Cr؛ مرکز نشان‌دهنده رنگ خنثی است.",
                                   "Color distribution in Cb/Cr space; the center represents neutral chroma."),
                        use_container_width=True,
                    )
                    st.markdown("**RGB Parade**")
                    from timeline import build_rgb_parade_preview
                    rgb_parade_png = build_rgb_parade_preview(scope_saved["frame"])
                    st.image(
                        rgb_parade_png,
                        caption=tr("سه نمودار مستقل قرمز، سبز و آبی؛ برای مقایسه تعادل کانال‌ها در سراسر عرض تصویر.",
                                   "Separate red, green, and blue waveforms for comparing channel balance across the image."),
                        use_container_width=True,
                    )
    
    
    
    
            st.caption(tr("این نمودارها ابزار کمکی‌اند؛ تشخیص نوردهی و رنگ نهایی همچنان به نمایشگر کالیبره و بررسی چشمی نیاز دارد.",
                          "These scopes are assistive; final exposure and color decisions still require a calibrated display and visual review."))
    else:
        st.info(tr("برای تحلیل، ابتدا یک کلیپ ویدئویی وارد کن.", "Import a video clip to analyze a frame."))
    
    st.markdown('<div class="zenith-status"><span>● '+tr("وضعیت: آماده","STATUS: READY")+'</span><span>V1 · VIDEO &nbsp; | &nbsp; A1 · AUDIO &nbsp; | &nbsp; 30 FPS</span><span>ZENITH ENGINE</span></div>', unsafe_allow_html=True)
    
    st.divider()
    st.subheader(tr("۲ — تنظیمات کلیپ و ابزارهای تدوین", "2 — Clip controls and editing tools"))
    if st.session_state.timeline_video:
        st.markdown("#### " + tr("جابجایی مستقیم کلیپ‌ها با Drag & Drop", "Drag & Drop clip ordering"))
        st.caption(tr("کلیپ‌ها را با ماوس بکش و در ترتیب جدید رها کن. جایگاه زمانی و فاصله‌های بین کلیپ‌ها به‌صورت امن دوباره محاسبه می‌شوند؛ برش فایل اصلی تغییر نمی‌کند.", "Drag clips into a new order. Timeline positions and existing gaps are recalculated safely; source trims remain unchanged."))
        drag_items = [
            f"{clip['clip_id']} :: {clip['name']}"
            for clip in sorted(st.session_state.timeline_video, key=lambda item: (float(item.get('start', 0.0)), str(item.get('clip_id', ''))))
        ]
        drag_style = """
        .sortable-component { background:#111214; border:1px solid #55462a; border-radius:9px; padding:9px; }
        .sortable-container { display:flex; flex-direction:row; flex-wrap:nowrap; gap:8px; overflow-x:auto; min-height:62px; }
        .sortable-container-body { display:flex; flex-direction:row; flex-wrap:nowrap; gap:8px; }
        .sortable-item { background:linear-gradient(110deg,#315f87,#477fae); color:#fff; border:1px solid #8eafd0; border-radius:6px; min-width:150px; padding:12px 14px; cursor:grab; font-weight:650; }
        .sortable-item:hover { border-color:#f0d48b; }
        .sortable-item.sortable-chosen { background:linear-gradient(110deg,#79602f,#b08b45); }
        """
        dragged_items = sort_items(drag_items, direction="horizontal", custom_style=drag_style, key="timeline_drag_drop_lane")
        dragged_ids = [str(item).split(" :: ", 1)[0] for item in dragged_items]
        current_ids = [str(item).split(" :: ", 1)[0] for item in drag_items]
        if dragged_ids != current_ids:
            try:
                checkpoint_timeline()
                st.session_state.timeline_video = reorder_timeline_clips_by_ids(st.session_state.timeline_video, dragged_ids)
                st.session_state["monitor_clip"] = next((i for i, item in enumerate(st.session_state.timeline_video) if item.get("clip_id") == dragged_ids[0]), 0)
                st.session_state["timeline_notice"] = tr("ترتیب کلیپ‌ها با Drag & Drop تغییر کرد؛ می‌توانی با Undo برگردانی.", "Clip order changed by drag & drop. Use Undo to revert.")
                st.rerun()
            except (ValueError, KeyError) as exc:
                st.error(tr("تغییر ترتیب انجام نشد: ", "Drag reorder was rejected: ") + str(exc))
    
    history_cols = st.columns([1, 1, 4])
    if history_cols[0].button("↶ Undo", key="timeline_undo_button", disabled=not st.session_state.timeline_undo):
        restore_timeline_edit_state(undo_timeline_history(st.session_state.timeline_undo, st.session_state.timeline_redo, timeline_edit_state()))
        st.session_state["monitor_clip"] = min(int(st.session_state.get("monitor_clip", 0)), max(0, len(st.session_state.timeline_video)-1))
        st.session_state["timeline_notice"] = tr("آخرین تغییر تایم‌لاین برگردانده شد.", "Last timeline edit undone.")
        st.rerun()
    if history_cols[1].button("↷ Redo", key="timeline_redo_button", disabled=not st.session_state.timeline_redo):
        restore_timeline_edit_state(redo_timeline_history(st.session_state.timeline_undo, st.session_state.timeline_redo, timeline_edit_state()))
        st.session_state["monitor_clip"] = min(int(st.session_state.get("monitor_clip", 0)), max(0, len(st.session_state.timeline_video)-1))
        st.session_state["timeline_notice"] = tr("تغییر تایم‌لاین دوباره اعمال شد.", "Timeline edit redone.")
        st.rerun()
    history_cols[2].caption(tr("Undo/Redo تا ۵۰ مرحله برای کلیپ‌ها و تنظیمات ترک‌های صوتی و تصویری؛ فایل‌های اصلی کپی نمی‌شوند.", "Up to 50 history steps for clips and audio/visual track settings. Source media is referenced, not duplicated."))
    if st.session_state.timeline_video:
        st.markdown('<div class="zenith-panel-title">✦ QUICK CLIP CONTROL / کنترل سریع کلیپ</div>', unsafe_allow_html=True)
        quick_idx = st.selectbox(
            tr("کلیپ موردنظر", "Selected clip"),
            range(len(st.session_state.timeline_video)),
            index=min(int(st.session_state.get("monitor_clip", 0)), len(st.session_state.timeline_video)-1),
            format_func=lambda n: st.session_state.timeline_video[n]["name"],
            key="quick_clip_select",
        )
        quick_clip = st.session_state.timeline_video[quick_idx]
        current_start = float(quick_clip.get("start", 0))
        quick_cols = st.columns([1.25, 1, 1, 1, 1, 1, 1])
        quick_cols[0].metric(tr("شروع فعلی", "Current start"), f'{current_start:.2f}s')
        if quick_cols[1].button("−0.5s", key="quick_move_half_left", help=tr("نیم ثانیه به عقب", "Move half a second earlier")):
            checkpoint_timeline()
            quick_clip["start"] = max(0.0, current_start - 0.5)
            st.rerun()
        if quick_cols[2].button("+0.5s", key="quick_move_half_right", help=tr("نیم ثانیه به جلو", "Move half a second later")):
            checkpoint_timeline()
            quick_clip["start"] = current_start + 0.5
            st.rerun()
        if quick_cols[3].button("−1f", key="quick_move_frame_left", help=tr("یک فریم به عقب", "Move one frame earlier")):
            checkpoint_timeline()
            quick_clip["start"] = max(0.0, current_start - 1/30)
            st.rerun()
        if quick_cols[4].button("+1f", key="quick_move_frame_right", help=tr("یک فریم به جلو", "Move one frame later")):
            checkpoint_timeline()
            quick_clip["start"] = current_start + 1/30
            st.rerun()
        if quick_cols[5].button(tr("روی نشانگر", "To playhead"), key="quick_move_to_playhead",
                                help=tr("ابتدای کلیپ را دقیقاً روی نشانگر پخش قرار بده", "Align the clip start exactly with the playhead")):
            checkpoint_timeline()
            quick_clip["start"] = float(st.session_state.get("timeline_playhead", 0.0))
            st.rerun()
        if quick_cols[6].button(tr("مانیتور", "Monitor"), key="quick_load_monitor"):
            st.session_state["monitor_clip"] = quick_idx
            st.session_state["timeline_playhead"] = current_start
            st.rerun()
        st.caption(tr("برای جابه‌جایی سریع از نیم‌ثانیه و برای تنظیم دقیق از یک فریم استفاده کن؛ می‌توانی ابتدای کلیپ را روی نشانگر پخش هم قرار بدهی. فاصله خالی مجاز است و هم‌پوشانی هنگام خروجی بررسی می‌شود.", "Use half-second steps for quick positioning and one-frame steps for precision, or align the clip start to the playhead. Gaps are allowed; overlaps are validated before export."))
    clip_snapshot_before_controls = timeline_edit_state()
    clip_state_before_controls = [{k: v for k, v in item.items() if k != "source"} for item in st.session_state.timeline_video]
    for i, clip in enumerate(st.session_state.timeline_video):
        with st.expander(f"V1 · {clip['name']}" + (f" · {clip['segment_label']}" if clip.get("segment_label") else "") + (f" · {clip['copy_label']}" if clip.get("copy_label") else ""), expanded=False):
            source_duration = clip.get("source_duration")
            trim_in_key, trim_out_key = f"tin{clip['clip_id']}", f"tout{clip['clip_id']}"
            st.session_state.setdefault(trim_in_key, float(clip.get("trim_in", 0)))
            st.session_state.setdefault(trim_out_key, float(clip.get("trim_out", 5)))
            nudge_cols = st.columns([1.2, 1, 1, 1, 1, 1, 1])
            nudge_cols[0].markdown("**FRAME NUDGE · 30 FPS**")
            nudge_actions = [("trim_in", -1, "IN −1f"), ("trim_in", 1, "IN +1f"), ("trim_out", -1, "OUT −1f"), ("trim_out", 1, "OUT +1f"), ("start", -1, "START −1f"), ("start", 1, "START +1f")]
            for nudge_col, (field, delta, label) in zip(nudge_cols[1:], nudge_actions):
                if nudge_col.button(label, key=f"nudge_{field}_{delta}_{clip['clip_id']}"):
                    from timeline import adjust_clip_edit
                    checkpoint_timeline()
                    adjusted = adjust_clip_edit(clip, field, delta, 30)
                    clip.update(adjusted)
                    st.session_state[trim_in_key] = adjusted["trim_in"]
                    st.session_state[trim_out_key] = adjusted["trim_out"]
                    st.rerun()
            col1,col2,col3 = st.columns(3)
            trim_in_value = col1.number_input(
                tr("شروع برش (ثانیه)", "Trim in (seconds)"), min_value=0.0,
                max_value=max(0.0, float(source_duration) - 0.1) if source_duration else None,
                value=float(clip.get("trim_in", 0)), step=0.1, key=trim_in_key,
            )
            trim_out_value = col2.number_input(
                tr("پایان برش (ثانیه)", "Trim out (seconds)"), min_value=0.1,
                max_value=float(source_duration) if source_duration else None,
                value=float(clip.get("trim_out", 5)), step=0.1, key=trim_out_key,
            )
            start_key = f"vstart{clip['clip_id']}"
            if st.button(
                tr("⌖ چسباندن به نزدیک‌ترین لبه", "⌖ Snap to nearest edge"),
                key=f"snap_start_{clip['clip_id']}",
                help=tr("اگر یک لبه معتبر در فاصله حداکثر ۰٫۱۵ ثانیه باشد، شروع کلیپ دقیقاً روی آن قرار می‌گیرد؛ مدت کلیپ تغییر نمی‌کند.",
                        "Snap to a valid edge within 0.15 seconds. Clip duration remains unchanged."),
            ):
                try:
                    proposed = float(st.session_state.get(start_key, clip.get("start", 0.0)))
                    checkpoint_timeline()
                    snapped = snap_clip_start(st.session_state.timeline_video, i, proposed, 0.15)
                    clip.update(snapped)
                    st.session_state[start_key] = float(snapped["start"])
                    st.success(tr(f"شروع کلیپ روی {snapped['start']:.3f} ثانیه تنظیم شد.",
                                  f"Clip start snapped to {snapped['start']:.3f} seconds."))
                    st.rerun()
                except (ValueError, IndexError) as exc:
                    st.error(tr("امکان چسباندن وجود ندارد: ", "Snap unavailable: ") + str(exc))
            clip["start"] = col3.number_input(
                tr("شروع روی تایم‌لاین (ثانیه)", "Timeline start (seconds)"),
                min_value=0.0, value=float(clip.get("start", 0)), step=0.5,
                key=start_key,
            )
            try:
                trim_values = validate_trim_range(trim_in_value, trim_out_value, source_duration)
                clip.update(trim_values)
                st.write(tr("مدت انتخابی", "Selected duration") + f": {clip['duration']:.2f} s")
                if source_duration:
                    st.caption(tr(f"مدت فایل اصلی: {source_duration:.2f} ثانیه", f"Source duration: {source_duration:.2f} seconds"))
            except ValueError as exc:
                st.error(tr("محدوده برش معتبر نیست: ", "Invalid trim range: ") + str(exc))
                clip["duration"] = 0.0
            can_split_here = float(clip.get("start", 0)) < playhead < float(clip.get("start", 0)) + float(clip.get("duration", 0))
            if st.button(
                tr("✂️ برش در محل نشانگر پخش", "✂️ Split at playhead"),
                key=f"split{clip['clip_id']}",
                disabled=not can_split_here,
                help=tr("نشانگر پخش باید داخل همین کلیپ باشد.", "The playhead must be inside this clip."),
            ):
                checkpoint_timeline()
                left_segment, right_segment = split_clip_at_playhead(clip, playhead)
                st.session_state.timeline_video[i:i+1] = [left_segment, right_segment]
                st.session_state["monitor_clip"] = i
                st.rerun()
            left,right = st.columns(2)
            if left.button(tr("⬆️ جابه‌جایی به بالا", "⬆️ Move up"), key=f"up{clip['clip_id']}"):
                move_clip(i,-1); st.rerun()
            if right.button(tr("⬇️ جابه‌جایی به پایین", "⬇️ Move down"), key=f"down{clip['clip_id']}"):
                move_clip(i,1); st.rerun()
            if st.button(
                tr("⧉ کپی‌کردن کلیپ در انتهای تایم‌لاین", "⧉ Duplicate clip at timeline end"),
                key=f"duplicate_{clip['clip_id']}",
                help=tr("یک نسخه مستقل با همان فایل و تنظیمات برش در انتهای تایم‌لاین می‌سازد.",
                        "Create a separate clip instance using the same media and trim at the end of the timeline."),
            ):
                try:
                    checkpoint_timeline()
                    st.session_state.timeline_video = duplicate_timeline_clip(st.session_state.timeline_video, i)
                    st.session_state["pending_timeline_selection"] = len(st.session_state.timeline_video) - 1
                    st.session_state["timeline_notice"] = tr("کلیپ کپی شد و در انتهای تایم‌لاین قرار گرفت.", "Clip duplicated at the end of the timeline.")
                    st.rerun()
                except (ValueError, IndexError) as exc:
                    st.error(tr("کپی کلیپ انجام نشد: ", "Clip duplication failed: ") + str(exc))
            delete_cols = st.columns(2)
            if delete_cols[0].button(tr("حذف معمولی", "Delete"), key=f"delete{clip['clip_id']}"):
                checkpoint_timeline()
                st.session_state.timeline_video.pop(i)
                st.session_state["monitor_clip"] = max(0, min(i, len(st.session_state.timeline_video) - 1))
                st.rerun()
            if delete_cols[1].button(tr("حذف و بستن فاصله", "Ripple delete"), key=f"ripple_delete{clip['clip_id']}",
                                     help=tr("این کلیپ حذف می‌شود و کلیپ‌های بعدی به‌اندازه مدت آن به چپ می‌آیند؛ فاصله‌های دیگر حفظ می‌شوند.",
                                             "Remove this clip and shift later clips left by its duration, preserving other gaps.")):
                try:
                    checkpoint_timeline()
                    st.session_state.timeline_video = ripple_delete_timeline_clip(st.session_state.timeline_video, i)
                    st.session_state["monitor_clip"] = max(0, min(i, len(st.session_state.timeline_video) - 1))
                    st.rerun()
                except ValueError as exc:
                    st.error(tr("حذف موجی انجام نشد: ", "Ripple delete blocked: ") + str(exc))
    
    clip_state_after_controls = [{k: v for k, v in item.items() if k != "source"} for item in st.session_state.timeline_video]
    if clip_state_after_controls != clip_state_before_controls:
        record_timeline_snapshot(clip_snapshot_before_controls)
    
    st.subheader(tr("۳ — مانیتور صدا", "3 — Audio monitor"))
    if st.session_state.timeline_audio:
        ai = st.selectbox(tr("انتخاب فایل صوتی", "Select audio file"),range(len(st.session_state.timeline_audio)),format_func=lambda n:st.session_state.timeline_audio[n]["name"],key="preview_a")
        audio_item = st.session_state.timeline_audio[ai]
        if should_inline_preview(audio_item.get("size", 0), MAX_INLINE_AUDIO_PREVIEW_BYTES):
            st.audio(audio_item["source"])
        else:
            st.caption(tr("پیش‌نمایش صوتی فایل‌های بالای ۳۲ مگابایت غیرفعال است؛ فایل همچنان قابل تدوین و خروجی است.",
                          "Inline audio preview is disabled for files over 32 MiB; the source remains available for editing and export."))
    
    st.subheader(tr("۴ — برش و خروجی مستقل", "4 — Trim and export"))
    st.caption(tr("فایل اصلی تغییر نمی‌کند؛ یک فایل جدید ساخته می‌شود.", "The source file remains unchanged; a new file is created."))
    if st.session_state.timeline_video:
        idx=st.selectbox(tr("انتخاب کلیپ برای برش", "Select clip to trim"),range(len(st.session_state.timeline_video)),format_func=lambda n:st.session_state.timeline_video[n]["name"],key="trim_export_select")
        clip=st.session_state.timeline_video[idx]
        if st.button(tr("استخراج بخش انتخابی", "Export selected section")):
            try:
                import imageio_ffmpeg
                ffmpeg=imageio_ffmpeg.get_ffmpeg_exe()
                with tempfile.TemporaryDirectory() as td:
                    inp=Path(td)/("input"+safe_file_suffix(clip["name"], {".mp4", ".mov", ".mkv", ".avi", ".webm"}, ".mp4")); out=Path(td)/"trimmed.mp4"
                    save_bounded_fileobj(clip["source"], inp, MAX_TIMELINE_MEDIA_BYTES)
                    cmd=[ffmpeg,"-y","-i",str(inp),"-ss",str(clip["trim_in"]),"-t",str(clip["trim_out"]-clip["trim_in"]),"-c:v","libx264","-preset","ultrafast","-crf","23","-c:a","aac","-movflags","+faststart",str(out)]
                    result=subprocess.run(cmd,capture_output=True,text=True,timeout=240)
                    if result.returncode or not out.exists(): st.error(tr("برش ناموفق بود؛ احتمالاً کدک یا فرمت پشتیبانی نشده.", "Trim failed. The codec or format may be unsupported."))
                    else:
                        validate_output_file(out, ffmpeg=ffmpeg)
                        if should_inline_preview(out.stat().st_size, MAX_INLINE_VIDEO_PREVIEW_BYTES):
                            st.video(str(out))
                        else:
                            st.info(tr("پیش‌نمایش غیرفعال شد تا حافظه حفظ شود؛ فایل کامل برای دانلود آماده است.",
                                       "Preview skipped to conserve memory; the full file is ready to download."))
                        with out.open("rb") as download_file:
                            st.download_button(tr("دانلود کلیپ برش‌خورده", "Download trimmed clip"),data=download_file,file_name=Path(clip["name"]).stem+"_trim.mp4",mime="video/mp4")
            except subprocess.TimeoutExpired:
                st.error(tr("زمان مجاز برش تمام شد؛ فایل کوتاه‌تر یا سبک‌تری انتخاب کن.", "Clip trimming timed out; try a shorter or smaller source file."))
            except Exception as e: st.error(tr("خطا", "Error") + f": {e}")
    
    st.subheader(tr("۵ — میکس چندلایه صدا", "5 — Multitrack audio mix"))
    st.subheader(tr("تنظیمات آماده صدای گوینده", "Voice processing presets"))
    preset_options={
        "manual": tr("دستی / بدون تغییر", "Manual / no changes"),
        "documentary": tr("گویندگی مستند", "Documentary narration"),
        "podcast": tr("پادکست گرم", "Warm podcast"),
        "dialogue": tr("گفتار شفاف", "Clean dialogue"),
    }
    selected_preset=st.selectbox(tr("انتخاب پروفایل صدا", "Choose a voice preset"),list(preset_options),format_func=lambda key:preset_options[key],key="voice_preset_choice")
    if selected_preset != "manual" and st.session_state.get("_voice_preset_applied") != selected_preset:
        preset_values={
            "documentary": {
                "mix_voice_cleanup_enabled":True,"mix_voice_rumble":80,"mix_voice_noise":8.0,
                "mix_deesser_enabled":True,"mix_deesser_intensity":0.35,"mix_deesser_ducking":0.45,"mix_deesser_content":0.55,
                "mix_noise_gate_enabled":True,"mix_gate_threshold":-48.0,"mix_gate_ratio":2.5,"mix_gate_attack":8.0,"mix_gate_release":350.0,"mix_gate_range":-30.0,
                "mix_parametric_eq_enabled":True,"mix_eq_freq_0":120,"mix_eq_gain_0":-1.0,"mix_eq_q_0":1.0,"mix_eq_freq_1":1000,"mix_eq_gain_1":1.0,"mix_eq_q_1":1.0,"mix_eq_freq_2":8000,"mix_eq_gain_2":1.5,"mix_eq_q_2":1.0,
                "mix_compressor_enabled":True,"mix_comp_threshold":-22.0,"mix_comp_ratio":2.5,"mix_comp_attack":15.0,"mix_comp_release":180.0,"mix_comp_makeup":1.5,"mix_comp_knee":3.0,"mix_limiter_enabled":True,"mix_limiter_ceiling":0.95,
            },
            "podcast": {
                "mix_voice_cleanup_enabled":True,"mix_voice_rumble":70,"mix_voice_noise":5.0,
                "mix_deesser_enabled":True,"mix_deesser_intensity":0.3,"mix_deesser_ducking":0.35,"mix_deesser_content":0.6,
                "mix_noise_gate_enabled":True,"mix_gate_threshold":-50.0,"mix_gate_ratio":2.0,"mix_gate_attack":10.0,"mix_gate_release":400.0,"mix_gate_range":-24.0,
                "mix_parametric_eq_enabled":True,"mix_eq_freq_0":120,"mix_eq_gain_0":1.0,"mix_eq_q_0":1.0,"mix_eq_freq_1":900,"mix_eq_gain_1":1.5,"mix_eq_q_1":1.0,"mix_eq_freq_2":7500,"mix_eq_gain_2":0.5,"mix_eq_q_2":1.0,
                "mix_compressor_enabled":True,"mix_comp_threshold":-24.0,"mix_comp_ratio":2.2,"mix_comp_attack":20.0,"mix_comp_release":220.0,"mix_comp_makeup":2.0,"mix_comp_knee":3.5,"mix_limiter_enabled":True,"mix_limiter_ceiling":0.95,
            },
            "dialogue": {
                "mix_voice_cleanup_enabled":True,"mix_voice_rumble":100,"mix_voice_noise":12.0,
                "mix_deesser_enabled":True,"mix_deesser_intensity":0.5,"mix_deesser_ducking":0.55,"mix_deesser_content":0.45,
                "mix_noise_gate_enabled":True,"mix_gate_threshold":-45.0,"mix_gate_ratio":3.0,"mix_gate_attack":5.0,"mix_gate_release":250.0,"mix_gate_range":-36.0,
                "mix_parametric_eq_enabled":True,"mix_eq_freq_0":150,"mix_eq_gain_0":-2.0,"mix_eq_q_0":1.0,"mix_eq_freq_1":1500,"mix_eq_gain_1":1.0,"mix_eq_q_1":1.0,"mix_eq_freq_2":6500,"mix_eq_gain_2":1.0,"mix_eq_q_2":1.0,
                "mix_compressor_enabled":True,"mix_comp_threshold":-20.0,"mix_comp_ratio":3.5,"mix_comp_attack":10.0,"mix_comp_release":160.0,"mix_comp_makeup":1.5,"mix_comp_knee":2.5,"mix_limiter_enabled":True,"mix_limiter_ceiling":0.95,
            },
        }
        for setting,value in preset_values[selected_preset].items():
            st.session_state[setting]=value
        st.session_state["_voice_preset_applied"]=selected_preset
        st.rerun()
    elif selected_preset == "manual":
        st.session_state["_voice_preset_applied"]="manual"
    st.caption(tr("پروفایل‌ها نقطه شروع هستند؛ با توجه به صدای واقعی گوینده و هدفون، تنظیم نهایی را با گوش بررسی کن.", "Presets are starting points. Always audition the actual voice and fine-tune by ear."))
    
    voice_ducking_enabled=st.checkbox(tr("کاهش خودکار موسیقی زیر صدای گوینده (Voice Ducking)", "Automatically lower music under narration (Voice Ducking)"),value=False,key="mix_voice_ducking_enabled")
    duck_cols=st.columns(3)
    duck_threshold=duck_cols[0].slider(tr("آستانه تشخیص گفتار (dB)", "Voice detection threshold (dB)"),-60.0,0.0,-28.0,1.0,key="mix_duck_threshold",disabled=not voice_ducking_enabled)
    duck_ratio=duck_cols[1].slider(tr("شدت کاهش موسیقی", "Ducking ratio"),1.0,20.0,6.0,0.5,key="mix_duck_ratio",disabled=not voice_ducking_enabled)
    duck_attack=duck_cols[2].slider(tr("سرعت واکنش (ms)", "Attack (ms)"),0.1,200.0,15.0,0.5,key="mix_duck_attack",disabled=not voice_ducking_enabled)
    duck_cols2=st.columns(2)
    duck_release=duck_cols2[0].slider(tr("بازگشت موسیقی (ms)", "Release (ms)"),1.0,2000.0,350.0,5.0,key="mix_duck_release",disabled=not voice_ducking_enabled)
    duck_makeup=duck_cols2[1].slider(tr("جبران سطح موسیقی (dB)", "Music makeup gain (dB)"),0.0,12.0,1.0,0.5,key="mix_duck_makeup",disabled=not voice_ducking_enabled)
    st.caption(tr("این قابلیت فقط روی ترک‌های صوتی جداگانه اعمال می‌شود و با صدای اصلی ویدئو به‌عنوان سیگنال راهنما، موسیقی را هنگام گفتار پایین می‌آورد. برای استفاده، حداقل یک ترک موسیقی/صوت جداگانه لازم است.", "This affects separate audio tracks only, using the original video voice as the sidechain signal. At least one separate music/audio track is required."))
    
    audio_state_before = timeline_edit_state()
    video_gain=st.slider(tr("صدای کلیپ‌های اصلی", "Original clip volume"),0.0,2.0,1.0,.1,key="video_gain")
    gate_enabled=st.checkbox(tr("کاهش نویز بین گفتار (Noise Gate) روی صدای اصلی", "Noise gate on original clip audio"),value=False,key="mix_noise_gate_enabled")
    gate_cols=st.columns(3)
    gate_threshold=gate_cols[0].slider(tr("آستانه گیت (dB)", "Gate threshold (dB)"),-80.0,-1.0,-42.0,1.0,key="mix_gate_threshold",disabled=not gate_enabled)
    gate_ratio=gate_cols[1].slider(tr("نسبت گیت", "Gate ratio"),1.0,20.0,4.0,0.5,key="mix_gate_ratio",disabled=not gate_enabled)
    gate_attack=gate_cols[2].slider(tr("حمله گیت (ms)", "Gate attack (ms)"),0.1,200.0,10.0,0.1,key="mix_gate_attack",disabled=not gate_enabled)
    gate_cols2=st.columns(2)
    gate_release=gate_cols2[0].slider(tr("رهاسازی گیت (ms)", "Gate release (ms)"),1.0,2000.0,250.0,1.0,key="mix_gate_release",disabled=not gate_enabled)
    gate_range=gate_cols2[1].slider(tr("کاهش سطح نویز (dB)", "Noise reduction range (dB)"),-80.0,0.0,-36.0,1.0,key="mix_gate_range",disabled=not gate_enabled)
    st.caption(tr("گیت فقط روی صدای اصلی ویدئو اعمال می‌شود تا موسیقی و افکت‌های صوتیِ ترک‌های جداگانه قطع نشوند. آستانه را کمی بالاتر از سطح نویز محیط تنظیم کن.", "The gate affects only the original video audio, preserving separate music and effects tracks. Set the threshold just above the background-noise floor."))
    eq_enabled=st.checkbox(tr("فعال‌سازی اکولایزر پارامتریک سه‌باند روی صدای اصلی", "Enable 3-band parametric EQ on original clip audio"),value=False,key="mix_parametric_eq_enabled")
    eq_cols=st.columns(3)
    eq_band_values=[]
    for band_no, (band_label, default_freq) in enumerate(((tr("بم / Low","LOW"),120.0),(tr("میانی / Mid","MID"),1000.0),(tr("زیر / High","HIGH"),8000.0))):
        with eq_cols[band_no]:
            st.markdown(f"**{band_label}**")
            freq=st.slider(tr("فرکانس (Hz)","Frequency (Hz)"),20,20000,int(default_freq),key=f"mix_eq_freq_{band_no}",disabled=not eq_enabled)
            gain=st.slider(tr("Gain (dB)","Gain (dB)"),-18.0,18.0,0.0,0.5,key=f"mix_eq_gain_{band_no}",disabled=not eq_enabled)
            q_value=st.slider("Q",0.1,10.0,1.0,0.1,key=f"mix_eq_q_{band_no}",disabled=not eq_enabled)
            eq_band_values.append((freq,gain,q_value))
    st.caption(tr("اکولایزر فقط صدای اصلی ویدئو را شکل می‌دهد؛ موسیقی و افکت‌های ترک‌های جداگانه دست‌نخورده می‌مانند. هر باند از نوع Peaking است و با Gain صفر اثری ندارد.", "EQ shapes only the original video audio; separate music/effects remain untouched. Each band is a peaking filter, and 0 dB gain makes no change."))
    voice_cleanup_enabled=st.checkbox(tr("پاک‌سازی گفتار (Voice Cleanup)", "Enable voice cleanup"),value=False,key="mix_voice_cleanup_enabled")
    voice_cols=st.columns(2)
    voice_rumble=voice_cols[0].slider(tr("حذف صدای بم ناخواسته (Hz)", "Rumble cut-off (Hz)"),40,180,80,5,key="mix_voice_rumble",disabled=not voice_cleanup_enabled)
    voice_noise=voice_cols[1].slider(tr("کاهش نویز طیفی (dB)", "Spectral noise reduction (dB)"),0.0,30.0,0.0,1.0,key="mix_voice_noise",disabled=not voice_cleanup_enabled)
    st.caption(tr("فیلتر High-pass برای حذف لرزش و صدای بم ناخواسته است؛ کاهش نویز طیفی اختیاری و با شدت صفر خاموش می‌ماند. ابتدا با مقدار کم آزمایش کن تا صدای گفتار مصنوعی نشود.", "High-pass removes low rumble; spectral denoising is optional. Start gently to avoid metallic or artificial-sounding speech."))
    deesser_enabled=st.checkbox(tr("کنترل صدای تیز حروف (De-Esser)", "Enable De-Esser for sibilance"),value=False,key="mix_deesser_enabled")
    deesser_cols=st.columns(3)
    deesser_intensity=deesser_cols[0].slider(tr("شدت تشخیص (Trigger)", "Detection intensity"),0.0,1.0,0.35,0.05,key="mix_deesser_intensity",disabled=not deesser_enabled)
    deesser_ducking=deesser_cols[1].slider(tr("کاهش تیزی صدا", "Treble ducking"),0.0,1.0,0.5,0.05,key="mix_deesser_ducking",disabled=not deesser_enabled)
    deesser_content=deesser_cols[2].slider(tr("حفظ جزئیات فرکانسی", "Retained frequency detail"),0.0,1.0,0.5,0.05,key="mix_deesser_content",disabled=not deesser_enabled)
    st.caption(tr("این کنترل‌ها مطابق گزینه‌های رسمی فیلتر De-Esser در FFmpeg هستند؛ شدت تشخیص و میزان کاهش تیزی را آرام تنظیم کن.", "Controls follow FFmpeg's documented De-Esser options. Adjust detection and treble reduction gently.",))
    compressor_enabled=st.checkbox(tr("فعال‌سازی کمپرسور خروجی", "Enable output compressor"),value=False,key="mix_compressor_enabled")
    comp_cols=st.columns(3)
    compressor_threshold=comp_cols[0].slider(tr("آستانه (dB)", "Threshold (dB)"),-60.0,0.0,-18.0,1.0,key="mix_comp_threshold",disabled=not compressor_enabled)
    compressor_ratio=comp_cols[1].slider(tr("نسبت فشرده‌سازی", "Compression ratio"),1.0,20.0,3.0,0.5,key="mix_comp_ratio",disabled=not compressor_enabled)
    compressor_attack=comp_cols[2].slider(tr("حمله (ms)", "Attack (ms)"),0.1,200.0,20.0,0.1,key="mix_comp_attack",disabled=not compressor_enabled)
    comp_cols2=st.columns(3)
    compressor_release=comp_cols2[0].slider(tr("رهاسازی (ms)", "Release (ms)"),1.0,2000.0,250.0,1.0,key="mix_comp_release",disabled=not compressor_enabled)
    compressor_makeup=comp_cols2[1].slider(tr("جبران Gain (dB)", "Makeup gain (dB)"),0.0,24.0,0.0,0.5,key="mix_comp_makeup",disabled=not compressor_enabled)
    compressor_knee=comp_cols2[2].slider(tr("نرمی زانو", "Knee softness"),1.0,8.0,2.0,0.5,key="mix_comp_knee",disabled=not compressor_enabled)
    st.caption(tr("کمپرسور فقط هنگام فعال‌سازی روی میکس نهایی اعمال می‌شود؛ برای جلوگیری از تغییر ناخواسته صدا، پیش‌فرض خاموش است.", "The compressor is applied to the final mix only when enabled; it is off by default to avoid unintended sound changes."))
    limiter_enabled=st.checkbox(tr("محافظت از پیک خروجی (Limiter)", "Protect output peaks (Limiter)"),value=True,key="mix_limiter_enabled")
    limiter_ceiling=st.slider(tr("سقف پیک خروجی", "Output peak ceiling"),0.10,1.00,0.95,0.01,key="mix_limiter_ceiling",disabled=not limiter_enabled)
    st.caption(tr("Limiter پس از کمپرسور قرار می‌گیرد و پیک‌های باقی‌مانده را محدود می‌کند.", "The limiter follows compression and controls remaining peaks."))
    bus_labels = {
        "music": tr("موسیقی", "Music"),
        "sfx": tr("افکت صوتی", "Sound Effects"),
        "ambience": tr("فضاسازی", "Ambience"),
        "dialogue": tr("گفتار", "Dialogue"),
    }
    st.markdown("#### " + tr("گروه‌بندی صدا (Audio Bus)", "Audio Bus Groups"))
    st.caption(tr("ترک‌ها را به گروه‌های مستقل وصل کن؛ Gain، Mute و Solo هر گروه روی تمام ترک‌های همان گروه اثر می‌گذارد.", "Route tracks into logical groups. Each bus Gain, Mute and Solo affects every track assigned to that group."))
    bus_settings = {}
    bus_cols = st.columns(4)
    for bus_no, bus_name in enumerate(("music", "sfx", "ambience", "dialogue")):
        with bus_cols[bus_no]:
            st.markdown(f"**{bus_labels[bus_name]}**")
            bus_enabled = st.checkbox(tr("فعال", "Enabled"), value=st.session_state.get(f"audio_bus_{bus_name}_enabled", True), key=f"audio_bus_{bus_name}_enabled")
            bus_solo = st.checkbox("Solo", value=st.session_state.get(f"audio_bus_{bus_name}_solo", False), key=f"audio_bus_{bus_name}_solo")
            bus_gain = st.slider(tr("Gain گروه", "Bus Gain"), 0.0, 2.0, float(st.session_state.get(f"audio_bus_{bus_name}_gain", 1.0)), 0.05, key=f"audio_bus_{bus_name}_gain")
            bus_settings[bus_name] = {"enabled": bus_enabled, "solo": bus_solo, "gain": bus_gain}
        with st.expander(tr(f"پردازش مستقل: {bus_labels[bus_name]}", f"Independent processing: {bus_labels[bus_name]}"), expanded=False):
            bus_comp = st.checkbox(tr("کمپرسور گروه", "Bus compressor"), value=False, key=f"audio_bus_{bus_name}_comp")
            bus_comp_cols = st.columns(2)
            bus_threshold = bus_comp_cols[0].slider(tr("آستانه (dB)", "Threshold (dB)"), -60.0, 0.0, -18.0, 1.0, key=f"audio_bus_{bus_name}_threshold", disabled=not bus_comp)
            bus_ratio = bus_comp_cols[1].slider(tr("نسبت", "Ratio"), 1.0, 20.0, 3.0, 0.5, key=f"audio_bus_{bus_name}_ratio", disabled=not bus_comp)
            bus_eq = st.checkbox(tr("اکولایزر سه‌باند گروه", "Three-band bus EQ"), value=False, key=f"audio_bus_{bus_name}_eq")
            bus_eq_cols = st.columns(3)
            bus_low = bus_eq_cols[0].slider(tr("Low dB", "Low dB"), -18.0, 18.0, 0.0, 0.5, key=f"audio_bus_{bus_name}_low", disabled=not bus_eq)
            bus_mid = bus_eq_cols[1].slider(tr("Mid dB", "Mid dB"), -18.0, 18.0, 0.0, 0.5, key=f"audio_bus_{bus_name}_mid", disabled=not bus_eq)
            bus_high = bus_eq_cols[2].slider(tr("High dB", "High dB"), -18.0, 18.0, 0.0, 0.5, key=f"audio_bus_{bus_name}_high", disabled=not bus_eq)
            bus_space = st.checkbox(tr("فضاسازی / Echo", "Space / Echo"), value=False, key=f"audio_bus_{bus_name}_space")
            space_cols = st.columns(3)
            space_delay = space_cols[0].slider(tr("تأخیر (ms)", "Delay (ms)"), 20, 500, 90, 5, key=f"audio_bus_{bus_name}_space_delay", disabled=not bus_space)
            space_decay = space_cols[1].slider(tr("ماندگاری", "Decay"), 0.05, 0.90, 0.25, 0.05, key=f"audio_bus_{bus_name}_space_decay", disabled=not bus_space)
            space_wet = space_cols[2].slider(tr("شدت افکت", "Wet level"), 0.05, 1.0, 0.20, 0.05, key=f"audio_bus_{bus_name}_space_wet", disabled=not bus_space)
            bus_stereo_width = st.checkbox(tr("کنترل عرض استریو", "Stereo width"), value=False, key=f"audio_bus_{bus_name}_stereo_width")
            stereo_width = st.slider(tr("عرض میدان استریو", "Stereo field width"), 0.0, 2.0, 1.0, 0.05, key=f"audio_bus_{bus_name}_stereo_width_value", disabled=not bus_stereo_width)
            st.caption(tr("۰ = مونو، ۱ = حالت اصلی، بالاتر از ۱ = پهن‌تر؛ برای سازگاری مونو از مقادیر افراطی پرهیز کن.", "0 = mono, 1 = original, above 1 = wider; avoid extreme settings for mono compatibility."))
            bus_balance_enabled = st.checkbox(tr("تعادل چپ و راست", "Stereo balance"), value=False, key=f"audio_bus_{bus_name}_balance")
            bus_balance = st.slider(tr("تعادل L / R", "Left / Right balance"), -1.0, 1.0, 0.0, 0.05, key=f"audio_bus_{bus_name}_balance_value", disabled=not bus_balance_enabled)
            st.caption(tr("۱- = چپ کامل، صفر = مرکز، ۱+ = راست کامل.", "-1 = full left, 0 = center, +1 = full right."))
            st.markdown("**" + tr("قطبیت و سازگاری مونو", "Polarity & mono compatibility") + "**")
            invert_left = st.checkbox(tr("معکوس‌کردن قطبیت کانال چپ", "Invert left-channel polarity"), value=False, key=f"audio_bus_{bus_name}_invert_left")
            invert_right = st.checkbox(tr("معکوس‌کردن قطبیت کانال راست", "Invert right-channel polarity"), value=False, key=f"audio_bus_{bus_name}_invert_right")
            mono_compatibility = st.checkbox(tr("خروجی سازگار با مونو (دوکاناله)", "Mono-compatible fold-down (dual mono)"), value=False, key=f"audio_bus_{bus_name}_mono_compatibility")
            st.caption(tr("تبدیل مونو، میدان استریو را حذف می‌کند و میانگین L/R را در هر دو کانال قرار می‌دهد. قطبیت را فقط برای رفع مشکل فاز و پس از شنیدن تست کن.", "Mono fold-down removes stereo width and places the L/R average in both channels. Change polarity only to troubleshoot phase issues and audition the result."))
            bus_settings[bus_name].update({"compressor_enabled": bus_comp, "compressor_threshold": bus_threshold,
                "compressor_ratio": bus_ratio, "eq_enabled": bus_eq, "eq_low": bus_low, "eq_mid": bus_mid, "eq_high": bus_high,
                "space_enabled": bus_space, "space_delay_ms": space_delay, "space_decay": space_decay, "space_wet": space_wet,
                "stereo_width_enabled": bus_stereo_width, "stereo_width": stereo_width,
                "balance_enabled": bus_balance_enabled, "balance": bus_balance,
                "invert_left": invert_left, "invert_right": invert_right,
                "mono_compatibility": mono_compatibility})
    
    audio_tracks=[]
    for audio_idx, audio_item in enumerate(st.session_state.timeline_audio):
        with st.expander(f"A{audio_idx+1} · {audio_item['name']}", expanded=(audio_idx==0)):
            enabled=st.checkbox(tr("فعال‌سازی این لایه", "Enable this track"),value=audio_item.get("enabled",True),key=f"aud_enabled_{audio_item['asset_id']}")
            solo=st.checkbox(tr("شنیدن فقط این ترک (Solo)", "Solo this track"),value=audio_item.get("solo",False),key=f"aud_solo_{audio_item['asset_id']}")
            audio_item.update({"enabled":enabled,"solo":solo})
            bus=st.selectbox(tr("گروه صدا (Bus)", "Audio Bus"), options=["music","sfx","ambience","dialogue"], index=["music","sfx","ambience","dialogue"].index(audio_item.get("bus","music") if audio_item.get("bus","music") in {"music","sfx","ambience","dialogue"} else "music"), format_func=lambda value: bus_labels[value], key=f"aud_bus_{audio_item['asset_id']}")
            track_cols=st.columns(4)
            gain=track_cols[0].slider(tr("بلندی صدا", "Track volume"),0.0,2.0,float(audio_item.get("gain",0.35)),0.05,key=f"aud_gain_{audio_item['asset_id']}")
            pan=track_cols[1].slider(tr("چپ / راست", "Pan · L/R"),-1.0,1.0,float(audio_item.get("pan",0.0)),0.05,key=f"aud_pan_{audio_item['asset_id']}")
            start=track_cols[2].number_input(tr("شروع (ثانیه)", "Start (seconds)"),min_value=0.0,value=float(audio_item.get("start",0.0)),step=0.5,key=f"aud_start_{audio_item['asset_id']}")
            end=track_cols[3].number_input(tr("پایان (ثانیه؛ صفر = انتهای ویدئو)", "End (seconds; 0 = video end)"),min_value=0.0,value=float(audio_item.get("end",0.0)),step=0.5,key=f"aud_end_{audio_item['asset_id']}")
            fade_cols=st.columns(2)
            fade_in=fade_cols[0].number_input(tr("Fade In (ثانیه)", "Fade In (seconds)"),min_value=0.0,max_value=10.0,value=float(audio_item.get("fade_in",0.0)),step=0.1,key=f"aud_fi_{audio_item['asset_id']}")
            fade_out=fade_cols[1].number_input(tr("Fade Out (ثانیه)", "Fade Out (seconds)"),min_value=0.0,max_value=10.0,value=float(audio_item.get("fade_out",0.0)),step=0.1,key=f"aud_fo_{audio_item['asset_id']}")
            duck_strength=st.slider(tr("میزان کاهش زیر صدای گوینده", "Ducking amount under narration"),0,100,int(audio_item.get("duck_strength",100)),5,key=f"aud_duck_strength_{audio_item['asset_id']}",disabled=not voice_ducking_enabled)
            st.caption(tr("صفر = بدون کاهش خودکار؛ ۱۰۰٪ = شدت کامل تنظیم عمومی Voice Ducking.", "0 = no automatic ducking; 100% = full global Voice Ducking strength."))
            audio_item.update({"enabled":enabled,"solo":solo,"bus":bus,"gain":gain,"pan":pan,"start":start,"end":end,"fade_in":fade_in,"fade_out":fade_out,"duck_strength":duck_strength})
            if enabled:
                audio_tracks.append({"index":audio_idx,"gain":gain,"pan":pan,"solo":solo,"start":start,"end":end,"fade_in":fade_in,"fade_out":fade_out,
                                     "duck_strength":duck_strength,"bus":bus,"volume_points": list(audio_item.get("volume_points", []))})
    if any(track.get("solo") for track in audio_tracks):
        audio_tracks = [track for track in audio_tracks if track.get("solo")]
    from timeline import apply_audio_bus_settings
    audio_tracks = apply_audio_bus_settings(audio_tracks, bus_settings)
    if [{k:v for k,v in x.items() if k != "source"} for x in st.session_state.timeline_audio] != [{k:v for k,v in x.items() if k != "source"} for x in audio_state_before["audio"]]:
        record_timeline_snapshot(audio_state_before)
    
    st.subheader(tr("تحلیل حرفه‌ای بلندی صدا (LUFS)", "Professional loudness analysis (LUFS)"))
    if st.session_state.timeline_audio:
        loudnorm_idx = st.selectbox(
            tr("فایل صوتی برای اندازه‌گیری", "Audio file to measure"),
            range(len(st.session_state.timeline_audio)),
            format_func=lambda n: st.session_state.timeline_audio[n]["name"],
            key="loudnorm_source_select",
        )
        if st.button(tr("اندازه‌گیری LUFS و True Peak", "Measure LUFS and True Peak"), key="run_loudnorm_analysis"):
            try:
                import imageio_ffmpeg
                ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
                selected_audio = st.session_state.timeline_audio[loudnorm_idx]
                with tempfile.TemporaryDirectory() as loudnorm_td:
                    source_path = Path(loudnorm_td) / ("source" + safe_file_suffix(selected_audio["name"], {".mp3", ".wav", ".m4a", ".aac", ".ogg"}, ".mp3"))
                    save_bounded_fileobj(selected_audio["source"], source_path, MAX_TIMELINE_MEDIA_BYTES)
                    command = [
                        ffmpeg, "-hide_banner", "-nostats", "-i", str(source_path),
                        "-af", "loudnorm=I=-14:TP=-1.0:LRA=11:print_format=json",
                        "-f", "null", "-",
                    ]
                    measured = subprocess.run(command, capture_output=True, text=True, timeout=300)
                    if measured.returncode:
                        raise RuntimeError((measured.stderr or "FFmpeg loudness analysis failed")[-1200:])
                    from timeline import parse_loudnorm_stats
                    stats = parse_loudnorm_stats(measured.stderr)
                    st.session_state["loudnorm_last_result"] = {
                        "name": selected_audio["name"], "index": loudnorm_idx, **stats
                    }
            except Exception as exc:
                st.error(tr("اندازه‌گیری صدا ناموفق بود: ", "Loudness analysis failed: ") + str(exc))
        loudnorm_result = st.session_state.get("loudnorm_last_result")
        if loudnorm_result and loudnorm_result.get("index") == loudnorm_idx:
            st.caption(tr("آخرین اندازه‌گیری: ", "Last measurement: ") + str(loudnorm_result["name"]))
            loud_cols = st.columns(3)
            loud_cols[0].metric("Integrated loudness", f'{loudnorm_result["integrated_lufs"]:.1f} LUFS')
            loud_cols[1].metric("True peak", f'{loudnorm_result["true_peak_dbtp"]:.1f} dBTP')
            loud_cols[2].metric("Loudness range", f'{loudnorm_result["loudness_range_lu"]:.1f} LU')
            st.caption(tr(
                "این اندازه‌گیری مربوط به فایل صوتی انتخاب‌شده به‌تنهایی است، نه میکس نهایی همه ترک‌ها. هنوز هیچ نرمال‌سازی یا تغییری روی فایل اعمال نشده است. هدف مرجع این تحلیل: ‎-14 LUFS و ‎-1 dBTP.",
                "This measures the selected audio file alone, not the combined timeline mix. No normalization or source modification is applied. Analysis reference target: -14 LUFS and -1 dBTP."
            ))
    else:
        st.info(tr("برای تحلیل LUFS ابتدا یک فایل صوتی وارد کنید.", "Import an audio file to run LUFS analysis."))
    
    
    st.subheader(tr("نمایشگر همبستگی فاز استریو", "Stereo phase correlation meter"))
    if st.session_state.timeline_audio:
        phase_idx = st.selectbox(
            tr("فایل صوتی برای بررسی فاز", "Audio file for phase analysis"),
            range(len(st.session_state.timeline_audio)),
            format_func=lambda n: st.session_state.timeline_audio[n]["name"],
            key="stereo_phase_source_select",
        )
        phase_window = st.selectbox(
            tr("اندازه هر پنجره نمودار", "History graph window size"),
            [0.5, 1.0, 2.0, 5.0],
            index=1,
            format_func=lambda value: f"{value:g} " + tr("ثانیه", "seconds"),
            key="stereo_phase_window_seconds",
        )
        if st.button(tr("تحلیل فاز و ساخت نمودار تاریخچه", "Analyze phase and build history graph"), key="run_stereo_phase_analysis"):
            try:
                import imageio_ffmpeg
                ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
                selected_audio = st.session_state.timeline_audio[phase_idx]
                with tempfile.TemporaryDirectory() as phase_td:
                    source_path = Path(phase_td) / ("phase_source" + safe_file_suffix(selected_audio["name"], {".mp3", ".wav", ".m4a", ".aac", ".ogg"}, ".mp3"))
                    save_bounded_fileobj(selected_audio["source"], source_path, MAX_TIMELINE_MEDIA_BYTES)
                    command = [
                        ffmpeg, "-hide_banner", "-loglevel", "error", "-i", str(source_path),
                        "-t", "300", "-vn", "-ac", "2", "-ar", "12000",
                        "-f", "s16le", "-acodec", "pcm_s16le", "pipe:1",
                    ]
                    measured = subprocess.run(command, capture_output=True, timeout=120)
                    if measured.returncode:
                        detail = (measured.stderr or b"Stereo phase analysis failed").decode("utf-8", errors="replace")[-1200:]
                        raise RuntimeError(detail)
                    from timeline import analyze_stereo_phase_pcm, analyze_stereo_phase_history_pcm
                    phase_stats = analyze_stereo_phase_pcm(measured.stdout, 12000)
                    phase_history = analyze_stereo_phase_history_pcm(measured.stdout, 12000, phase_window)
                    st.session_state["stereo_phase_last_result"] = {
                        "name": selected_audio["name"], "index": phase_idx, **phase_stats
                    }
                    st.session_state["stereo_phase_history_result"] = {
                        "name": selected_audio["name"], "index": phase_idx,
                        "window_seconds": phase_window, "windows": phase_history,
                    }
            except Exception as exc:
                st.error(tr("تحلیل فاز ناموفق بود: ", "Phase analysis failed: ") + str(exc))
        phase_result = st.session_state.get("stereo_phase_last_result")
        if phase_result and phase_result.get("index") == phase_idx:
            st.caption(
                tr("منبع تحلیل: ", "Analysis source: ") + str(phase_result["name"])
                + " · " + tr("مدت بررسی‌شده: ", "Analyzed duration: ")
                + f'{phase_result["duration_seconds"] / 60:.1f} '
                + tr("دقیقه (حداکثر ۵ دقیقه اول فایل)", "minutes (up to the first 5 minutes)")
            )
            phase_value = phase_result["correlation"]
            phase_text = "N/A" if phase_value is None else f"{phase_value:+.2f}"
            phase_cols = st.columns(4)
            phase_cols[0].metric(tr("همبستگی L/R", "L/R correlation"), phase_text)
            phase_cols[1].metric(tr("افت سطح در مونو", "Mono fold-down loss"), f'{phase_result["mono_loss_db"]:.1f} dB')
            phase_cols[2].metric("Left RMS", f'{phase_result["left_rms"]:.3f}')
            phase_cols[3].metric("Right RMS", f'{phase_result["right_rms"]:.3f}')
            phase_risk = phase_result["risk"]
            if phase_risk == "high":
                st.error(tr("خطر زیاد: احتمال حذف یا افت شدید صدا هنگام جمع‌شدن کانال‌های چپ و راست وجود دارد.", "HIGH RISK: strong cancellation or severe level loss may occur when left and right channels are summed to mono."))
            elif phase_risk == "watch":
                st.warning(tr("احتیاط: همبستگی پایین است یا در تبدیل به مونو افت سطح دیده می‌شود؛ نتیجه را با گوش‌دادن بررسی کن.", "CAUTION: correlation is low or fold-down causes level loss; audition the result."))
            elif phase_risk == "silent":
                st.info(tr("فایل در بازه بررسی‌شده تقریباً بی‌صداست؛ نتیجه فاز قابل ارزیابی نیست.", "The analyzed section is nearly silent; phase cannot be meaningfully assessed."))
            else:
                st.success(tr("ریسک پایین: در این بازه نشانه مهمی از ناسازگاری فاز دیده نشد.", "LOW RISK: no major phase-compatibility warning was detected in this section."))
            history_result = st.session_state.get("stereo_phase_history_result")
            if history_result and history_result.get("index") == phase_idx:
                windows = history_result["windows"]
                st.markdown("#### " + tr("نمودار تغییرات فاز در طول زمان", "Phase history over time"))
                import pandas as pd
                phase_frame = pd.DataFrame([
                    {
                        "Time (s)": round(item["mid_seconds"], 2),
                        "L/R correlation": item["correlation"],
                    }
                    for item in windows
                ]).set_index("Time (s)")
                st.line_chart(phase_frame, y="L/R correlation", y_min=-1.0, y_max=1.0)
                loss_frame = pd.DataFrame([
                    {"Time (s)": round(item["mid_seconds"], 2), "Mono loss (dB)": item["mono_loss_db"]}
                    for item in windows
                ]).set_index("Time (s)")
                st.line_chart(loss_frame, y="Mono loss (dB)")
                risk_counts = {
                    "high": sum(item["risk"] == "high" for item in windows),
                    "watch": sum(item["risk"] == "watch" for item in windows),
                    "low": sum(item["risk"] == "low" for item in windows),
                    "silent": sum(item["risk"] == "silent" for item in windows),
                }
                risk_cols = st.columns(4)
                for column, risk_key, label in zip(
                    risk_cols, ("high", "watch", "low", "silent"),
                    (tr("خطر زیاد", "High risk"), tr("احتیاط", "Watch"), tr("ریسک پایین", "Low risk"), tr("سکوت", "Silent")),
                ):
                    column.metric(label, risk_counts[risk_key])
                flagged = [item for item in windows if item["risk"] in {"high", "watch"}]
                if flagged:
                    st.warning(
                        tr("بازه‌های نیازمند بررسی: ", "Sections to review: ")
                        + ", ".join(
                            f'{item["start_seconds"]:.1f}–{item["end_seconds"]:.1f}s'
                            for item in flagged[:12]
                        )
                        + (f' (+{len(flagged)-12})' if len(flagged) > 12 else "")
                    )
                st.caption(
                    tr("هر نقطه نماینده یک پنجره زمانی مستقل است؛ پنجره‌های تقریباً بی‌صدا در نمودار همبستگی به‌صورت شکاف نمایش داده می‌شوند. ",
                       "Each point represents an independent time window; near-silent windows appear as gaps in the correlation chart. ")
                    + tr("اندازه پنجره: ", "Window size: ")
                    + f'{history_result["window_seconds"]:g}s.'
                )
            st.caption(tr(
                "این تحلیل روی فایل انتخاب‌شده به‌تنهایی و حداکثر پنج دقیقه اول آن انجام می‌شود، نه روی میکس نهایی Audio Busها. نمودار تاریخچه نیز تحلیل آفلاین است و جای بررسی شنیداری یا اندازه‌گیری خروجی نهایی را نمی‌گیرد.",
                "This analyzes the selected source file alone, up to its first five minutes—not the final Audio Bus mix. The history graph is offline analysis and does not replace listening or measuring the final render."
            ))
    else:
        st.info(tr("برای بررسی فاز ابتدا یک فایل صوتی وارد کن.", "Import an audio file to analyze stereo phase."))
    
    st.subheader(tr("۶ — ترکیب کلیپ‌ها", "6 — Combine clips"))
    st.caption(tr("خروجی 720p و 30fps است. فاصله‌های خالی به‌صورت تصویر سیاه و سکوت وارد خروجی می‌شوند؛ هم‌پوشانی کلیپ‌ها برای جلوگیری از خروجی اشتباه متوقف می‌شود.", "Output is 720p at 30 fps. Empty gaps render as black video with silence. Overlapping clips are blocked to prevent an incorrect export."))
    transition_mode = st.selectbox(
        tr("انتقال بین صحنه‌ها", "Scene transition"),
        ["برش مستقیم", "محو شدن نرم (Crossfade)"],
        format_func=lambda value: ({"برش مستقیم": "Straight cut", "محو شدن نرم (Crossfade)": "Soft crossfade"}.get(value, value) if locale == "en" else value),
    )
    transition_seconds = st.slider(
        tr("مدت گذار (ثانیه)", "Transition duration (seconds)"),
        min_value=0.2, max_value=1.2, value=0.5, step=0.1,
        disabled=(transition_mode == "برش مستقیم"),
    )
    transition_effect = st.selectbox(
        tr("سبک گذار", "Transition style"),
        ["fade", "dissolve", "wipeleft", "wiperight", "wipeup", "wipedown",
         "slideleft", "slideright", "slideup", "slidedown", "circleopen",
         "circleclose", "smoothleft", "smoothright", "smoothup", "smoothdown",
         "fadeblack", "fadewhite", "radial", "pixelize"],
        format_func=lambda value: {
            "fade": tr("محو شدن", "Fade"),
            "dissolve": tr("حل‌شدن تدریجی", "Dissolve"),
            "wipeleft": tr("پاک‌کردن به چپ", "Wipe left"),
            "wiperight": tr("پاک‌کردن به راست", "Wipe right"),
            "wipeup": tr("پاک‌کردن به بالا", "Wipe up"),
            "wipedown": tr("پاک‌کردن به پایین", "Wipe down"),
            "slideleft": tr("لغزش به چپ", "Slide left"),
            "slideright": tr("لغزش به راست", "Slide right"),
            "slideup": tr("لغزش به بالا", "Slide up"),
            "slidedown": tr("لغزش به پایین", "Slide down"),
            "circleopen": tr("بازشدن دایره‌ای", "Circle open"),
            "circleclose": tr("بسته‌شدن دایره‌ای", "Circle close"),
            "smoothleft": tr("حرکت نرم به چپ", "Smooth left"),
            "smoothright": tr("حرکت نرم به راست", "Smooth right"),
            "smoothup": tr("حرکت نرم به بالا", "Smooth up"),
            "smoothdown": tr("حرکت نرم به پایین", "Smooth down"),
            "fadeblack": tr("محو به سیاه", "Fade to black"),
            "fadewhite": tr("محو به سفید", "Fade to white"),
            "radial": tr("شعاعی", "Radial"),
            "pixelize": tr("پیکسلی", "Pixelize"),
        }[value],
        disabled=(transition_mode == "برش مستقیم"),
    )
    
    st.markdown("#### " + tr("عنوان متنی روی ویدئو", "Text title overlay"))
    title_text = st.text_input(tr("متن عنوان", "Title text"), "", max_chars=500, key="tl_title_text")
    title_style_preset = st.selectbox(tr("قالب استایل عنوان", "Title style preset"), ["standard", "cinematic", "clean", "bold", "lower_third"], format_func=lambda v: {"standard":tr("استاندارد","Standard"),"cinematic":tr("سینمایی","Cinematic"),"clean":tr("مینیمال","Clean"),"bold":tr("پرقدرت","Bold"),"lower_third":tr("زیرنویس خبری","Lower third")}[v], key="tl_title_style_preset")
    title_cols = st.columns(4)
    title_start = title_cols[0].number_input(tr("شروع عنوان (ثانیه)", "Title start (s)"), min_value=0.0, value=0.0, step=0.5, key="tl_title_start")
    title_end = title_cols[1].number_input(tr("پایان عنوان (ثانیه)", "Title end (s)"), min_value=0.0, value=5.0, step=0.5, key="tl_title_end")
    title_size = title_cols[2].slider(tr("اندازه فونت", "Font size"), 8, 200, 48, key="tl_title_size")
    title_opacity = title_cols[3].slider(tr("شفافیت عنوان (%)", "Title opacity (%)"), 0, 100, 100, key="tl_title_opacity")
    title_color_hex = st.color_picker(tr("رنگ متن عنوان", "Title text color"), "#FFFFFF", key="tl_title_color")
    title_font_family = st.selectbox(tr("فونت عنوان", "Title font"), ["sans","serif","mono"], format_func=lambda v: {"sans":tr("ساده","Sans"),"serif":tr("سریف","Serif"),"mono":tr("تک‌فاصله","Monospace")}[v], key="tl_title_font_family")
    title_bold = st.checkbox(tr("عنوان ضخیم", "Bold title"), value=False, key="tl_title_bold")
    title_rgb = tuple(int(title_color_hex[i:i+2],16) for i in (1,3,5))
    title_outline_width = st.slider(tr("ضخامت دورخط عنوان", "Title outline thickness"), 0, 10, 2, key="tl_title_outline_width")
    title_outline_hex = st.color_picker(tr("رنگ دورخط", "Outline color"), "#000000", key="tl_title_outline_color")
    title_outline_rgb = tuple(int(title_outline_hex[i:i+2],16) for i in (1,3,5))
    title_position = st.selectbox(tr("جایگاه عنوان", "Title position"), ["center", "top", "bottom"], format_func=lambda v: {"center":tr("وسط","Center"),"top":tr("بالا","Top"),"bottom":tr("پایین","Bottom")}[v], key="tl_title_position")
    title_align = st.selectbox(tr("تراز متن", "Text alignment"), ["center", "left", "right"], format_func=lambda v: {"center":tr("وسط","Center"),"left":tr("چپ","Left"),"right":tr("راست","Right")}[v], key="tl_title_align")
    title_animation = st.selectbox(tr("انیمیشن ورود عنوان", "Title entrance animation"), ["fade", "slide_up", "slide_down", "slide_left", "slide_right", "zoom", "none"], format_func=lambda v: {"fade":tr("محو تدریجی","Fade"),"slide_up":tr("حرکت از پایین","Slide up"),"slide_down":tr("حرکت از بالا","Slide down"),"slide_left":tr("حرکت از راست","Slide from right"),"slide_right":tr("حرکت از چپ","Slide from left"),"zoom":tr("بزرگ‌شدن","Zoom"),"none":tr("بدون انیمیشن","None")}[v], key="tl_title_animation")
    title_exit_animation = st.selectbox(tr("انیمیشن خروج عنوان", "Title exit animation"), ["fade", "slide_up", "slide_down", "slide_left", "slide_right", "zoom", "none"], format_func=lambda v: {"fade":tr("محو تدریجی","Fade"),"slide_up":tr("حرکت به بالا","Slide up"),"slide_down":tr("حرکت به پایین","Slide down"),"slide_left":tr("خروج به چپ","Slide left"),"slide_right":tr("خروج به راست","Slide right"),"zoom":tr("کوچک‌شدن","Zoom out"),"none":tr("بدون انیمیشن","None")}[v], key="tl_title_exit_animation")
    title_anim_duration = st.slider(tr("مدت انیمیشن ورود (ثانیه)", "Entrance duration (s)"), 0.1, 2.0, 0.5, 0.1, key="tl_title_anim_duration")
    title_exit_duration = st.slider(tr("مدت انیمیشن خروج (ثانیه)", "Exit duration (s)"), 0.1, 2.0, 0.5, 0.1, key="tl_title_exit_duration")
    title_plate = st.checkbox(tr("پس‌زمینه نیمه‌شفاف زیر عنوان", "Add translucent title background"), value=False, key="tl_title_plate")
    title_shadow = st.checkbox(tr("سایه حرفه‌ای زیر متن", "Add title text shadow"), value=True, key="tl_title_shadow")
    title_shadow_strength = st.slider(tr("قدرت سایه", "Shadow strength"), 0, 100, 65, key="tl_title_shadow_strength") if title_shadow else 0
    title_plate_opacity = st.slider(tr("شفافیت پس‌زمینه (%)", "Background opacity (%)"), 10, 90, 45, key="tl_title_plate_opacity") if title_plate else 0
    title_enabled = st.checkbox(tr("افزودن این عنوان به خروجی", "Include this title in render"), value=False, key="tl_title_enabled")
    
    st.markdown("#### " + tr("زیرنویس SRT", "SRT subtitles"))
    subtitle_file = st.file_uploader(tr("فایل زیرنویس .srt", "Subtitle file (.srt)"), type=["srt"], key="timeline_srt_file")
    if subtitle_file is not None and int(subtitle_file.size) > MAX_TEXT_ASSET_BYTES:
        st.error(tr("فایل زیرنویس نباید بیشتر از ۱۰ مگابایت باشد.", "Subtitle files must be 10 MiB or smaller."))
        subtitle_file = None
    subtitle_enabled = st.checkbox(tr("افزودن زیرنویس به خروجی", "Burn subtitles into render"), value=False, key="tl_srt_enabled")
    subtitle_size = st.slider(tr("اندازه زیرنویس", "Subtitle size"), 8, 120, 36, key="tl_srt_size")
    subtitle_position = st.selectbox(tr("جایگاه زیرنویس", "Subtitle position"), ["bottom", "center", "top"], format_func=lambda v: {"bottom":tr("پایین","Bottom"),"center":tr("وسط","Center"),"top":tr("بالا","Top")}[v], key="tl_srt_position")
    subtitle_offset = st.slider(tr("جابجایی زمانی زیرنویس (ثانیه)", "Subtitle timing offset (seconds)"), -10.0, 10.0, 0.0, 0.1, key="tl_srt_offset")
    subtitle_color = st.color_picker(tr("رنگ زیرنویس", "Subtitle text color"), "#FFFFFF", key="tl_srt_color")
    subtitle_outline_color = st.color_picker(tr("رنگ دورخط زیرنویس", "Subtitle outline color"), "#000000", key="tl_srt_outline_color")
    subtitle_bold = st.checkbox(tr("زیرنویس ضخیم", "Bold subtitles"), value=False, key="tl_srt_bold")
    subtitle_outline_width = st.slider(tr("ضخامت دورخط زیرنویس", "Subtitle outline width"), 0, 10, 2, key="tl_srt_outline_width")
    subtitle_shadow = st.slider(tr("سایه زیرنویس", "Subtitle shadow"), 0, 10, 1, key="tl_srt_shadow")
    
    st.markdown("#### " + tr("لایه‌های تصویری مستقل (V2، V3، ...)", "Independent visual layers (V2, V3, ...)"))
    overlay_media = st.file_uploader(
        tr("فایل‌های لایه تصویری (تصویر یا ویدئو)", "Visual layer files (images or videos)"),
        type=["png", "jpg", "jpeg", "webp", "mp4", "mov", "mkv", "webm"],
        accept_multiple_files=True,
        key="timeline_overlay_media_multi",
    )
    visual_state_before = timeline_edit_state()
    visual_tracks=[]
    position_values=["بالا راست", "بالا چپ", "مرکز", "پایین راست", "پایین چپ"]
    position_labels={"بالا راست":"Top right","بالا چپ":"Top left","مرکز":"Center","پایین راست":"Bottom right","پایین چپ":"Bottom left"}
    visual_total_bytes = calculate_unique_media_bytes(st.session_state.timeline_video, st.session_state.timeline_audio)
    visual_counted_uploads = {
        item.get("upload_id")
        for item in st.session_state.timeline_video + st.session_state.timeline_audio
        if item.get("upload_id")
    }
    seen_overlay_uploads = set()
    for visual_idx, visual_file in enumerate(overlay_media or []):
        upload_id = uploaded_file_identity(visual_file)
        if upload_id in seen_overlay_uploads:
            st.warning(tr(
                f"فایل لایه {visual_file.name} تکراری است و فقط یک بار اضافه می‌شود.",
                f"Duplicate visual layer {visual_file.name} was skipped."
            ))
            continue
        seen_overlay_uploads.add(upload_id)
        visual_size = int(visual_file.size)
        if visual_size > MAX_TIMELINE_MEDIA_BYTES:
            st.error(tr(
                f"فایل لایه {visual_file.name} از سقف ۲۰۰ مگابایت بیشتر است و نادیده گرفته شد.",
                f"Visual layer {visual_file.name} exceeds the 200 MiB per-file limit and was skipped."
            ))
            continue
        if upload_id not in visual_counted_uploads and visual_total_bytes + visual_size > MAX_TIMELINE_TOTAL_MEDIA_BYTES:
            st.error(tr(
                f"افزودن لایه {visual_file.name} از سقف مجموع ۱ گیگابایت رسانه تایم‌لاین عبور می‌کند.",
                f"Adding visual layer {visual_file.name} would exceed the 1 GiB total timeline media limit."
            ))
            continue
        if Path(visual_file.name).suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}:
            try:
                image_width, image_height = validate_image_fileobj(visual_file)
            except ValueError as image_error:
                st.error(tr(
                    f"تصویر لایه {visual_file.name} معتبر نیست یا از سقف ۲۰ مگاپیکسل عبور می‌کند: {image_error}",
                    f"Visual image {visual_file.name} is invalid or exceeds the 20-megapixel limit: {image_error}"
                ))
                continue
        if upload_id not in visual_counted_uploads:
            visual_total_bytes += visual_size
            visual_counted_uploads.add(upload_id)
        previous_visual = next((item for item in st.session_state.timeline_visual if item.get("upload_id") == upload_id), {})
        visual_id = str(previous_visual.get("visual_id") or uuid.uuid4().hex)
        with st.expander(f"V{visual_idx+2} · {visual_file.name}", expanded=(visual_idx==0)):
            track_cols=st.columns(3)
            visual_position=track_cols[0].selectbox(
                tr("جایگاه لایه", "Layer position"),position_values,
                format_func=lambda value: position_labels.get(value,value) if locale=="en" else value,
                value=previous_visual.get("position", "بالا راست"), key=f"visual_position_{visual_id}",
            )
            visual_scale=track_cols[1].slider(tr("عرض لایه (%)","Layer width (%)"),5,80,int(previous_visual.get("scale",25)),1,key=f"visual_scale_{visual_id}")
            visual_opacity=track_cols[2].slider(tr("شفافیت (%)","Opacity (%)"),10,100,int(previous_visual.get("opacity",100)),5,key=f"visual_opacity_{visual_id}")
            timing_cols=st.columns(3)
            visual_start=timing_cols[0].number_input(tr("شروع نمایش (ثانیه)","Display start (seconds)"),min_value=0.0,value=float(previous_visual.get("start",0.0)),step=0.5,key=f"visual_start_{visual_id}")
            visual_end=timing_cols[1].number_input(tr("پایان نمایش (ثانیه)","Display end (seconds)؛ صفر = انتها"),min_value=0.0,value=float(previous_visual.get("end",0.0)),step=0.5,key=f"visual_end_{visual_id}")
            visual_fade=timing_cols[2].number_input(tr("Fade ورود/خروج","Fade in/out"),min_value=0.0,max_value=5.0,value=float(previous_visual.get("fade",0.3)),step=0.1,key=f"visual_fade_{visual_id}")
            visual_tracks.append({
                "index":visual_idx,"visual_id":visual_id,"upload_id":upload_id,
                "name":visual_file.name,"size":visual_size,"source":visual_file,
                "position":visual_position,"scale":visual_scale,"opacity":visual_opacity,
                "start":visual_start,"end":visual_end,"fade":visual_fade,
            })
    st.session_state.timeline_visual = [dict(item) for item in visual_tracks]
    if [{k:v for k,v in x.items() if k != "source"} for x in st.session_state.timeline_visual] != [{k:v for k,v in x.items() if k != "source"} for x in visual_state_before["visual"]]:
        record_timeline_snapshot(visual_state_before)
    st.caption(tr("چند لوگو، تصویر یا ویدئو را هم‌زمان در لایه‌های جدا اضافه کن؛ هر لایه تنظیمات مستقل دارد و می‌توانی آن‌ها را در بازه‌های زمانی متفاوت نمایش بدهی. فایل‌های اصلی تغییر نمی‌کنند.", "Add multiple logos, images or videos on separate layers. Every layer has independent settings and can appear during its own time range. Original files remain unchanged."))
    
    st.markdown("#### " + tr("اصلاح رنگ و نور خروجی", "Export color correction"))
    st.caption(tr("این تنظیمات روی تمام کلیپ‌های خروجی اعمال می‌شوند؛ فایل‌های منبع تغییر نمی‌کنند. برای اصلاح مستقل هر کلیپ، تنظیمات را جداگانه در نسخه بعدی اضافه می‌کنیم.",
                  "These adjustments apply to every exported clip; source files remain unchanged."))
    grade_cols = st.columns(4)
    grade_brightness = grade_cols[0].slider(tr("روشنایی", "Brightness"), -0.20, 0.20, 0.0, 0.01, key="export_grade_brightness")
    grade_contrast = grade_cols[1].slider(tr("کنتراست", "Contrast"), 0.50, 1.50, 1.0, 0.01, key="export_grade_contrast")
    grade_saturation = grade_cols[2].slider(tr("اشباع رنگ", "Saturation"), 0.0, 2.0, 1.0, 0.01, key="export_grade_saturation")
    grade_gamma = grade_cols[3].slider("Gamma", 0.50, 2.00, 1.0, 0.01, key="export_grade_gamma")
    from timeline import build_video_color_filter
    video_color_filter = build_video_color_filter(
        grade_brightness, grade_contrast, grade_saturation, grade_gamma
    )
    aspect_presets = {
        "16:9 · HD 1280×720": (1280, 720),
        "16:9 · Full HD 1920×1080": (1920, 1080),
        "9:16 · HD 720×1280": (720, 1280),
        "9:16 · Full HD 1080×1920": (1080, 1920),
        "1:1 · Square 1080×1080": (1080, 1080),
        "4:5 · Portrait 1080×1350": (1080, 1350),
    }
    aspect_label = st.selectbox(
        tr("قالب خروجی", "Export aspect ratio"),
        list(aspect_presets),
        key="timeline_export_aspect_ratio",
    )
    output_width, output_height = aspect_presets[aspect_label]
    export_quality = st.select_slider(tr("کیفیت خروجی", "Export quality"), options=["Fast","Balanced","High"], value="Balanced", key="tl_export_quality")
    export_crf={"Fast":28,"Balanced":24,"High":18}[export_quality]
    from timeline import build_export_canvas_filter
    base_video_filter = build_export_canvas_filter(output_width, output_height, 30)
    export_video_filter = base_video_filter + ("," + video_color_filter if video_color_filter else "")
    if st.button(tr("پیش‌نمایش اصلاح رنگ روی فریم فعلی", "Preview color grade on current frame"), key="preview_export_color_grade"):
        preview_scope = st.session_state.get("video_scope_result")
        if not preview_scope:
            st.warning(tr("ابتدا فریم فعلی را در بخش اسکوپ‌های تصویر تحلیل کن.", "Analyze a frame in Video Scopes first."))
        else:
            try:
                import imageio_ffmpeg
                preview_ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
                with tempfile.TemporaryDirectory() as preview_dir:
                    preview_input = Path(preview_dir) / "scope_input.png"
                    preview_input.write_bytes(preview_scope["frame"])
                    preview_command = [
                        preview_ffmpeg, "-hide_banner", "-loglevel", "error", "-i", str(preview_input),
                    ]
                    preview_clip = next(
                        (item for item in st.session_state.timeline_video
                         if item.get("clip_id") == preview_scope.get("clip_id")),
                        None,
                    )
                    preview_filters = [base_video_filter]
                    if video_color_filter:
                        preview_filters.append(video_color_filter)
                    if preview_clip is not None:
                        from timeline import build_video_transform_filter, build_video_color_filter, build_video_color_balance_filter
                        preview_transform = build_video_transform_filter(
                            int(preview_clip.get("rotation", 0)),
                            bool(preview_clip.get("flip_horizontal", False)),
                            bool(preview_clip.get("flip_vertical", False)),
                        )
                        if preview_transform:
                            preview_filters.insert(0, preview_transform)
                        from timeline import build_video_reframe_filter
                        preview_reframe = build_video_reframe_filter(
                            float(preview_clip.get("reframe_zoom", 1.0)),
                            float(preview_clip.get("reframe_pan_x", 0.0)),
                            float(preview_clip.get("reframe_pan_y", 0.0)),
                            output_width, output_height,
                        )
                        if preview_reframe:
                            base_index = 1 if preview_transform else 0
                            preview_filters.insert(base_index + 1, preview_reframe)
                        preview_clip_eq = build_video_color_filter(
                            float(preview_clip.get("color_brightness", 0.0)),
                            float(preview_clip.get("color_contrast", 1.0)),
                            float(preview_clip.get("color_saturation", 1.0)),
                            float(preview_clip.get("color_gamma", 1.0)),
                        )
                        preview_balance = build_video_color_balance_filter(
                            float(preview_clip.get("color_temperature", 0)),
                            float(preview_clip.get("color_tint", 0)),
                        )
                        preview_filters.extend(x for x in (preview_clip_eq, preview_balance) if x)
                        if preview_clip.get("lut_data"):
                            from timeline import validate_cube_lut, build_lut3d_filter
                            validate_cube_lut(preview_clip["lut_data"])
                            preview_lut_path = Path(preview_dir) / "preview_grade.cube"
                            preview_lut_path.write_bytes(preview_clip["lut_data"])
                            preview_filters.append(build_lut3d_filter(str(preview_lut_path)))
                    if preview_filters:
                        preview_command += ["-vf", ",".join(preview_filters)]
                    preview_command += ["-frames:v", "1", "-f", "image2pipe", "-vcodec", "png", "pipe:1"]
                    preview_run = subprocess.run(preview_command, capture_output=True, timeout=45)
                    if preview_run.returncode or not preview_run.stdout:
                        raise RuntimeError((preview_run.stderr or b"Color preview failed").decode("utf-8", "replace")[-900:])
                    before_col, after_col = st.columns(2)
                    with before_col:
                        st.image(preview_scope["frame"], caption=tr("قبل", "Before"), use_container_width=True)
                    with after_col:
                        st.image(preview_run.stdout, caption=tr("بعد", "After"), use_container_width=True)
            except Exception as exc:
                st.error(tr("پیش‌نمایش رنگ ناموفق بود: ", "Color preview failed: ") + str(exc))
    
    analyze_rendered_mix = st.checkbox(tr("پس از رندر، تحلیل صدای میکس نهایی را اجرا کن", "Analyze the final rendered audio mix after export"), value=True, key="analyze_rendered_mix_after_export")
    if len(st.session_state.timeline_video)>=2 and st.button(tr("رندر ویدئوی ترکیبی", "Render combined video")):
        try:
            import imageio_ffmpeg
            ffmpeg=imageio_ffmpeg.get_ffmpeg_exe()
            plan=build_timeline_plan(st.session_state.timeline_video)
            with tempfile.TemporaryDirectory() as td:
                td=Path(td); segments=[]; progress=st.progress(0); status=st.empty()
                for i,item in enumerate(plan):
                    seg=td/f"seg_{i}.mp4"
                    if item["kind"]=="gap":
                        status.write(tr("ساخت فاصله زمانی", "Creating timeline gap") + f" {item['duration']:.1f}s")
                        gap=str(item["duration"])
                        cmd=[ffmpeg,"-y","-f","lavfi","-i",f"color=c=black:s={output_width}x{output_height}:r=30:d={gap}",
                             "-f","lavfi","-i","anullsrc=channel_layout=stereo:sample_rate=44100",
                             "-t",gap,"-c:v","libx264","-preset","ultrafast","-crf",str(export_crf),
                             "-pix_fmt","yuv420p","-c:a","aac","-b:a","128k","-ar","44100","-ac","2",
                             "-shortest","-movflags","+faststart",str(seg)]
                    else:
                        c=st.session_state.timeline_video[item["clip_index"]]
                        length=float(item["duration"])
                        src=td/f"src_{i}{safe_file_suffix(c['name'], {'.mp4', '.mov', '.mkv', '.avi', '.webm'}, '.mp4')}"
                        save_bounded_fileobj(c["source"], src, MAX_TIMELINE_MEDIA_BYTES)
                        status.write(tr("پردازش کلیپ", "Processing clip") + f" {i+1}/{len(plan)}: {c['name']}")
                        probe=subprocess.run([ffmpeg,"-i",str(src)],capture_output=True,text=True,timeout=60)
                        has_audio=ffmpeg_has_audio_stream((probe.stderr or "") + "\n" + (probe.stdout or ""))
                        cmd=[ffmpeg,"-y","-i",str(src),"-ss",str(item["trim_in"])]
                        if not has_audio:
                            cmd += ["-f","lavfi","-i","anullsrc=channel_layout=stereo:sample_rate=44100"]
                        cmd += ["-t",str(length),"-map","0:v:0"]
                        cmd += (["-map","0:a:0?"] if has_audio else ["-map","1:a:0"])
                        from timeline import build_clip_video_filter
                        clip_color_filter = build_video_color_filter(
                            float(c.get("color_brightness", 0.0)),
                            float(c.get("color_contrast", 1.0)),
                            float(c.get("color_saturation", 1.0)),
                            float(c.get("color_gamma", 1.0)),
                        )
                        from timeline import build_video_color_balance_filter
                        clip_balance_filter = build_video_color_balance_filter(
                            float(c.get("color_temperature", 0)),
                            float(c.get("color_tint", 0)),
                        )
                        from timeline import build_video_transform_filter
                        clip_transform_filter = build_video_transform_filter(
                            int(c.get("rotation", 0)),
                            bool(c.get("flip_horizontal", False)),
                            bool(c.get("flip_vertical", False)),
                        )
                        from timeline import build_video_reframe_filter
                        if c.get("motion_enabled", False):
                            from timeline import build_animated_reframe_filter
                            clip_reframe_filter = build_animated_reframe_filter(
                                float(c.get("motion_start_zoom", 1.0)), float(c.get("motion_end_zoom", 1.2)),
                                float(c.get("motion_start_pan_x", 0.0)), float(c.get("motion_end_pan_x", 0.0)),
                                float(c.get("motion_start_pan_y", 0.0)), float(c.get("motion_end_pan_y", 0.0)),
                                output_width, output_height, length, 30,
                                str(c.get("motion_easing", "linear")),
                            )
                        else:
                            clip_reframe_filter = build_video_reframe_filter(
                                float(c.get("reframe_zoom", 1.0)), float(c.get("reframe_pan_x", 0.0)),
                                float(c.get("reframe_pan_y", 0.0)), output_width, output_height,
                            )
                        clip_base_filter = (
                            clip_transform_filter + "," + base_video_filter
                            if clip_transform_filter else base_video_filter
                        )
                        if clip_reframe_filter:
                            clip_base_filter += "," + clip_reframe_filter
                        clip_export_filter = build_clip_video_filter(
                            clip_base_filter, video_color_filter, clip_color_filter
                        )
                        if clip_balance_filter:
                            clip_export_filter += "," + clip_balance_filter
                        if c.get("lut_data"):
                            from timeline import validate_cube_lut, build_lut3d_filter
                            validate_cube_lut(c["lut_data"])
                            lut_path = td / f"clip_{i}_grade.cube"
                            lut_path.write_bytes(c["lut_data"])
                            clip_export_filter += "," + build_lut3d_filter(str(lut_path))
                        from timeline import build_video_fade_filter
                        clip_fade = build_video_fade_filter(length, float(c.get("fade_in_video", 0.0)), float(c.get("fade_out_video", 0.0)))
                        if clip_fade:
                            clip_export_filter += "," + clip_fade
                        cmd += ["-vf",clip_export_filter,"-c:v","libx264","-preset","ultrafast","-crf",str(export_crf),"-pix_fmt","yuv420p","-c:a","aac","-b:a","128k","-ar","44100","-ac","2","-shortest","-movflags","+faststart",str(seg)]
                    rr=subprocess.run(cmd,capture_output=True,text=True,timeout=300)
                    if rr.returncode or not seg.exists():
                        detail=(rr.stderr or "نامشخص")[-1200:]
                        raise RuntimeError(f"ساخت بخش {i+1} تایم‌لاین ناموفق شد: {detail}")
                    segments.append(seg); progress.progress((i+1)/len(plan))
                joined=td/"joined.mp4"
                transition_plan = build_transition_plan(
                    [float(item["duration"]) for item in plan],
                    transition_seconds if transition_mode != "برش مستقیم" else 0.0,
                )
                if transition_plan["duration"] > 0:
                    xfade_inputs = []
                    graph_parts = []
                    for i, segment in enumerate(segments):
                        xfade_inputs += ["-i", str(segment)]
                        graph_parts.append(
                            f"[{i}:v]settb=AVTB,setpts=PTS-STARTPTS,fps=30,format=yuv420p[v{i}]"
                        )
                        graph_parts.append(
                            f"[{i}:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,asetpts=PTS-STARTPTS[a{i}]"
                        )
                    last_video, last_audio = "v0", "a0"
                    for i, offset in enumerate(transition_plan["offsets"], start=1):
                        next_video, next_audio = f"vx{i}", f"ax{i}"
                        from timeline import build_xfade_transition_filter
                        xfade_filter = build_xfade_transition_filter(
                            transition_effect, transition_plan["duration"], offset
                        )
                        graph_parts.append(
                            f"[{last_video}][v{i}]{xfade_filter}[{next_video}]"
                        )
                        graph_parts.append(
                            f"[{last_audio}][a{i}]acrossfade=d={transition_plan['duration']:.3f}:"
                            f"c1=tri:c2=tri[{next_audio}]"
                        )
                        last_video, last_audio = next_video, next_audio
                    rr=subprocess.run(
                        [ffmpeg,"-y",*xfade_inputs,"-filter_complex",";".join(graph_parts),
                         "-map",f"[{last_video}]","-map",f"[{last_audio}]",
                         "-c:v","libx264","-preset","ultrafast","-crf",str(export_crf),"-pix_fmt","yuv420p",
                         "-c:a","aac","-b:a","128k","-ar","44100","-ac","2",
                         "-movflags","+faststart",str(joined)],
                        capture_output=True,text=True,timeout=600,
                    )
                else:
                    listing=td/"concat.txt"
                    listing.write_text("\n".join("file '"+p.as_posix()+"'" for p in segments),encoding="utf-8")
                    rr=subprocess.run([ffmpeg,"-y","-f","concat","-safe","0","-i",str(listing),"-c","copy","-movflags","+faststart",str(joined)],capture_output=True,text=True,timeout=300)
                if rr.returncode or not joined.exists():
                    detail=(rr.stderr or "unknown")[-1600:]
                    raise RuntimeError(f"{tr('ساخت خروجی تایم‌لاین ناموفق شد', 'Timeline export failed')}: {detail}")
                final=joined
                if visual_tracks:
                    timeline_duration=float(transition_plan["total_duration"])
                    validated_visual_tracks=validate_visual_tracks([
                        {"index":v["index"],"start":v["start"],"end":v["end"],
                         "scale":v["scale"],"opacity":v["opacity"],"fade":v["fade"],
                         "position":{"بالا راست":"top_right","بالا چپ":"top_left","مرکز":"center",
                                     "پایین راست":"bottom_right","پایین چپ":"bottom_left"}[v["position"]]}
                        for v in visual_tracks
                    ],timeline_duration)
                    overlay_xy={
                        "بالا راست": ("W-w-32", "32"),
                        "بالا چپ": ("32", "32"),
                        "مرکز": ("(W-w)/2", "(H-h)/2"),
                        "پایین راست": ("W-w-32", "H-h-32"),
                        "پایین چپ": ("32", "H-h-32"),
                    }
                    for visual_no, visual in enumerate(visual_tracks):
                        checked=validated_visual_tracks[visual_no]
                        visual_start=checked["start"]
                        visual_end=checked["end"]
                        visual_duration=visual_end-visual_start
                        visual_fade=checked["fade"]
                        visual_path=td/("visual_"+str(visual_no)+safe_file_suffix(visual["name"], {".png", ".jpg", ".jpeg", ".webp", ".mp4", ".mov", ".mkv", ".webm"}, ".png"))
                        save_bounded_fileobj(visual["source"], visual_path, MAX_TIMELINE_MEDIA_BYTES)
                        from timeline import calculate_visual_overlay_width
                        visual_width=calculate_visual_overlay_width(output_width, visual["scale"])
                        x,y=overlay_xy[visual["position"]]
                        is_video=Path(visual["name"]).suffix.lower() in {".mp4",".mov",".mkv",".webm"}
                        visual_input=(["-stream_loop","-1","-i",str(visual_path)] if is_video else ["-loop","1","-framerate","30","-i",str(visual_path)])
                        timing_filters=build_visual_timing_filters(visual_start,visual_end,visual_fade)
                        alpha_filters=timing_filters["alpha_filters"]
                        visual_chain=(f"[1:v]{timing_filters['setpts']},scale={visual_width}:-1,format=rgba,"
                                      + (",".join(alpha_filters)+"," if alpha_filters else "")
                                      + f"colorchannelmixer=aa={int(visual['opacity'])/100:.3f}[ov];"
                                      + f"[0:v][ov]overlay=x={x}:y={y}:eof_action=repeat:shortest=0:"
                                      + f"enable='between(t,{visual_start:.3f},{visual_end:.3f})'[v]")
                        layered=td/f"ZENITH_visual_layer_{visual_no+1}.mp4"
                        rr=subprocess.run(
                            [ffmpeg,"-y","-i",str(final),*visual_input,
                             "-filter_complex",visual_chain,"-map","[v]","-map","0:a?",
                             "-t",f"{timeline_duration:.3f}",
                             "-c:v","libx264","-preset","ultrafast","-crf",str(export_crf),"-pix_fmt","yuv420p",
                             "-c:a","copy","-movflags","+faststart",str(layered)],
                            capture_output=True,text=True,timeout=600,
                        )
                        if rr.returncode or not layered.exists():
                            detail=(rr.stderr or "unknown")[-1600:]
                            raise RuntimeError(f"{tr('رندر لایه تصویری ناموفق شد','Visual layer render failed')} {visual_no+1}: {detail}")
                        final=layered
                if title_enabled and title_text.strip():
                    from timeline import validate_title_overlay
                    title_cfg=validate_title_overlay(title_text,title_start,title_end,float(transition_plan["total_duration"]),title_size,title_opacity,title_position)
                    from PIL import Image, ImageDraw, ImageFont
                    title_img=Image.new("RGBA",(output_width,output_height),(0,0,0,0))
                    draw=ImageDraw.Draw(title_img)
                    font_candidates={"sans":(["DejaVuSans-Bold.ttf","Arial Bold.ttf","LiberationSans-Bold.ttf"] if title_bold else ["DejaVuSans.ttf","Arial.ttf","LiberationSans-Regular.ttf"]),"serif":(["DejaVuSerif-Bold.ttf","Times New Roman Bold.ttf","LiberationSerif-Bold.ttf"] if title_bold else ["DejaVuSerif.ttf","Times New Roman.ttf","LiberationSerif-Regular.ttf"]),"mono":(["DejaVuSansMono-Bold.ttf","Consolas Bold.ttf","LiberationMono-Bold.ttf"] if title_bold else ["DejaVuSansMono.ttf","Consolas.ttf","LiberationMono-Regular.ttf"])}.get(title_font_family,["DejaVuSans.ttf"])
                    title_font=None
                    for candidate in font_candidates:
                        try:
                            title_font=ImageFont.truetype(candidate,title_cfg["font_size"])
                            break
                        except Exception:
                            continue
                    if title_font is None: title_font=ImageFont.load_default()
                    raw_lines=title_cfg["text"].splitlines() or [title_cfg["text"]]
                    max_line_width=int(output_width*0.88)
                    lines=[]
                    for raw_line in raw_lines:
                        words=raw_line.split()
                        if not words: lines.append(""); continue
                        current=""
                        for word in words:
                            candidate=(current+" "+word).strip()
                            if current and draw.textlength(candidate,font=title_font)>max_line_width:
                                lines.append(current); current=word
                            else: current=candidate
                        if current: lines.append(current)
                    lines=lines or [title_cfg["text"]]
                    boxes=[draw.textbbox((0,0),line,font=title_font,stroke_width=1) for line in lines]
                    widths=[b[2]-b[0] for b in boxes]; heights=[b[3]-b[1] for b in boxes]
                    total_h=sum(heights)+max(0,len(lines)-1)*12
                    y0={"top":int(output_height*0.08),"center":(output_height-total_h)//2,"bottom":int(output_height*0.82)-total_h}[title_cfg["position"]]
                    if title_style_preset=="lower_third": y0=int(output_height*0.72)-total_h
                    if title_plate and widths:
                        pad=max(12,int(title_cfg["font_size"]*0.35))
                        plate_left=max(0,(output_width-max(widths))//2-pad)
                        plate_right=min(output_width,(output_width+max(widths))//2+pad)
                        plate_top=max(0,y0-pad)
                        plate_bottom=min(output_height,y0+total_h+pad)
                        draw.rounded_rectangle((plate_left,plate_top,plate_right,plate_bottom),radius=max(8,int(title_cfg["font_size"]*0.25)),fill=(12,14,18,int(title_plate_opacity*2.55)))
                    preset_stroke={"standard":2,"cinematic":3,"clean":1,"bold":4,"lower_third":2}.get(title_style_preset,2)
                    preset_shadow={"standard":0.06,"cinematic":0.10,"clean":0.02,"bold":0.08,"lower_third":0.05}.get(title_style_preset,0.06)
                    for line,w,h,b in zip(lines,widths,heights,boxes):
                        text_left=(output_width-max(widths))//2
                        if title_align=="left": x0=text_left
                        elif title_align=="right": x0=text_left+max(widths)-w
                        else: x0=(output_width-w)//2
                        if title_shadow and title_shadow_strength>0: draw.text((x0+max(2,int(title_cfg["font_size"]*preset_shadow)),y0-b[1]+max(2,int(title_cfg["font_size"]*preset_shadow))),line,font=title_font,fill=(0,0,0,int(title_shadow_strength*2.55)))
                        draw.text((x0,y0-b[1]),line,font=title_font,fill=(*title_rgb,int(title_cfg["opacity"]*2.55)),stroke_width=title_outline_width,stroke_fill=(*title_outline_rgb,int(title_cfg["opacity"]*1.7)))
                        y0+=h+12
                    title_png=td/"title_overlay.png"; title_img.save(title_png)
                    title_fade=min(title_anim_duration,title_exit_duration,(title_cfg["end"]-title_cfg["start"])/2)
                    title_filters=[f"[1:v]format=rgba,setpts=PTS-STARTPTS+{title_cfg['start']:.6f}/TB"]
                    if title_animation=="fade":
                        title_filters[0]+=f",fade=t=in:st={title_cfg['start']:.3f}:d={min(title_anim_duration,title_cfg['end']-title_cfg['start']):.3f}:alpha=1"
                    if title_exit_animation=="fade":
                        title_filters[0]+=f",fade=t=out:st={max(title_cfg['start'],title_cfg['end']-title_exit_duration):.3f}:d={min(title_exit_duration,title_cfg['end']-title_cfg['start']):.3f}:alpha=1"
                    title_filters[0]+="[tit];"
                    anim_duration=max(0.1,min(title_anim_duration,title_cfg['end']-title_cfg['start']))
                    exit_d=max(0.1,min(title_exit_duration,title_cfg['end']-title_cfg['start']))
                    x_expr="0"; y_expr="0"
                    entry_p=f"min(max((t-{title_cfg['start']:.3f})/{anim_duration:.3f},0),1)"
                    exit_p=f"min(max(({title_cfg['end']:.3f}-t)/{exit_d:.3f},0),1)"
                    if title_animation=="slide_up": y_expr=f"if(lt(t,{title_cfg['start']+anim_duration:.3f}),{output_height}*(1-{entry_p}),0)"
                    elif title_animation=="slide_down": y_expr=f"if(lt(t,{title_cfg['start']+anim_duration:.3f}),-{output_height}*(1-{entry_p}),0)"
                    elif title_animation=="slide_left": x_expr=f"if(lt(t,{title_cfg['start']+anim_duration:.3f}),{output_width}*(1-{entry_p}),0)"
                    elif title_animation=="slide_right": x_expr=f"if(lt(t,{title_cfg['start']+anim_duration:.3f}),-{output_width}*(1-{entry_p}),0)"
                    if title_exit_animation=="slide_up": y_expr=f"if(gt(t,{title_cfg['end']-exit_d:.3f}),-{output_height}*(1-{exit_p}),"+y_expr+")"
                    elif title_exit_animation=="slide_down": y_expr=f"if(gt(t,{title_cfg['end']-exit_d:.3f}),{output_height}*(1-{exit_p}),"+y_expr+")"
                    elif title_exit_animation=="slide_left": x_expr=f"if(gt(t,{title_cfg['end']-exit_d:.3f}),-{output_width}*(1-{exit_p}),"+x_expr+")"
                    elif title_exit_animation=="slide_right": x_expr=f"if(gt(t,{title_cfg['end']-exit_d:.3f}),{output_width}*(1-{exit_p}),"+x_expr+")"
                    elif title_animation=="zoom": title_filters[0]+=",scale=w='iw*(0.5+0.5*min(max((t-"+f"{title_cfg['start']:.3f})/{anim_duration:.3f},0),1))':h='ih*(0.5+0.5*min(max((t-"+f"{title_cfg['start']:.3f})/{anim_duration:.3f},0),1))':eval=frame"
                    if title_exit_animation=="zoom": title_filters[0]+=",scale=w='iw*min(max((t-"+f"{title_cfg['end']:.3f})/{exit_d:.3f}+1,0),1)':h='ih*min(max((t-"+f"{title_cfg['end']:.3f})/{exit_d:.3f}+1,0),1)':eval=frame"
                    title_filters[0]+=f"[tit];[0:v][tit]overlay=x='{x_expr}':y='{y_expr}':enable='between(t,{title_cfg['start']:.3f},{title_cfg['end']:.3f})':eof_action=repeat[v]"
                    title_render=td/"title_render.mp4"
                    rr=subprocess.run([ffmpeg,"-y","-i",str(final),"-loop","1","-i",str(title_png),"-filter_complex",title_filters[0],"-map","[v]","-map","0:a?","-t",f"{timeline_duration:.3f}","-c:v","libx264","-preset","ultrafast","-crf",str(export_crf),"-pix_fmt","yuv420p","-c:a","copy","-movflags","+faststart",str(title_render)],capture_output=True,text=True,timeout=600)
                    if rr.returncode or not title_render.exists(): raise RuntimeError("Title overlay render failed: "+(rr.stderr or "unknown")[-1500:])
                    final=title_render
                if subtitle_enabled and subtitle_file:
                    from timeline import srt_to_ass_content
                    timeline_duration=float(transition_plan["total_duration"])
                    ass_content=srt_to_ass_content(subtitle_file.getvalue().decode("utf-8-sig"),subtitle_size,subtitle_position,timeline_duration,subtitle_offset,output_width,output_height,subtitle_color,subtitle_outline_color,subtitle_bold,subtitle_outline_width,subtitle_shadow)
                    ass_path=td/"zenith_subtitles.ass"
                    ass_path.write_text(ass_content,encoding="utf-8")
                    ass_escaped=str(ass_path).replace("\\\\","/").replace(":","\\\\:").replace("'","\\\\'")
                    subtitle_render=td/"subtitle_render.mp4"
                    rr=subprocess.run([ffmpeg,"-y","-i",str(final),"-vf",f"subtitles=filename='{ass_escaped}'","-map","0:v","-map","0:a?","-t",f"{timeline_duration:.3f}","-c:v","libx264","-preset","ultrafast","-crf",str(export_crf),"-pix_fmt","yuv420p","-c:a","copy","-movflags","+faststart",str(subtitle_render)],capture_output=True,text=True,timeout=600)
                    if rr.returncode or not subtitle_render.exists(): raise RuntimeError("Subtitle render failed: "+(rr.stderr or "unknown")[-1500:])
                    final=subtitle_render
                if audio_tracks:
                    timeline_duration=float(transition_plan["total_duration"])
                    from timeline import validate_audio_tracks
                    validated_tracks=validate_audio_tracks(audio_tracks,timeline_duration)
                    audio_probe = subprocess.run(
                        [ffmpeg, "-hide_banner", "-i", str(final)],
                        capture_output=True, text=True, timeout=45,
                    )
                    probe_text = (audio_probe.stderr or "") + (audio_probe.stdout or "")
                    has_base_audio = ffmpeg_has_audio_stream(probe_text)
                    audio_inputs=[]
                    base_audio_input = 0
                    track_input_offset = 1
                    if not has_base_audio:
                        # Keep external music/narration usable even when the picture has no source audio.
                        audio_inputs += [
                            "-f", "lavfi", "-t", f"{timeline_duration:.3f}", "-i",
                            "anullsrc=channel_layout=stereo:sample_rate=44100",
                        ]
                        base_audio_input = 1
                        track_input_offset = 2
                    from timeline import build_noise_gate_filter, build_parametric_eq_filter, build_voice_cleanup_filter, build_deesser_filter, build_voice_ducking_filter
                    deesser_filter=build_deesser_filter(deesser_enabled,deesser_intensity,deesser_ducking,deesser_content)
                    voice_filter=build_voice_cleanup_filter(voice_cleanup_enabled,voice_rumble,voice_noise)
                    gate_filter=build_noise_gate_filter(gate_enabled,gate_threshold,gate_ratio,gate_attack,gate_release,gate_range)
                    eq_filter=build_parametric_eq_filter(eq_enabled,*[value for band in eq_band_values for value in band])
                    base_chain=f"[{base_audio_input}:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,asetpts=PTS-STARTPTS,volume={video_gain}"
                    if voice_filter:
                        base_chain += "," + voice_filter
                    if deesser_filter:
                        base_chain += "," + deesser_filter
                    if gate_filter:
                        base_chain += "," + gate_filter
                    if eq_filter:
                        base_chain += "," + eq_filter
                    filter_parts=[f"{base_chain}[base]"]
                    mix_labels=["base"]
                    for track_no, track in enumerate(validated_tracks):
                        audio_item=st.session_state.timeline_audio[track["index"]]
                        audio_path=td/f"audio_track_{track_no}{safe_file_suffix(audio_item['name'], {'.mp3', '.wav', '.m4a', '.aac', '.ogg'}, '.mp3')}"
                        save_bounded_fileobj(audio_item["source"], audio_path, MAX_TIMELINE_MEDIA_BYTES)
                        input_no=track_no+track_input_offset
                        audio_inputs += ["-i",str(audio_path)]
                        label=f"track{track_no}"
                        track_end=track["end"] if track["end"] > 0 else timeline_duration
                        track_duration=track_end-track["start"]
                        fade_parts=[]
                        if track["fade_in"] > 0:
                            fade_parts.append(f"afade=t=in:st=0:d={min(track['fade_in'],track_duration):.3f}")
                        if track["fade_out"] > 0:
                            fade_parts.append(f"afade=t=out:st={max(0,track_duration-min(track['fade_out'],track_duration)):.3f}:d={min(track['fade_out'],track_duration):.3f}")
                        pan_value=float(track.get("pan",0.0))
                        left_gain=min(1.0,1.0-pan_value)
                        right_gain=min(1.0,1.0+pan_value)
                        chain=(f"[{input_no}:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,"
                               f"pan=stereo|c0={left_gain:.6f}*c0|c1={right_gain:.6f}*c1,"
                               f"asetpts=PTS-STARTPTS,atrim=duration={track_duration:.3f},"
                               f"volume='{track['gain']:.6f}*({track['volume_expression']})':eval=frame,")
                        if fade_parts:
                            chain += ",".join(fade_parts)+","
                        chain += f"adelay={int(round(track['start']*1000))}:all=1,apad,atrim=duration={timeline_duration:.3f}[{label}]"
                        filter_parts.append(chain)
                        mix_labels.append(label)
                    duck_filter=build_voice_ducking_filter(voice_ducking_enabled,duck_threshold,duck_ratio,duck_attack,duck_release,duck_makeup)
                    if duck_filter:
                        sidechain_labels=[f"voice_sc{track_no}" for track_no in range(len(validated_tracks))]
                        split_outputs=["[base_mix]"]+[f"[{label}]" for label in sidechain_labels]
                        filter_parts.append(f"[base]asplit={len(split_outputs)}{''.join(split_outputs)}")
                        mix_labels[0]="base_mix"
                        for track_no, sidechain_label in enumerate(sidechain_labels):
                            source_label=f"track{track_no}"
                            ducked_label=f"ducked{track_no}"
                            strength=max(0.0,min(1.0,float(validated_tracks[track_no].get("duck_strength",100))/100.0))
                            track_duck_filter=build_voice_ducking_filter(voice_ducking_enabled and strength>0,duck_threshold,1.0+(duck_ratio-1.0)*strength,duck_attack,duck_release,duck_makeup)
                            if track_duck_filter:
                                filter_parts.append(f"[{source_label}][{sidechain_label}]{track_duck_filter}[{ducked_label}]")
                                mix_labels[track_no+1]=ducked_label
                    from timeline import build_compressor_filter, build_limiter_filter, build_audio_bus_space_filter, build_audio_bus_stereo_width_filter, build_audio_bus_balance_filter, build_audio_bus_polarity_filter, build_audio_bus_mono_compatibility_filter
                    compressor_filter=build_compressor_filter(compressor_enabled,compressor_threshold,compressor_ratio,compressor_attack,compressor_release,compressor_makeup,compressor_knee)
                    limiter_filter=build_limiter_filter(limiter_enabled,limiter_ceiling)
                    bus_track_labels = {name: [] for name in ("music", "sfx", "ambience", "dialogue")}
                    for track_no, track in enumerate(validated_tracks):
                        bus_track_labels[str(track.get("bus", "music"))].append(mix_labels[track_no + 1])
                    final_mix_labels = [mix_labels[0]]
                    for bus_name, labels in bus_track_labels.items():
                        if not labels:
                            continue
                        bus_mix_label = f"bus_{bus_name}_sum"
                        bus_output_label = f"bus_{bus_name}_processed"
                        bus_inputs = "".join(f"[{label}]" for label in labels)
                        bus_chain = f"{bus_inputs}amix=inputs={len(labels)}:duration=longest:dropout_transition=0:normalize=0"
                        bus_cfg = bus_settings.get(bus_name, {})
                        bus_gain_value = float(bus_cfg.get("gain", 1.0))
                        bus_chain += f",volume={bus_gain_value:.6f}"
                        bus_comp_filter = build_compressor_filter(
                            bool(bus_cfg.get("compressor_enabled", False)),
                            float(bus_cfg.get("compressor_threshold", -18.0)),
                            float(bus_cfg.get("compressor_ratio", 3.0)),
                        )
                        bus_eq_filter = build_parametric_eq_filter(
                            bool(bus_cfg.get("eq_enabled", False)),
                            120.0, float(bus_cfg.get("eq_low", 0.0)), 1.0,
                            1000.0, float(bus_cfg.get("eq_mid", 0.0)), 1.0,
                            8000.0, float(bus_cfg.get("eq_high", 0.0)), 1.0,
                        )
                        if bus_comp_filter:
                            bus_chain += "," + bus_comp_filter
                        if bus_eq_filter:
                            bus_chain += "," + bus_eq_filter
                        bus_space_filter = build_audio_bus_space_filter(
                            bool(bus_cfg.get("space_enabled", False)),
                            float(bus_cfg.get("space_delay_ms", 90.0)),
                            float(bus_cfg.get("space_decay", 0.25)),
                            float(bus_cfg.get("space_wet", 0.20)),
                        )
                        if bus_space_filter:
                            bus_chain += "," + bus_space_filter
                        bus_stereo_width_filter = build_audio_bus_stereo_width_filter(
                            bool(bus_cfg.get("stereo_width_enabled", False)),
                            float(bus_cfg.get("stereo_width", 1.0)),
                        )
                        if bus_stereo_width_filter:
                            bus_chain += "," + bus_stereo_width_filter
                        bus_balance_filter = build_audio_bus_balance_filter(
                            bool(bus_cfg.get("balance_enabled", False)),
                            float(bus_cfg.get("balance", 0.0)),
                        )
                        if bus_balance_filter:
                            bus_chain += "," + bus_balance_filter
                        bus_polarity_filter = build_audio_bus_polarity_filter(
                            True, bool(bus_cfg.get("invert_left", False)), bool(bus_cfg.get("invert_right", False))
                        )
                        if bus_polarity_filter:
                            bus_chain += "," + bus_polarity_filter
                        bus_mono_filter = build_audio_bus_mono_compatibility_filter(
                            bool(bus_cfg.get("mono_compatibility", False))
                        )
                        if bus_mono_filter:
                            bus_chain += "," + bus_mono_filter
                        filter_parts.append(bus_chain + f"[{bus_output_label}]")
                        final_mix_labels.append(bus_output_label)
                    mix_inputs = "".join(f"[{label}]" for label in final_mix_labels)
                    mix_filter=f"{mix_inputs}amix=inputs={len(final_mix_labels)}:duration=longest:dropout_transition=0:normalize=0"
                    if compressor_filter:
                        mix_filter += "," + compressor_filter
                    if limiter_filter:
                        mix_filter += "," + limiter_filter
                    filter_parts.append(mix_filter+"[aout]")
                    mixed=td/"ZENITH_multitrack_mixed.mp4"
                    rr=subprocess.run(
                        [ffmpeg,"-y","-i",str(final),*audio_inputs,"-filter_complex",";".join(filter_parts),
                         "-map","0:v","-map","[aout]","-t",f"{timeline_duration:.3f}",
                         "-c:v","copy","-c:a","aac","-b:a","192k","-ar","44100","-ac","2",
                         "-movflags","+faststart",str(mixed)],
                        capture_output=True,text=True,timeout=600,
                    )
                    if rr.returncode or not mixed.exists():
                        detail=(rr.stderr or "unknown")[-1600:]
                        raise RuntimeError(f"{tr('ترکیب چندلایه صدا ناموفق شد', 'Multitrack audio mix failed')}: {detail}")
                    final=mixed
                elif voice_cleanup_enabled or deesser_enabled or gate_enabled or eq_enabled or compressor_enabled or limiter_enabled:
                    from timeline import build_compressor_filter, build_limiter_filter, build_noise_gate_filter, build_parametric_eq_filter, build_voice_cleanup_filter, build_deesser_filter
                    deesser_filter=build_deesser_filter(deesser_enabled,deesser_intensity,deesser_ducking,deesser_content)
                    voice_filter=build_voice_cleanup_filter(voice_cleanup_enabled,voice_rumble,voice_noise)
                    gate_filter=build_noise_gate_filter(gate_enabled,gate_threshold,gate_ratio,gate_attack,gate_release,gate_range)
                    eq_filter=build_parametric_eq_filter(eq_enabled,*[value for band in eq_band_values for value in band])
                    compressor_filter=build_compressor_filter(compressor_enabled,compressor_threshold,compressor_ratio,compressor_attack,compressor_release,compressor_makeup,compressor_knee)
                    limiter_filter=build_limiter_filter(limiter_enabled,limiter_ceiling)
                    audio_filters=[item for item in (voice_filter,deesser_filter,gate_filter,eq_filter,compressor_filter,limiter_filter) if item]
                    output_audio_filter=",".join(audio_filters)
                    protected=td/"ZENITH_audio_processed_output.mp4"
                    rr=subprocess.run(
                        [ffmpeg,"-y","-i",str(final),"-map","0:v:0","-map","0:a:0?",
                         "-af",output_audio_filter,"-c:v","copy","-c:a","aac","-b:a","192k",
                         "-ar","44100","-ac","2","-movflags","+faststart",str(protected)],
                        capture_output=True,text=True,timeout=600,
                    )
                    if rr.returncode or not protected.exists():
                        detail=(rr.stderr or "unknown")[-1600:]
                        raise RuntimeError(f"{tr('محافظت از پیک خروجی ناموفق شد','Output peak protection failed')}: {detail}")
                    final=protected
                validate_output_file(final, ffmpeg=ffmpeg)
                status.success(tr("رندر آماده شد.", "Render complete."))
                if should_inline_preview(final.stat().st_size, MAX_INLINE_VIDEO_PREVIEW_BYTES):
                    st.video(str(final))
                else:
                    st.info(tr("پیش‌نمایش فایل حجیم برای حفظ حافظه غیرفعال شد؛ خروجی کامل قابل دانلود است.",
                               "Inline preview skipped for this large file to conserve memory; the full export is available to download."))
                with final.open("rb") as download_file:
                    st.download_button(tr("دانلود ویدئوی نهایی", "Download final video"),data=download_file,file_name="ZENITH_combined.mp4",mime="video/mp4")
                if analyze_rendered_mix:
                    try:
                        status.write(tr("در حال تحلیل صدای خروجی نهایی (حداکثر پنج دقیقه اول)...", "Analyzing final rendered audio (up to the first five minutes)..."))
                        phase_decode = subprocess.run(
                            [ffmpeg, "-hide_banner", "-loglevel", "error", "-i", str(final),
                             "-t", "300", "-vn", "-ac", "2", "-ar", "12000",
                             "-f", "s16le", "-acodec", "pcm_s16le", "pipe:1"],
                            capture_output=True, timeout=180,
                        )
                        if phase_decode.returncode or not phase_decode.stdout:
                            detail = (phase_decode.stderr or b"No audio stream was found in the rendered output.").decode("utf-8", errors="replace")[-900:]
                            raise RuntimeError(detail)
                        from timeline import analyze_stereo_phase_pcm, analyze_stereo_phase_history_pcm, parse_loudnorm_stats
                        final_phase = analyze_stereo_phase_pcm(phase_decode.stdout, 12000)
                        final_history = analyze_stereo_phase_history_pcm(phase_decode.stdout, 12000, 1.0)
                        loudness_run = subprocess.run(
                            [ffmpeg, "-hide_banner", "-i", str(final), "-t", "300", "-vn",
                             "-af", "loudnorm=I=-14:TP=-1.0:LRA=11:print_format=json",
                             "-f", "null", "-"],
                            capture_output=True, text=True, timeout=180,
                        )
                        if loudness_run.returncode:
                            raise RuntimeError((loudness_run.stderr or "Final mix loudness measurement failed.")[-900:])
                        final_loudness = parse_loudnorm_stats(loudness_run.stderr)
                        st.session_state["rendered_mix_analysis"] = {
                            "phase": final_phase, "history": final_history,
                            "loudness": final_loudness, "duration": final_phase["duration_seconds"],
                        }
                        st.markdown("#### " + tr("گزارش صوتی میکس نهایی", "Final Render Audio Report"))
                        st.caption(tr("این نتایج از فایل ویدئویی رندرشده و پس از اعمال پردازش‌ها، باس‌ها و محدودکننده گرفته شده‌اند.", "These measurements come from the rendered video after its track processing, buses and output limiter."))
                        report_cols = st.columns(4)
                        corr = final_phase["correlation"]
                        report_cols[0].metric(tr("همبستگی استریو", "Stereo correlation"), "N/A" if corr is None else f"{corr:+.2f}")
                        report_cols[1].metric("Integrated loudness", f'{final_loudness["integrated_lufs"]:.1f} LUFS')
                        report_cols[2].metric("True Peak", f'{final_loudness["true_peak_dbtp"]:.1f} dBTP')
                        report_cols[3].metric(tr("افت در مونو", "Mono fold-down loss"), f'{final_phase["mono_loss_db"]:.1f} dB')
                        if final_phase["risk"] == "high":
                            st.error(tr("هشدار فاز: در میکس نهایی احتمال حذف یا افت شدید صدا هنگام تبدیل به مونو وجود دارد.", "Phase warning: the final mix may suffer strong cancellation or severe level loss when folded down to mono."))
                        elif final_phase["risk"] == "watch":
                            st.warning(tr("احتیاط فاز: بخشی از میکس نهایی نیازمند بررسی شنیداری است.", "Phase caution: part of the final mix should be checked by listening."))
                        elif final_phase["risk"] == "silent":
                            st.info(tr("صدای خروجی در بازه بررسی‌شده تقریباً بی‌صداست.", "The rendered audio is nearly silent in the analyzed section."))
                        else:
                            st.success(tr("بررسی فاز میکس نهایی: ریسک پایین.", "Final mix phase check: low risk."))
                        import pandas as pd
                        history_frame = pd.DataFrame([
                            {"Time (s)": round(item["mid_seconds"], 2), "L/R correlation": item["correlation"]}
                            for item in final_history
                        ]).set_index("Time (s)")
                        st.line_chart(history_frame, y="L/R correlation", y_min=-1.0, y_max=1.0)
                        st.caption(tr("تحلیل فقط پنج دقیقه اول فایل رندرشده را پوشش می‌دهد. برای فایل‌های طولانی‌تر، این گزارش نماینده کل مدت ویدئو نیست.", "Analysis covers only the first five minutes of the rendered file. For longer videos, this report does not represent the entire duration."))
                        status.success(tr("گزارش صوتی میکس نهایی آماده شد.", "Final mix audio report is ready."))
                    except Exception as analysis_error:
                        st.warning(tr("ویدئو با موفقیت رندر شد، اما تحلیل صوتی کامل نشد: ", "The video rendered successfully, but audio analysis did not complete: ") + str(analysis_error))
        except subprocess.TimeoutExpired:
            st.error(tr("زمان مجاز رندر یا پردازش تمام شد. پروژه را سبک‌تر کن و دوباره تلاش کن؛ فایل‌های موقت به‌صورت خودکار پاک می‌شوند.", "Rendering or processing timed out. Reduce the project workload and try again; temporary files are cleaned up automatically."))
        except Exception as e: st.error(f"خطا در رندر: {e}")
    elif st.session_state.timeline_video and len(st.session_state.timeline_video)<2:
        st.info(tr("برای رندر ترکیبی، حداقل دو کلیپ وارد کنید.", "Add at least two clips to render a combined video."))
    
    st.subheader(tr("۷ — تایم‌لاین چندلایه", "7 — Multitrack timeline"))
    ordered=sorted(st.session_state.timeline_video,key=lambda x:x.get("start",0))
    if "timeline_waveform_cache" not in st.session_state:
        st.session_state.timeline_waveform_cache = {}
    active_audio_cache_keys = {
        str(item.get("asset_id", "")) for item in st.session_state.timeline_audio
        if item.get("asset_id")
    }
    prune_cache_items(st.session_state.timeline_waveform_cache, active_audio_cache_keys)
    if ordered:
        total=max((float(c.get("start",0))+float(c.get("duration",0)) for c in ordered),default=0)
        total=max(total,0.1)
        st.metric(tr("مدت تخمینی پروژه", "Estimated project duration"),f"{total:.1f} s")
        drag_scale = max(total + 5.0, 10.0)
        drag_clips = [
            {"id": str(item["clip_id"]), "name": str(item.get("name", "Clip")),
             "kind": "video", "lane": "V1 · MAIN VIDEO",
             "start": float(item.get("start", 0.0)), "duration": float(item.get("duration", 0.0))}
            for item in ordered
        ]
        for visual_idx, item in enumerate(st.session_state.timeline_visual):
            visual_end = float(item.get("end", 0.0)) or total
            if visual_end > float(item.get("start", 0.0)):
                drag_clips.append({"id": f"visual-{visual_idx}", "index": visual_idx, "kind": "visual",
                    "lane": f"V{visual_idx + 2} · {str(item.get('name', 'Overlay'))}",
                    "name": str(item.get("name", "Overlay")), "start": float(item.get("start", 0.0)),
                    "duration": min(total, visual_end) - float(item.get("start", 0.0))})
        # Cache compact waveform peaks per imported audio asset.
        import array
        mix_peak_contributors = []
        solo_peak_mode = any(item.get("enabled", True) and item.get("solo", False) for item in st.session_state.timeline_audio)
        for audio_idx, item in enumerate(st.session_state.timeline_audio):
            cache_key = str(item.get("asset_id", ""))
            if cache_key not in st.session_state.timeline_waveform_cache:
                peaks = []
                try:
                    ffmpeg = __import__("imageio_ffmpeg").get_ffmpeg_exe()
                    with tempfile.TemporaryDirectory() as wave_dir:
                        wave_path = Path(wave_dir) / ("waveform" + safe_file_suffix(item["name"], {".mp3", ".wav", ".m4a", ".aac", ".ogg"}, ".mp3"))
                        save_bounded_fileobj(item["source"], wave_path, MAX_TIMELINE_MEDIA_BYTES)
                        decoded = subprocess.run([ffmpeg, "-v", "error", "-i", str(wave_path), "-vn", "-ac", "1", "-ar", "1000", "-t", "1800", "-f", "s16le", "pipe:1"], capture_output=True, timeout=45)
                        if decoded.returncode == 0 and decoded.stdout:
                            samples = array.array("h")
                            samples.frombytes(decoded.stdout[:len(decoded.stdout) - len(decoded.stdout) % 2])
                            bucket = max(1, (len(samples) + 419) // 420)
                            for offset in range(0, len(samples), bucket):
                                chunk = samples[offset:offset + bucket]
                                peaks.append(round(max((abs(v) for v in chunk), default=0) / 32768, 3))
                except Exception:
                    peaks = []
                set_bounded_cache_item(st.session_state.timeline_waveform_cache, cache_key, peaks, max_entries=32)
            audio_end = float(item.get("end", 0.0)) or total
            if audio_end > float(item.get("start", 0.0)):
                drag_clips.append({"id": f"audio-{audio_idx}", "index": audio_idx, "kind": "audio",
                    "lane": f"A{audio_idx + 1} · {str(item.get('name', 'Audio'))}",
                    "name": str(item.get("name", "Audio")), "start": float(item.get("start", 0.0)),
                    "duration": min(total, audio_end) - float(item.get("start", 0.0)),
                    "waveform": st.session_state.timeline_waveform_cache.get(cache_key, []),
                    "gain": float(item.get("gain", 0.35)), "fade_in": float(item.get("fade_in", 0.0)),
                    "fade_out": float(item.get("fade_out", 0.0)),
                     "volume_points": list(item.get("volume_points", []))})
            cached_peaks = st.session_state.timeline_waveform_cache.get(cache_key, [])
            source_peak = max(cached_peaks, default=0.0)
            estimated_peak = min(1.0, source_peak * float(item.get("gain", 0.35)))
            mix_peak_contributors.append({
                "peak": source_peak, "gain": float(item.get("gain", 0.35)),
                "bus": item.get("bus", "music"), "enabled": item.get("enabled", True),
                "solo": item.get("solo", False),
            })
            peak_db = 20 * __import__("math").log10(max(estimated_peak, 1e-6))
            meter_width = round(estimated_peak * 100, 1)
            meter_color = "#d65b50" if estimated_peak >= 0.95 else ("#d5ad53" if estimated_peak >= 0.70 else "#55a783")
            st.markdown(
                f'<div style="margin:3px 0 9px 116px;padding:5px 8px;background:#17191b;border:1px solid #303236;border-radius:5px">'
                f'<div style="display:flex;justify-content:space-between;color:#aaa;font:10px sans-serif"><span>PEAK ESTIMATE · {__import__("html").escape(str(item.get("name","Audio")))}</span><b>{peak_db:.1f} dBFS</b></div>'
                f'<div style="height:7px;background:#292c2f;border-radius:5px;margin-top:5px;overflow:hidden"><div style="height:100%;width:{meter_width}%;background:{meter_color};border-radius:5px"></div></div></div>',
                unsafe_allow_html=True,
            )
        if mix_peak_contributors:
            from timeline import estimate_audio_bus_peaks
            bus_estimates = estimate_audio_bus_peaks(mix_peak_contributors, bus_settings)
            bus_risk_colors = {"low": "#55a783", "watch": "#d5ad53", "high": "#d65b50"}
            bus_risk_names = {
                "low": tr("ریسک پایین", "LOW RISK"),
                "watch": tr("احتیاط", "CAUTION"),
                "high": tr("ریسک پیک بالا", "HIGH PEAK RISK"),
            }
            st.markdown("#### " + tr("نمایشگر پیک گروه‌های صدا", "Audio Bus Peak Estimates"))
            bus_titles = {"music": bus_labels["music"], "sfx": bus_labels["sfx"],
                          "ambience": bus_labels["ambience"], "dialogue": bus_labels["dialogue"]}
            bus_cols = st.columns(4)
            for bus_no, bus_name in enumerate(("music", "sfx", "ambience", "dialogue")):
                estimate = bus_estimates["buses"][bus_name]
                with bus_cols[bus_no]:
                    color = bus_risk_colors[estimate["risk"]]
                    st.metric(bus_titles[bus_name], f'{estimate["dbfs"]:.1f} dBFS',
                              delta=f'{estimate["contributors"]} {tr("ترک", "tracks")}')
                    st.caption(bus_risk_names[estimate["risk"]])
            combined = bus_estimates["combined"]
            combined_color = bus_risk_colors[combined["risk"]]
            st.markdown(
                f'<div style="margin:8px 0;padding:10px 12px;background:#17191b;border:1px solid {combined_color};border-radius:7px">'
                f'<b style="color:{combined_color}">{tr("برآورد مجموع باس‌ها", "COMBINED BUS PEAK ESTIMATE")}</b>'
                f'<span style="float:right;color:#ddd">{combined["dbfs"]:.1f} dBFS · {combined["contributors"]} {tr("ترک فعال","active tracks")}</span>'
                f'<div style="color:#999;font-size:11px;margin-top:5px">{tr("برآورد محافظه‌کارانه با درنظرگرفتن Gain، Mute و Solo گروه‌ها و ترک‌ها؛ این نمایشگر زنده نیست و جای اندازه‌گیری خروجی رندرشده را نمی‌گیرد.", "Conservative estimate accounting for bus/track Gain, Mute and Solo. This is not a live meter and does not replace measurement of the rendered output.")}</div></div>',
                unsafe_allow_html=True,
            )
        drag_event = timeline_drag(drag_clips, drag_scale, key="timeline_multitrack_drag")
        if isinstance(drag_event, dict) and drag_event.get("event_id") != st.session_state.get("timeline_last_drag_event"):
            st.session_state["timeline_last_drag_event"] = drag_event.get("event_id")
            try:
                checkpoint_timeline()
                moved_id, mode, kind = str(drag_event.get("id", "")), str(drag_event.get("mode", "move")), str(drag_event.get("kind", "video"))
                if kind == "video":
                    if mode in {"trim_left", "trim_right"}:
                        st.session_state.timeline_video = trim_timeline_clip(
                            st.session_state.timeline_video, moved_id, "left" if mode == "trim_left" else "right",
                            drag_event.get("delta", 0.0))
                        notice_fa, notice_en = "لبه کلیپ ویدئو برش خورد.", "Video clip edge trimmed."
                    else:
                        st.session_state.timeline_video = move_timeline_clip_to_start(
                            st.session_state.timeline_video, moved_id, drag_event.get("start"))
                        notice_fa, notice_en = "کلیپ ویدئو جابه‌جا شد.", "Video clip moved."
                    st.session_state["monitor_clip"] = next((i for i, item in enumerate(st.session_state.timeline_video)
                        if str(item.get("clip_id")) == moved_id), 0)
                elif kind == "audio":
                    track_index = int(drag_event.get("index", -1))
                    if mode == "envelope_point":
                        item = dict(st.session_state.timeline_audio[track_index])
                        item.setdefault("volume_points", [])
                        point_time = round(float(drag_event.get("point_time", 0.0)) * 30) / 30
                        point_gain = min(2.0, max(0.0, float(drag_event.get("point_gain", 1.0))))
                        duration = max(1.0 / 30.0, float(item.get("end", 0.0) or total) - float(item.get("start", 0.0)))
                        point_time = min(duration, max(0.0, point_time))
                        points = list(item["volume_points"])
                        nearest = next((i for i, point in enumerate(points)
                                        if abs(float(point.get("time", 0.0)) - point_time) <= 0.12), None)
                        point = {"time": point_time, "gain": round(point_gain, 3)}
                        if nearest is None:
                            points.append(point)
                        else:
                            points[nearest] = point
                        item["volume_points"] = sorted(points, key=lambda value: float(value["time"]))
                        build_volume_expression(item["volume_points"], duration)
                        st.session_state.timeline_audio[track_index] = item
                        notice_fa, notice_en = "نقطه اتوماسیون بلندی صدا اضافه یا ویرایش شد.", "Volume automation point added or edited."
                    elif mode in {"fade_in", "fade_out"}:
                        item = dict(st.session_state.timeline_audio[track_index])
                        span = max(1.0 / 30.0, float(item.get("end", 0.0) or total) - float(item.get("start", 0.0)))
                        field = "fade_in" if mode == "fade_in" else "fade_out"
                        item[field] = round(min(span, max(0.0, float(item.get(field, 0.0)) + float(drag_event.get("delta", 0.0)))) * 30) / 30
                        st.session_state.timeline_audio[track_index] = item
                        suffix = "fi" if field == "fade_in" else "fo"
                        st.session_state[f"aud_{suffix}_{item['asset_id']}"] = item[field]
                        notice_fa, notice_en = "مدت محوشدن صدا با ماوس تنظیم شد.", "Audio fade adjusted with the mouse."
                    else:
                        st.session_state.timeline_audio = adjust_timed_track(st.session_state.timeline_audio,
                            track_index, mode, drag_event.get("delta", 0.0), total)
                        st.session_state[f"aud_start_{st.session_state.timeline_audio[track_index]['asset_id']}"] = st.session_state.timeline_audio[track_index]["start"]
                        st.session_state[f"aud_end_{st.session_state.timeline_audio[track_index]['asset_id']}"] = st.session_state.timeline_audio[track_index]["end"]
                        notice_fa, notice_en = "زمان‌بندی لایه صوتی تغییر کرد.", "Audio track timing updated."
                elif kind == "visual":
                    track_index = int(drag_event.get("index", -1))
                    st.session_state.timeline_visual = adjust_timed_track(st.session_state.timeline_visual,
                        track_index, mode, drag_event.get("delta", 0.0), total)
                    st.session_state[f"visual_start_{st.session_state.timeline_visual[track_index]['visual_id']}"] = st.session_state.timeline_visual[track_index]["start"]
                    st.session_state[f"visual_end_{st.session_state.timeline_visual[track_index]['visual_id']}"] = st.session_state.timeline_visual[track_index]["end"]
                    notice_fa, notice_en = "زمان‌بندی لایه تصویری تغییر کرد.", "Visual layer timing updated."
                else:
                    raise ValueError("Unknown timeline lane.")
                st.session_state["timeline_notice"] = tr(notice_fa + " برای بازگردانی از Undo استفاده کن.",
                                                         notice_en + " Use Undo to revert.")
                st.rerun()
            except (ValueError, TypeError) as exc:
                st.warning(tr("این ویرایش قابل قبول نیست: ", "That edit is not valid: ") + str(exc))
    
        st.markdown('<div class="zenith-timeline">',unsafe_allow_html=True)
        ticks=''.join(f'<span>{total*p/4:.1f}s</span>' for p in range(5))
        st.markdown(f'<div class="zenith-ruler">{ticks}</div>',unsafe_allow_html=True)
        def draw_lane(label, clips, kind):
            blocks=[]
            for item in clips:
                start=max(0.0,float(item.get("start",0)))
                end=min(total,start+max(0.0,float(item.get("duration",0))))
                if kind=="visual":
                    end=min(total,float(item.get("end",0)) if float(item.get("end",0))>0 else total)
                    start=max(0.0,float(item.get("start",0)))
                if kind=="audio":
                    start=max(0.0,float(item.get("start",0)))
                    end=min(total,float(item.get("end",0)) if float(item.get("end",0))>0 else total)
                width=max(0.5,(end-start)/total*100)
                left=min(99.5,start/total*100)
                title=__import__("html").escape(str(item.get("name","Track")))
                selected_class = " selected" if kind=="video" and item.get("index")==st.session_state.get("monitor_clip",0) else ""
                blocks.append(f'<div class="zenith-clip {kind}{selected_class}" style="left:{left:.3f}%;width:{width:.3f}%" title="{title}">{title}</div>')
            playhead_left=min(100.0,max(0.0,playhead/total*100))
            marker=f'<div class="zenith-playhead" style="left:{playhead_left:.3f}%"></div>'
            lane_html=f'<div class="zenith-lane"><div class="zenith-lane-name">{__import__("html").escape(label)}</div><div class="zenith-lane-track">{"".join(blocks)}{marker}</div></div>'
            st.markdown(lane_html,unsafe_allow_html=True)
        draw_lane("V1 · MAIN VIDEO",[{"name":c["name"],"start":c.get("start",0),"duration":c.get("duration",0),"index":i} for i,c in sorted(enumerate(st.session_state.timeline_video),key=lambda pair:pair[1].get("start",0))],"video")
    
        st.markdown("**" + tr("انتخاب مستقیم کلیپ از تایم‌لاین", "Select a clip from the timeline") + "**")
        st.caption(tr("برای انتخاب سریع، روی نام هر کلیپ بزن؛ مانیتور و پنل تنظیمات همان کلیپ را باز می‌کنند.", "Choose a clip by name to load it into the monitor and inspector."))
        for row_start in range(0, len(st.session_state.timeline_video), 5):
            clip_cols = st.columns(5)
            for offset, clip_index in enumerate(range(row_start, min(row_start + 5, len(st.session_state.timeline_video)))):
                timeline_clip = st.session_state.timeline_video[clip_index]
                clip_label = str(timeline_clip.get("name", f"Clip {clip_index + 1}"))
                if len(clip_label) > 22:
                    clip_label = clip_label[:19] + "..."
                is_active = clip_index == st.session_state.get("monitor_clip", 0)
                button_label = ("✓ " if is_active else "▰ ") + clip_label
                if clip_cols[offset].button(button_label, key=f"timeline_pick_{timeline_clip['clip_id']}", use_container_width=True):
                    st.session_state["monitor_clip"] = clip_index
                    st.session_state["timeline_playhead"] = float(timeline_clip.get("start", 0.0))
                    st.rerun()
        for visual_no, visual in enumerate(visual_tracks):
            visual_end=float(visual.get("end",0)) if float(visual.get("end",0))>0 else total
            draw_lane(f"V{visual_no+2} · OVERLAY",[{"name":visual["name"],"start":visual["start"],"end":visual_end,"duration":visual_end-visual["start"]}],"visual")
        for audio_no, audio_item in enumerate(st.session_state.timeline_audio):
            draw_lane(f"A{audio_no+1} · AUDIO",[{"name":audio_item["name"],"start":audio_item.get("start",0),"end":audio_item.get("end",0),"duration":total}],"audio")
        st.markdown('</div>',unsafe_allow_html=True)
        st.caption(tr("نمایش بصری زمان‌بندی لایه‌های ویدئو، تصویر و صدا؛ تنظیمات هر ترک در پنل‌های بالاتر قابل تغییر است.", "Visual overview of video, image and audio track timing. Each track can be adjusted in the panels above."))
    else:
        st.info(tr("ویدئو اضافه کنید تا تایم‌لاین نمایش داده شود.", "Add videos to display the timeline."))
    # AI Editing Assistant — optional OpenAI API connection. No key is stored in project files.
    st.divider()
    st.subheader(tr("🤖 دستیار هوشمند تدوین", "🤖 AI Editing Assistant"))
    st.caption(tr("اتصال اختیاری به مدل AI. استفاده از API ممکن است هزینه داشته باشد؛ فقط با کلیک روی دکمه ارسال، درخواست ارسال می‌شود.",
                  "Optional AI model connection. API usage may incur charges; a request is sent only when you click Analyze."))
    ai_api_key = st.text_input(tr("کلید API", "API key"), type="password", key="tl_ai_api_key")
    ai_brief = st.text_area(
        tr("چه تدوینی می‌خواهید؟", "What edit would you like?"),
        placeholder=tr("مثلاً: یک ویدئوی ۳۰ ثانیه‌ای تبلیغاتی با شروع سریع پیشنهاد بده.",
                       "Example: Suggest a 30-second promo with a strong opening."),
        key="tl_ai_brief", height=110,
    )
    ai_context = {
        "request": ai_brief.strip(),
        "video_clips": [{"name": str(c.get("name", "Clip")), "duration": round(float(c.get("duration", 0) or 0), 3),
                         "trim_in": round(float(c.get("trim_in", 0) or 0), 3),
                         "trim_out": round(float(c.get("trim_out", 0) or 0), 3),
                         "start": round(float(c.get("start", 0) or 0), 3)}
                        for c in st.session_state.timeline_video],
        "audio_tracks": [{"name": str(a.get("name", "Audio")), "start": round(float(a.get("start", 0) or 0), 3),
                          "end": round(float(a.get("end", 0) or 0), 3)}
                         for a in st.session_state.timeline_audio],
        "visual_tracks": [{"name": str(v.get("name", "Visual")), "start": round(float(v.get("start", 0) or 0), 3),
                           "end": round(float(v.get("end", 0) or 0), 3)}
                         for v in st.session_state.timeline_visual],
    }
    if st.button(tr("تحلیل و پیشنهاد تدوین با AI", "Analyze and suggest an edit"), key="tl_ai_analyze"):
        if not ai_api_key.strip() or not ai_brief.strip():
            st.warning(tr("کلید API و درخواست تدوین را وارد کنید.", "Enter an API key and an editing request."))
        else:
            with st.spinner(tr("در حال دریافت پیشنهاد...", "Getting AI suggestions...")):
                try:
                    import requests
                    response = requests.post(
                        "https://api.openai.com/v1/chat/completions",
                        headers={"Authorization": "Bearer " + ai_api_key.strip(), "Content-Type": "application/json"},
                        json={"model": "gpt-4o-mini",
                              "messages":[
                                  {"role":"system","content":"You are a careful video editing assistant. Suggest an actionable edit plan using only the provided media metadata. Do not claim to inspect actual media content. Do not execute edits. Return a concise structured plan with timeline, cuts, audio guidance, overlays and cautions. Respond in the user's language."},
                                  {"role":"user","content":json.dumps(ai_context,ensure_ascii=False)}
                              ],
                              "temperature":0.4},
                        timeout=45,
                    )
                    response.raise_for_status()
                    result=response.json().get("choices",[{}])[0].get("message",{}).get("content","")
                    st.session_state["tl_ai_result"]=result
                except Exception:
                    st.error(tr("اتصال یا درخواست ناموفق بود. کلید، دسترسی شبکه و تنظیمات API را بررسی کنید؛ جزئیات حساس نمایش داده نمی‌شود.",
                                "Request failed. Check the key, network access and API settings. Sensitive error details are hidden."))
    if st.session_state.get("tl_ai_result"):
        st.markdown("### " + tr("پیشنهاد هوش مصنوعی", "AI edit suggestion"))
        st.markdown(st.session_state["tl_ai_result"])
        st.warning(tr("این فقط پیشنهاد است؛ هیچ برش، جابه‌جایی یا خروجی خودکار اجرا نشده است.",
                      "This is a suggestion only. No edits or exports were applied automatically."))
    
    st.caption(tr("امکانات موجود: افزودن چند ویدئو و صدا، میکس هم‌زمان چند لایه صوتی با زمان‌بندی و Fade مستقل، پیش‌نمایش، برش، جابه‌جایی کلیپ، نمای گرافیکی و خروجی MP4. فاصله‌های خالی به‌صورت سیاه رندر می‌شوند و هم‌پوشانی کلیپ‌ها پیش از رندر اعتبارسنجی می‌شود. چند لایه مستقل تصویر/ویدئو با تنظیم اندازه، جایگاه، شفافیت و زمان نمایش و انتقال Crossfade در دسترس است؛ امکانات بیشتر در توسعه بعدی اضافه می‌شوند.", "Available: multiple video/audio imports, simultaneous multitrack audio mixing with independent timing, volume and fades, preview, trimming, clip reordering, visual timeline and MP4 export. Gaps render as black video and overlaps are validated before rendering. Multiple independent image/video layers with size, position, opacity and timing controls, plus crossfade transitions, are available. More advanced tools are planned for later development."))
    
    
    # Release per-track widget state after an audio or visual asset is removed.
    # Keep this at the end of the page so active widgets have already been rendered.
    prune_track_widget_state(
        st.session_state,
        [item["asset_id"] for item in st.session_state.timeline_audio],
        [item["visual_id"] for item in st.session_state.timeline_visual],
    )
    
    # Release per-clip widget state after a video clip is removed.
    prune_clip_widget_state(
        st.session_state,
        [item["clip_id"] for item in st.session_state.timeline_video],
    )
    

try:
    _run_timeline_editor()
except Exception as runtime_error:
    st.error("ویرایشگر پس از شروع اجرا با خطای زمان اجرا متوقف شد. جزئیات زیر برای رفع مشکل ثبت شده است. / The editor stopped during runtime; the traceback below identifies the failure.")
    st.exception(runtime_error)
