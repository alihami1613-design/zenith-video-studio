import streamlit as st
from studio_theme import apply_theme
from studio_i18n import setup_language, tr
import subprocess
import tempfile
from pathlib import Path
from timeline import build_timeline_plan, build_transition_plan

st.set_page_config(page_title="ZENITH Timeline", page_icon="🎞️", layout="wide")
locale = setup_language()
apply_theme(direction="rtl" if locale == "fa" else "ltr")
st.title(tr("🎞️ ZENITH — ویرایشگر تایم‌لاین", "🎞️ ZENITH — Timeline Editor"))
st.caption(tr("ویرایشگر مستقل و آزمایشی؛ پردازش سبک برای سازگاری با سیستم‌های معمولی.", "An independent, lightweight timeline editor designed for everyday computers."))
st.warning(tr("این صفحه مستقل است و به صفحات Documentary_Editor و Auto_Studio دست نمی‌زند.", "This page is independent and does not modify Documentary_Editor or Auto_Studio."))

if "timeline_video" not in st.session_state:
    st.session_state.timeline_video = []
if "timeline_audio" not in st.session_state:
    st.session_state.timeline_audio = []

def move_clip(index, direction):
    clips = st.session_state.timeline_video
    target = index + direction
    if 0 <= target < len(clips):
        clips[index], clips[target] = clips[target], clips[index]
        # Keep a simple sequential timeline after reordering.
        cursor = 0.0
        for item in clips:
            item["start"] = cursor
            item["duration"] = max(.1, float(item.get("trim_out", 5))-float(item.get("trim_in", 0)))
            cursor += item["duration"]

st.subheader(tr("۱ — وارد کردن رسانه", "1 — Import media"))
videos = st.file_uploader(tr("ویدئوها (V1)", "Videos (V1)"), type=["mp4","mov","mkv","avi","webm"], accept_multiple_files=True, key="tl_v")
audios = st.file_uploader(tr("فایل‌های صوتی", "Audio files"), type=["mp3","wav","m4a","aac","ogg"], accept_multiple_files=True, key="tl_a")
if st.button(tr("افزودن رسانه", "Add media")):
    for f in videos or []:
        if f.name not in [x["name"] for x in st.session_state.timeline_video]:
            next_start = max(
                (float(x.get("start", 0.0)) + float(x.get("duration", 5.0))
                 for x in st.session_state.timeline_video),
                default=0.0,
            )
            st.session_state.timeline_video.append({"name":f.name,"size":f.size,"duration":5.0,"start":next_start,"trim_in":0.0,"trim_out":5.0,"source":f})
    for f in audios or []:
        if f.name not in [x["name"] for x in st.session_state.timeline_audio]:
            st.session_state.timeline_audio.append({"name":f.name,"size":f.size,"source":f})
    st.success(tr("رسانه اضافه شد.", "Media added."))

st.divider()
st.subheader(tr("۲ — تنظیم کلیپ‌ها", "2 — Configure clips"))
for i, clip in enumerate(st.session_state.timeline_video):
    with st.expander(f"V1 · {clip['name']}", expanded=False):
        col1,col2,col3 = st.columns(3)
        clip["trim_in"] = col1.number_input(tr("شروع برش (ثانیه)", "Trim in (seconds)"), min_value=0.0, value=float(clip.get("trim_in",0)), step=.1, key=f"tin{i}")
        clip["trim_out"] = col2.number_input(tr("پایان برش (ثانیه)", "Trim out (seconds)"), min_value=.1, value=max(float(clip.get("trim_out",5)),float(clip.get("trim_in",0))+.1), step=.1, key=f"tout{i}")
        clip["start"] = col3.number_input(tr("شروع روی تایم‌لاین (ثانیه)", "Timeline start (seconds)"), min_value=0.0, value=float(clip.get("start",0)), step=.5, key=f"vstart{i}")
        if clip["trim_out"] > clip["trim_in"]:
            clip["duration"] = clip["trim_out"]-clip["trim_in"]
            st.write(tr("مدت انتخابی", "Selected duration") + f": {clip['duration']:.2f} s")
        else:
            st.error(tr("پایان برش باید از شروع بزرگ‌تر باشد.", "Trim out must be greater than trim in."))
        left,right = st.columns(2)
        if left.button(tr("⬆️ جابه‌جایی به بالا", "⬆️ Move up"), key=f"up{i}"):
            move_clip(i,-1); st.rerun()
        if right.button(tr("⬇️ جابه‌جایی به پایین", "⬇️ Move down"), key=f"down{i}"):
            move_clip(i,1); st.rerun()
        if st.button(tr("حذف کلیپ", "Remove clip"),key=f"delete{i}"):
            st.session_state.timeline_video.pop(i); st.rerun()

st.subheader(tr("۳ — پیش‌نمایش رسانه", "3 — Media preview"))
if st.session_state.timeline_video:
    vi = st.selectbox(tr("پیش‌نمایش ویدئو", "Video preview"),range(len(st.session_state.timeline_video)),format_func=lambda n:st.session_state.timeline_video[n]["name"],key="preview_v")
    st.video(st.session_state.timeline_video[vi]["source"],start_time=int(st.session_state.timeline_video[vi].get("trim_in",0)))
if st.session_state.timeline_audio:
    ai = st.selectbox(tr("پیش‌نمایش صدا", "Audio preview"),range(len(st.session_state.timeline_audio)),format_func=lambda n:st.session_state.timeline_audio[n]["name"],key="preview_a")
    st.audio(st.session_state.timeline_audio[ai]["source"])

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
                inp=Path(td)/("input"+(Path(clip["name"]).suffix or ".mp4")); out=Path(td)/"trimmed.mp4"
                inp.write_bytes(clip["source"].getvalue())
                cmd=[ffmpeg,"-y","-ss",str(clip["trim_in"]),"-i",str(inp),"-t",str(clip["trim_out"]-clip["trim_in"]),"-c:v","libx264","-preset","ultrafast","-crf","23","-c:a","aac","-movflags","+faststart",str(out)]
                result=subprocess.run(cmd,capture_output=True,text=True,timeout=240)
                if result.returncode or not out.exists(): st.error(tr("برش ناموفق بود؛ احتمالاً کدک یا فرمت پشتیبانی نشده.", "Trim failed. The codec or format may be unsupported."))
                else:
                    data=out.read_bytes(); st.video(data)
                    st.download_button(tr("دانلود کلیپ برش‌خورده", "Download trimmed clip"),data=data,file_name=Path(clip["name"]).stem+"_trim.mp4",mime="video/mp4")
        except Exception as e: st.error(tr("خطا", "Error") + f": {e}")

st.subheader(tr("۵ — میکس چندلایه صدا", "5 — Multitrack audio mix"))
video_gain=st.slider(tr("صدای کلیپ‌های اصلی", "Original clip volume"),0.0,2.0,1.0,.1,key="video_gain")
audio_tracks=[]
for audio_idx, audio_item in enumerate(st.session_state.timeline_audio):
    with st.expander(f"A{audio_idx+1} · {audio_item['name']}", expanded=(audio_idx==0)):
        enabled=st.checkbox(tr("فعال‌سازی این لایه", "Enable this track"),value=audio_item.get("enabled",True),key=f"aud_enabled_{audio_idx}")
        audio_item["enabled"]=enabled
        track_cols=st.columns(3)
        gain=track_cols[0].slider(tr("بلندی صدا", "Track volume"),0.0,2.0,float(audio_item.get("gain",0.35)),0.05,key=f"aud_gain_{audio_idx}")
        start=track_cols[1].number_input(tr("شروع (ثانیه)", "Start (seconds)"),min_value=0.0,value=float(audio_item.get("start",0.0)),step=0.5,key=f"aud_start_{audio_idx}")
        end=track_cols[2].number_input(tr("پایان (ثانیه؛ صفر = انتهای ویدئو)", "End (seconds; 0 = video end)"),min_value=0.0,value=float(audio_item.get("end",0.0)),step=0.5,key=f"aud_end_{audio_idx}")
        fade_cols=st.columns(2)
        fade_in=fade_cols[0].number_input(tr("Fade In (ثانیه)", "Fade In (seconds)"),min_value=0.0,max_value=10.0,value=float(audio_item.get("fade_in",0.0)),step=0.1,key=f"aud_fi_{audio_idx}")
        fade_out=fade_cols[1].number_input(tr("Fade Out (ثانیه)", "Fade Out (seconds)"),min_value=0.0,max_value=10.0,value=float(audio_item.get("fade_out",0.0)),step=0.1,key=f"aud_fo_{audio_idx}")
        audio_item.update({"gain":gain,"start":start,"end":end,"fade_in":fade_in,"fade_out":fade_out})
        if enabled:
            audio_tracks.append({"index":audio_idx,"gain":gain,"start":start,"end":end,"fade_in":fade_in,"fade_out":fade_out})

st.subheader(tr("۶ — ترکیب کلیپ‌ها", "6 — Combine clips"))
st.caption(tr("خروجی 720p و 30fps است. فاصله‌های خالی به‌صورت تصویر سیاه و سکوت وارد خروجی می‌شوند؛ هم‌پوشانی کلیپ‌ها برای جلوگیری از خروجی اشتباه متوقف می‌شود.", "Output is 720p at 30 fps. Empty gaps render as black video with silence. Overlapping clips are blocked to prevent an incorrect export."))
transition_mode = st.selectbox(
    tr("انتقال بین صحنه‌ها", "Scene transition"),
    ["برش مستقیم", "محو شدن نرم (Crossfade)"],
    format_func=lambda value: ({"برش مستقیم": "Straight cut", "محو شدن نرم (Crossfade)": "Soft crossfade"}.get(value, value) if locale == "en" else value),
)
transition_seconds = st.slider(
    tr("مدت محوشدن (ثانیه)", "Crossfade duration (seconds)"),
    min_value=0.2, max_value=1.2, value=0.5, step=0.1,
    disabled=(transition_mode == "برش مستقیم"),
)

st.markdown("#### " + tr("لایه تصویری دوم (V2)", "Secondary visual layer (V2)"))
overlay_media = st.file_uploader(
    tr("فایل لایه دوم (تصویر یا ویدئو)", "Secondary layer file (image or video)"),
    type=["png", "jpg", "jpeg", "webp", "mp4", "mov", "mkv", "webm"],
    key="timeline_overlay_media",
)
overlay_cols = st.columns(3)
overlay_position = overlay_cols[0].selectbox(
    tr("جایگاه لایه", "Overlay position"),
    ["بالا راست", "بالا چپ", "مرکز", "پایین راست", "پایین چپ"],
    format_func=lambda value: ({"بالا راست": "Top right", "بالا چپ": "Top left", "مرکز": "Center", "پایین راست": "Bottom right", "پایین چپ": "Bottom left"}.get(value, value) if locale == "en" else value),
)
overlay_scale = overlay_cols[1].slider(tr("عرض لایه (%)", "Overlay width (%)"), 5, 60, 25, 1)
overlay_opacity = overlay_cols[2].slider(tr("شفافیت لایه (%)", "Overlay opacity (%)"), 10, 100, 100, 5)
overlay_fade = st.slider(tr("مدت محوشدن ورود و خروج (ثانیه)", "Overlay fade-in/out (seconds)"), 0.0, 1.0, 0.3, 0.1)
overlay_timing = st.columns(2)
overlay_start = overlay_timing[0].number_input(tr("شروع نمایش (ثانیه)", "Overlay start (seconds)"), min_value=0.0, value=0.0, step=0.5)
overlay_end = overlay_timing[1].number_input(tr("پایان نمایش (ثانیه)", "Overlay end (seconds)"), min_value=0.1, value=10.0, step=0.5)
st.caption(tr("می‌توانی لوگوی ثابت یا ویدئوی متحرک را به‌عنوان لایه دوم اضافه کنی. اندازه، شفافیت، جایگاه و بازه نمایش قابل تنظیم است؛ فایل‌های اصلی تغییر نمی‌کنند.", "Add a static logo or moving video as a second layer. Size, opacity, position and display timing are adjustable; source files remain unchanged."))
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
                    cmd=[ffmpeg,"-y","-f","lavfi","-i",f"color=c=black:s=1280x720:r=30:d={gap}",
                         "-f","lavfi","-i","anullsrc=channel_layout=stereo:sample_rate=44100",
                         "-t",gap,"-c:v","libx264","-preset","ultrafast","-crf","24",
                         "-pix_fmt","yuv420p","-c:a","aac","-b:a","128k","-ar","44100","-ac","2",
                         "-shortest","-movflags","+faststart",str(seg)]
                else:
                    c=st.session_state.timeline_video[item["clip_index"]]
                    length=float(item["duration"])
                    src=td/f"src_{i}{Path(c['name']).suffix or '.mp4'}"
                    src.write_bytes(c["source"].getvalue())
                    status.write(tr("پردازش کلیپ", "Processing clip") + f" {i+1}/{len(plan)}: {c['name']}")
                    probe=subprocess.run([ffmpeg,"-i",str(src)],capture_output=True,text=True,timeout=60)
                    has_audio="Audio:" in (probe.stderr or "")
                    cmd=[ffmpeg,"-y","-ss",str(item["trim_in"]),"-i",str(src)]
                    if not has_audio:
                        cmd += ["-f","lavfi","-i","anullsrc=channel_layout=stereo:sample_rate=44100"]
                    cmd += ["-t",str(length),"-map","0:v:0"]
                    cmd += (["-map","0:a:0?"] if has_audio else ["-map","1:a:0"])
                    cmd += ["-vf","scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2,fps=30","-c:v","libx264","-preset","ultrafast","-crf","24","-pix_fmt","yuv420p","-c:a","aac","-b:a","128k","-ar","44100","-ac","2","-shortest","-movflags","+faststart",str(seg)]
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
                    graph_parts.append(
                        f"[{last_video}][v{i}]xfade=transition=fade:"
                        f"duration={transition_plan['duration']:.3f}:offset={offset:.3f}[{next_video}]"
                    )
                    graph_parts.append(
                        f"[{last_audio}][a{i}]acrossfade=d={transition_plan['duration']:.3f}:"
                        f"c1=tri:c2=tri[{next_audio}]"
                    )
                    last_video, last_audio = next_video, next_audio
                rr=subprocess.run(
                    [ffmpeg,"-y",*xfade_inputs,"-filter_complex",";".join(graph_parts),
                     "-map",f"[{last_video}]","-map",f"[{last_audio}]",
                     "-c:v","libx264","-preset","ultrafast","-crf","24","-pix_fmt","yuv420p",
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
            if overlay_media is not None:
                if overlay_end <= overlay_start:
                    raise ValueError(tr("پایان نمایش لایه باید بعد از زمان شروع باشد.", "Overlay end time must be after its start time."))
                timeline_duration=float(transition_plan["total_duration"])
                if overlay_start >= timeline_duration:
                    raise ValueError(tr("زمان شروع لایه خارج از مدت ویدئو است.", "Overlay start is outside the video duration."))
                overlay_end=min(float(overlay_end),timeline_duration)
                overlay_duration=overlay_end-float(overlay_start)
                effective_overlay_fade=min(float(overlay_fade),overlay_duration/2)
                overlay_path=td/("overlay"+(Path(overlay_media.name).suffix or ".png"))
                overlay_path.write_bytes(overlay_media.getvalue())
                overlay_width=int(1280*overlay_scale/100)
                overlay_xy={
                    "بالا راست": ("W-w-32", "32"),
                    "بالا چپ": ("32", "32"),
                    "مرکز": ("(W-w)/2", "(H-h)/2"),
                    "پایین راست": ("W-w-32", "H-h-32"),
                    "پایین چپ": ("32", "H-h-32"),
                }[overlay_position]
                overlay_is_video=Path(overlay_media.name).suffix.lower() in {".mp4",".mov",".mkv",".webm"}
                overlay_input=(["-stream_loop","-1","-i",str(overlay_path)] if overlay_is_video else ["-loop","1","-framerate","30","-i",str(overlay_path)])
                overlay_filter=(
                    f"[1:v]setpts=PTS-STARTPTS,scale={overlay_width}:-1,"
                    f"format=rgba,fade=t=in:st=0:d={effective_overlay_fade:.3f}:alpha=1,"
                    f"fade=t=out:st={max(0,overlay_duration-effective_overlay_fade):.3f}:"
                    f"d={effective_overlay_fade:.3f}:alpha=1,"
                    f"colorchannelmixer=aa={overlay_opacity/100:.3f}[ov];"
                    f"[0:v][ov]overlay=x={overlay_xy[0]}:y={overlay_xy[1]}:"
                    f"eof_action=repeat:shortest=0:"
                    f"enable='between(t,{overlay_start:.3f},{overlay_end:.3f})'[v]"
                )
                layered=td/"ZENITH_layered.mp4"
                rr=subprocess.run(
                    [ffmpeg,"-y","-i",str(joined),*overlay_input,
                     "-filter_complex",overlay_filter,"-map","[v]","-map","0:a?",
                     "-t",f"{timeline_duration:.3f}",
                     "-c:v","libx264","-preset","ultrafast","-crf","24","-pix_fmt","yuv420p",
                     "-c:a","copy","-movflags","+faststart",str(layered)],
                    capture_output=True,text=True,timeout=600,
                )
                if rr.returncode or not layered.exists():
                    detail=(rr.stderr or "unknown")[-1600:]
                    raise RuntimeError(f"{tr('ساخت لایه تصویری ناموفق شد', 'Overlay render failed')}: {detail}")
                final=layered
            if audio_tracks:
                timeline_duration=float(transition_plan["total_duration"])
                from timeline import validate_audio_tracks
                validated_tracks=validate_audio_tracks(audio_tracks,timeline_duration)
                audio_inputs=[]
                filter_parts=[f"[0:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,asetpts=PTS-STARTPTS,volume={video_gain}[base]"]
                mix_labels=["base"]
                for track_no, track in enumerate(validated_tracks):
                    audio_item=st.session_state.timeline_audio[track["index"]]
                    audio_path=td/f"audio_track_{track_no}{Path(audio_item['name']).suffix or '.mp3'}"
                    audio_path.write_bytes(audio_item["source"].getvalue())
                    input_no=track_no+1
                    audio_inputs += ["-i",str(audio_path)]
                    label=f"track{track_no}"
                    track_end=track["end"] if track["end"] > 0 else timeline_duration
                    track_duration=track_end-track["start"]
                    fade_parts=[]
                    if track["fade_in"] > 0:
                        fade_parts.append(f"afade=t=in:st=0:d={min(track['fade_in'],track_duration):.3f}")
                    if track["fade_out"] > 0:
                        fade_parts.append(f"afade=t=out:st={max(0,track_duration-min(track['fade_out'],track_duration)):.3f}:d={min(track['fade_out'],track_duration):.3f}")
                    chain=(f"[{input_no}:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,"
                           f"asetpts=PTS-STARTPTS,atrim=duration={track_duration:.3f},"
                           f"volume={track['gain']},")
                    if fade_parts:
                        chain += ",".join(fade_parts)+","
                    chain += f"adelay={int(round(track['start']*1000))}:all=1,apad,atrim=duration={timeline_duration:.3f}[{label}]"
                    filter_parts.append(chain)
                    mix_labels.append(label)
                mix_inputs="".join(f"[{label}]" for label in mix_labels)
                filter_parts.append(f"{mix_inputs}amix=inputs={len(mix_labels)}:duration=longest:dropout_transition=0:normalize=0,alimiter=limit=0.95[aout]")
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
            data=final.read_bytes(); status.success(tr("رندر آماده شد.", "Render complete."))
            st.video(data); st.download_button(tr("دانلود ویدئوی نهایی", "Download final video"),data=data,file_name="ZENITH_combined.mp4",mime="video/mp4")
    except Exception as e: st.error(f"خطا در رندر: {e}")
elif st.session_state.timeline_video and len(st.session_state.timeline_video)<2:
    st.info(tr("برای رندر ترکیبی، حداقل دو کلیپ وارد کنید.", "Add at least two clips to render a combined video."))

st.subheader(tr("۷ — نمای گرافیکی تایم‌لاین", "7 — Timeline overview"))
ordered=sorted(st.session_state.timeline_video,key=lambda x:x.get("start",0))
if ordered:
    total=max((float(c.get("start",0))+float(c.get("duration",0)) for c in ordered),default=0)
    st.metric(tr("مدت تخمینی", "Estimated duration"),f"{total:.1f} s")
    for j,c in enumerate(ordered):
        start=max(0,float(c.get("start",0))); duration=max(.1,float(c.get("duration",0)))
        if total:
            left=min(100,start/total*100); width=max(1,min(100-left,duration/total*100))
            st.markdown(f'<div style="font-size:13px;margin-top:7px">{j+1} · {c["name"]} ({start:.1f}–{start+duration:.1f}s)</div><div style="background:rgba(120,120,120,.16);height:26px;border-radius:6px;position:relative;overflow:hidden"><div style="position:absolute;left:{left:.2f}%;width:{width:.2f}%;height:26px;background:#4c83c3;border-radius:6px;color:white;text-align:center;line-height:26px;font-size:12px;overflow:hidden">V1 · {duration:.1f}s</div></div>',unsafe_allow_html=True)
    if overlay_media is not None and total > 0:
        layer_left=min(100,max(0,overlay_start/total*100))
        layer_width=max(0,min(100-layer_left,(min(overlay_end,total)-overlay_start)/total*100))
        st.markdown(
            f'<div style="font-size:13px;margin-top:10px">V2 · {tr("لایه تصویری/ویدئویی", "Visual/video overlay")} ({overlay_start:.1f}–{min(overlay_end,total):.1f}s)</div>'
            f'<div style="background:rgba(120,120,120,.16);height:26px;border-radius:6px;position:relative;overflow:hidden">'
            f'<div style="position:absolute;left:{layer_left:.2f}%;width:{layer_width:.2f}%;height:26px;background:#b08b45;border-radius:6px;color:white;text-align:center;line-height:26px;font-size:12px">V2 · {overlay_opacity}%</div></div>',
            unsafe_allow_html=True,
        )
else:
    st.info(tr("ویدئو اضافه کنید تا تایم‌لاین نمایش داده شود.", "Add videos to display the timeline."))

st.caption(tr("امکانات موجود: افزودن چند ویدئو و صدا، میکس هم‌زمان چند لایه صوتی با زمان‌بندی و Fade مستقل، پیش‌نمایش، برش، جابه‌جایی کلیپ، نمای گرافیکی و خروجی MP4. فاصله‌های خالی به‌صورت سیاه رندر می‌شوند و هم‌پوشانی کلیپ‌ها پیش از رندر اعتبارسنجی می‌شود. لایه دوم تصویر/ویدئو با تنظیم شفافیت و زمان نمایش و انتقال Crossfade در دسترس است؛ امکانات بیشتر در توسعه بعدی اضافه می‌شوند.", "Available: multiple video/audio imports, simultaneous multitrack audio mixing with independent timing, volume and fades, preview, trimming, clip reordering, visual timeline and MP4 export. Gaps render as black video and overlaps are validated before rendering. A second image/video layer with opacity and timing controls, plus crossfade transitions, is available. More advanced tools are planned for later development."))
