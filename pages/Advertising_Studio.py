import re
import html
import requests
import subprocess
import tempfile
from pathlib import Path

import imageio_ffmpeg
from download_utils import DownloadTooLargeError, save_streaming_response, save_bounded_fileobj, safe_file_suffix, validate_output_file, validate_audio_input, validate_image_file, probe_media_duration, should_inline_preview, MAX_INLINE_VIDEO_PREVIEW_BYTES, MAX_INLINE_AUDIO_PREVIEW_BYTES
import streamlit as st
from studio_theme import apply_theme
from studio_i18n import setup_language, tr

st.set_page_config(page_title="Advertising Studio", page_icon="🎬", layout="wide")
locale = setup_language()
apply_theme(direction="rtl" if locale == "fa" else "ltr")
st.markdown("""
<style>
html, body, [class*="css"] { direction: ${DIRECTION}; text-align: ${ALIGN}; }
.block-container { max-width: 1150px; padding-top: 1.5rem; }
</style>
""".replace("${DIRECTION}", "rtl" if locale == "fa" else "ltr").replace("${ALIGN}", "right" if locale == "fa" else "left"), unsafe_allow_html=True)

st.title("🎬 ADVERTISING STUDIO")
st.caption(tr("استودیوی ساخت تیزر تبلیغاتی | Luxury • Cinematic • High Energy", "Commercial video studio | Luxury • Cinematic • High Energy"))
st.info(tr("این بخش مستقل است؛ فایل‌ها و پروژه‌های LUNAVERA و ZENITH را تغییر نمی‌دهد.", "This workspace is independent and does not modify LUNAVERA or ZENITH projects."))

MAX_AD_MEDIA_BYTES = 200 * 1024 * 1024
MAX_AD_TOTAL_BYTES = 800 * 1024 * 1024


st.markdown("### " + tr("۱. ویدئوهای تبلیغاتی", "1. Advertising videos"))
videos = st.file_uploader(
    tr("کلیپ‌ها را به ترتیب دلخواه انتخاب کن", "Select video clips in your preferred order"),
    type=["mp4", "mov", "mkv", "avi", "webm"],
    accept_multiple_files=True,
    key="ad_video_assets",
)
st.caption(tr("حداکثر ۱۲ کلیپ؛ هر فایل تا سقف ۲۰۰ مگابایت. از فوتیج‌هایی استفاده کن که مجوز استفاده تجاری‌شان را داری.", "Up to 12 clips; 200 MB per file. Use footage licensed for commercial use."))

st.markdown("### " + tr("۲. تصاویر تبلیغاتی", "2. Advertising images"))
photos = st.file_uploader(
    tr("عکس‌های محصول یا محیط را انتخاب کن", "Select product or environment photos"),
    type=["jpg", "jpeg", "png", "webp"],
    accept_multiple_files=True,
    key="ad_photo_assets",
)
st.caption(tr("می‌توانی عکس محصول را هم کنار ویدئوها اضافه کنی؛ تصاویر به صحنه‌های کوتاه با حرکت آرام دوربین تبدیل می‌شوند. مجموع عکس‌ها و کلیپ‌ها حداکثر ۱۲ فایل باشد.", "You can mix product photos with videos; photos become short scenes with gentle camera movement. Use up to 12 assets in total."))

c1, c2 = st.columns(2)
with c1:
    music = st.file_uploader(tr("موسیقی تبلیغاتی (اختیاری؛ موسیقی پیش‌فرض موجود است)", "Ad music (optional; default music available)"), type=["mp3", "wav", "m4a", "aac", "ogg"], key="ad_music")
with c2:
    narration = st.file_uploader(tr("گویندگی (اختیاری)", "Voice-over (optional)"), type=["mp3", "wav", "m4a", "aac", "ogg"], key="ad_voice")

st.markdown("### " + tr("۳. تنظیمات تدوین", "3. Editing settings"))
a, b, c, d = st.columns(4)
with a:
    duration = st.selectbox(tr("مدت خروجی", "Export duration"), [15, 30, 45, 60], index=0, format_func=lambda x: f"{x} {tr('ثانیه', 'seconds')}", key="ad_duration")
with b:
    orientation = st.selectbox(tr("قالب تصویر", "Aspect ratio"), ["عمودی 9:16 — اینستاگرام Reels", "افقی 16:9"], index=0, format_func=lambda x: ({"عمودی 9:16 — اینستاگرام Reels": "Vertical 9:16 — Instagram Reels", "افقی 16:9": "Horizontal 16:9"}.get(x, x) if locale == "en" else x), key="ad_orientation")
with c:
    style = st.selectbox(tr("حال‌وهوای رنگ", "Color mood"), ["لوکس مشکی و طلایی", "سینمایی طبیعی", "پرکنتراست و پرانرژی"], format_func=lambda x: ({"لوکس مشکی و طلایی": "Luxury black & gold", "سینمایی طبیعی": "Natural cinematic", "پرکنتراست و پرانرژی": "High-contrast & energetic"}.get(x, x) if locale == "en" else x), key="ad_color_style")
with d:
    quality = st.selectbox(tr("کیفیت خروجی", "Export quality"), ["1080p متعادل", "1080p با حجم کمتر"], index=0, format_func=lambda x: ({"1080p متعادل": "1080p Balanced", "1080p با حجم کمتر": "1080p Smaller file"}.get(x, x) if locale == "en" else x), key="ad_export_quality")

st.markdown("#### " + tr("۴. کارگردانی و جلوه‌های تصویری", "4. Direction & visual effects"))
e1, e2, e3 = st.columns(3)
with e1:
    edit_preset = st.selectbox(
        tr("سبک تدوین", "Editing style"),
        ["LUXURY — لوکس و شیک", "CINEMATIC — سینمایی", "DYNAMIC — پرانرژی"],
        index=0,
        format_func=lambda value: ({"LUXURY — لوکس و شیک": "LUXURY — Premium", "CINEMATIC — سینمایی": "CINEMATIC — Cinematic", "DYNAMIC — پرانرژی": "DYNAMIC — Energetic"}.get(value, value) if locale == "en" else value),
        key="ad_edit_preset",
    )
with e2:
    transition = st.selectbox(
        tr("اتصال صحنه‌ها", "Scene transition"),
        ["محو شدن نرم بین صحنه‌ها (Crossfade)", "برش حرفه‌ای", "محو شدن از سیاهی"],
        index=0,
        format_func=lambda value: ({"محو شدن نرم بین صحنه‌ها (Crossfade)": "Soft crossfade", "برش حرفه‌ای": "Professional cut", "محو شدن از سیاهی": "Fade from black"}.get(value, value) if locale == "en" else value),
        key="ad_transition",
    )
with e3:
    vfx_strength = st.slider(tr("شدت جلوه تصویری", "Visual effect strength"), 0, 100, 45, key="ad_vfx_strength")

st.markdown("#### " + tr("۵. موشن‌گرافیک متحرک", "5. Animated motion graphics"))
motion_graphics = st.checkbox(tr("افزودن موشن‌گرافیک تبلیغاتی", "Add advertising motion graphics"), value=True, key="ad_motion_graphics")
mg_title = st.text_input(tr("تیتر اصلی موشن‌گرافیک", "Main motion-graphic title"), value="DISCOVER THE DIFFERENCE", max_chars=48, key="ad_mg_title")
mg_subtitle = st.text_input(tr("زیرتیتر", "Subtitle"), value="DESIGNED FOR YOUR LIFESTYLE", max_chars=64, key="ad_mg_subtitle")
mg_cta = st.text_input(tr("متن دعوت به اقدام", "Call-to-action text"), value="LEARN MORE", max_chars=24, key="ad_mg_cta")
mg_style = st.selectbox(tr("جایگاه و سبک نمایش", "Layout and display style"), ["لوکس — پایین تصویر", "مدرن — مرکز تصویر", "مینیمال — گوشه پایین"], index=0, format_func=lambda value: ({"لوکس — پایین تصویر": "Luxury — Bottom", "مدرن — مرکز تصویر": "Modern — Center", "مینیمال — گوشه پایین": "Minimal — Lower corner"}.get(value, value) if locale == "en" else value), key="ad_mg_style")


with st.expander(tr("🎛️ کنترل‌های تکمیلی افکت حرفه‌ای", "🎛️ Advanced effect controls"), expanded=False):
    fx_mode = st.selectbox(tr("افکت ویژه", "Special effect"), ["بدون افکت اضافه", "Glow نرم", "فیلم قدیمی (Film)", "سیاه‌وسفید", "RGB Split ساده (Glitch رنگی)"], index=0, format_func=lambda value: ({"بدون افکت اضافه": "None", "Glow نرم": "Soft glow", "فیلم قدیمی (Film)": "Vintage film", "سیاه‌وسفید": "Black & white", "RGB Split ساده (Glitch رنگی)": "RGB split (glitch)"}.get(value, value) if locale == "en" else value), key="ad_fx_mode")
    glow_amount = st.slider(tr("شدت Glow", "Glow intensity"), 0, 100, 30, disabled=(fx_mode != "Glow نرم"), key="ad_glow_amount")
    grain_amount = st.slider(tr("میزان Grain", "Film grain amount"), 0, 100, 15, disabled=(fx_mode != "فیلم قدیمی (Film)"), key="ad_grain_amount")
    use_flash = st.checkbox(tr("افکت Flash کوتاه (روشنایی)", "Short flash effect (brightness)"), value=False, key="ad_use_flash")

if orientation.startswith("عمودی"):
    output_w, output_h = 1080, 1920
else:
    output_w, output_h = 1920, 1080

music_level = st.slider(tr("بلندی موسیقی", "Music volume"), 0, 100, 28, key="ad_music_level")
voice_level = st.slider(tr("بلندی گویندگی", "Voice-over volume"), 0, 150, 100, key="ad_voice_level")
if music:
    if should_inline_preview(music.size, MAX_INLINE_AUDIO_PREVIEW_BYTES):
        st.audio(music)
    else:
        st.caption(tr("پیش‌نمایش موسیقی بالای ۳۲ مگابایت برای حفظ حافظه غیرفعال است؛ فایل برای میکس استفاده می‌شود.",
                      "Inline preview is disabled for music over 32 MiB to conserve memory; the file will still be used in the mix."))
else:
    st.caption(tr("اگر موسیقی بارگذاری نکنی، برنامه موسیقی تبلیغاتی پیش‌فرض را از Wikimedia Commons دریافت می‌کند.", "If you do not upload music, the studio will try to fetch the default track from Wikimedia Commons."))
if narration:
    if should_inline_preview(narration.size, MAX_INLINE_AUDIO_PREVIEW_BYTES):
        st.audio(narration)
    else:
        st.caption(tr("پیش‌نمایش گویندگی بالای ۳۲ مگابایت غیرفعال است؛ فایل برای تدوین استفاده می‌شود.",
                      "Inline preview is disabled for voice-over files over 32 MiB; the file will still be used in editing."))

st.markdown("### 🧠 OFFLINE AD DIRECTOR — " + tr("کارگردان هوشمند آفلاین", "Offline creative director"))
st.caption(tr("بدون API Key، بدون ارسال فایل به اینترنت و بدون هزینه سرویس هوش مصنوعی. برنامه بر اساس نام فایل‌ها، نوع رسانه و تنظیمات تدوین، یک نقشه اجرایی پیشنهادی می‌سازد؛ این نسخه هنوز محتوای تصویری داخل کلیپ را مانند یک مدل بینایی درک نمی‌کند.", "No API key, no media uploads to external AI services and no AI service fees. The offline director builds an editing plan from filenames, media types and settings; it does not yet understand video content like a vision model."))

with st.expander("🎬 طراحی خودکار سناریو و برنامه تدوین", expanded=True):
    ai_brief = st.text_area(
        tr("شرح تبلیغ: محصول، مخاطب و هدف تبلیغ را بنویس", "Describe the product, audience and advertising goal"),
        placeholder=tr("مثلاً تبلیغ یک مبل مدرن برای خانواده‌ها؛ هدف افزایش فروش؛ حس لوکس، گرم و قابل اعتماد.", "Example: a modern sofa for families; increase sales; premium, warm and trustworthy tone."),
        height=90,
        key="offline_ad_brief",
    )
    if st.button(tr("✨ طراحی برنامه تدوین آفلاین", "✨ Build offline editing plan"), key="offline_ad_plan_btn", use_container_width=True):
        offline_assets = [(item, "ویدئو") for item in (videos or [])] + [(item, "عکس") for item in (photos or [])]
        if not ai_brief.strip():
            st.warning("لطفاً شرح کوتاهی از محصول و هدف تبلیغ بنویس.")
        elif not offline_assets:
            st.warning("ابتدا حداقل یک عکس یا کلیپ بارگذاری کن.")
        elif len(offline_assets) > 12:
            st.warning("مجموع عکس‌ها و کلیپ‌ها باید حداکثر ۱۲ فایل باشد.")
        else:
            def offline_asset_rank(asset):
                name = Path(asset.name).stem.lower()
                # Explicit story order: hero, detail, supporting composition, final brand frame.
                if any(word in name for word in ["intro", "opening", "start", "شروع", "معرفی"]):
                    return 0
                if any(word in name for word in ["hero", "product", "main", "محصول", "اصلی", "قهرمان"]):
                    return 0
                if any(word in name for word in ["detail", "close", "macro", "atomizer", "جزئیات", "نزدیک", "بافت"]):
                    return 1
                if any(word in name for word in ["triptych", "lifestyle", "people", "use", "استفاده", "خانواده", "محیط"]):
                    return 2
                if any(word in name for word in ["final", "ending", "end", "outro", "logo", "پایان", "لوگو", "برند"]):
                    return 3
                return 2

            ordered_assets = sorted(
                enumerate(offline_assets),
                key=lambda pair: (offline_asset_rank(pair[1][0]), pair[0]),
            )
            segment = duration / len(ordered_assets)
            brief_lower = ai_brief.lower()
            if any(word in brief_lower for word in ["لوکس", "premium", "luxury", "گران", "خاص"]):
                creative_direction = "شروع آرام و باابهت، نماهای تمیز و جزئیات محصول؛ پایان با نمایش برند و دعوت به اقدام."
            elif any(word in brief_lower for word in ["جوان", "انرژی", "ورزشی", "سریع", "هیجان", "dynamic"]):
                creative_direction = "شروع ضربه‌ای، برش‌های کوتاه و ریتم تند؛ پایان با یک نمای قهرمان واضح."
            else:
                creative_direction = "شروع با معرفی سریع، سپس نمایش کاربرد یا جزئیات و در پایان تأکید روشن بر مزیت محصول."

            st.success("برنامه تدوین آفلاین آماده شد.")
            st.markdown("#### " + tr("جهت خلاقه پیشنهادی", "Suggested creative direction"))
            st.write(creative_direction)
            st.markdown("#### " + tr("ترتیب پیشنهادی و تایم‌لاین", "Suggested order and timeline"))
            for position, (original_index, (asset, asset_type)) in enumerate(ordered_assets):
                t0 = position * segment
                t1 = (position + 1) * segment
                label = "نمای معرفی / شروع" if position == 0 else ("نمای پایانی / تأکید بر برند" if position == len(ordered_assets)-1 else "نمای محصول، کاربرد یا جزئیات")
                st.write(f"**{position+1:02d}. {asset.name}** — {asset_type} | {t0:.1f} تا {t1:.1f} ثانیه | {label}")
            st.markdown("#### " + tr("تنظیمات پیشنهادی تدوین", "Suggested editing settings"))
            st.write(f"- مدت کل: {duration} ثانیه؛ سهم زمانی هر فایل: حدود {segment:.1f} ثانیه.")
            st.write(f"- کادر: {orientation}؛ خروجی: {output_w}×{output_h} پیکسل.")
            st.write(f"- سبک فعلی انتخاب‌شده: {edit_preset}؛ حال‌وهوای رنگ: {style}؛ شدت جلوه: {vfx_strength} از ۱۰۰.")
            st.write(f"- اتصال صحنه‌ها: {transition}. برای تبلیغ پرانرژی، برش حرفه‌ای معمولاً مناسب‌تر است؛ برای محصول لوکس، محوشدن کوتاه را با احتیاط استفاده کن.")
            st.write(f"- موشن‌گرافیک: تیتر «{mg_title}»، زیرتیتر «{mg_subtitle}» و دعوت به اقدام «{mg_cta}».")
            st.write(f"- صدا: گویندگی روی موسیقی قرار بگیرد؛ سطح فعلی گویندگی {voice_level}% و موسیقی {music_level}% است.")
            st.markdown("#### " + tr("کنترل کیفیت پیش از خروجی", "Pre-export quality checklist"))
            st.write("- مطمئن شو مهم‌ترین نمای محصول در ثانیه‌های ابتدایی دیده می‌شود.")
            st.write("- نوشته‌ها از لبه امن تصویر فاصله داشته باشند و روی سوژه اصلی نیفتند.")
            st.write("- صدای گویندگی واضح‌تر از موسیقی باشد و ابتدا و انتهای صدا نرم محو شود.")
            st.write("- مجوز تجاری موسیقی و تصاویر/ویدئوها را بررسی کن.")
            st.info("این برنامه به‌صورت محلی و بر پایه اطلاعات فایل‌ها و انتخاب‌های تدوین ساخته شده است؛ نام فایل‌ها را هوشمندانه انتخاب کن (مثلاً intro، detail، product، ending) تا ترتیب پیشنهادی دقیق‌تر شود. برای تشخیص واقعی اشیا و اتفاقات داخل تصویر، بعداً به مدل بینایی محلی یا آنلاین نیاز است.")
            
st.caption("خروجی: MP4 / H.264 / 1080p / 24fps. قالب عمودی 9:16 برای نمایش تمام‌صفحه Reels یا افقی 16:9.")
st.caption("موسیقی پیش‌فرض: Soft Corporate — MusicLFiles | مجوز CC BY 4.0؛ در انتشار ویدئو نام سازنده و پیوند منبع را ذکر کن: https://commons.wikimedia.org/wiki/File:Soft_Corporate_by_MusicLFiles.ogg")

def run_ffmpeg(cmd, timeout=900):
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if p.returncode != 0:
        detail = (p.stderr or p.stdout or "خطای نامشخص FFmpeg")[-3500:]
        raise RuntimeError(detail)

def media_duration(ffmpeg, path):
    try:
        return probe_media_duration(ffmpeg, path, timeout=90)
    except ValueError as exc:
        raise ValueError(f"مدت فایل «{path.name}» قابل تشخیص نیست یا فایل ویدئویی معتبر نیست: {exc}") from exc

if st.button(tr("✨ ساخت تیزر تبلیغاتی", "✨ Render advertising video"), type="primary", use_container_width=True):
    assets_count = len(videos or []) + len(photos or [])
    if assets_count == 0:
        st.error("ابتدا حداقل یک کلیپ ویدئویی یا یک عکس انتخاب کن.")
        st.stop()
    if assets_count > 12:
        st.error("برای پایداری رندر، مجموع عکس‌ها و کلیپ‌ها حداکثر ۱۲ فایل باشد.")
        st.stop()
    uploaded_assets = list(videos or []) + list(photos or []) + [asset for asset in (music, narration) if asset is not None]
    oversized = [asset.name for asset in uploaded_assets if asset.size > MAX_AD_MEDIA_BYTES]
    total_upload_bytes = sum(asset.size for asset in uploaded_assets)
    if oversized:
        st.error(tr("هر فایل ورودی باید حداکثر ۲۰۰ مگابایت باشد: ", "Each input file must be 200 MiB or smaller: ") + ", ".join(oversized))
        st.stop()
    if total_upload_bytes > MAX_AD_TOTAL_BYTES:
        st.error(tr("حجم کل فایل‌های انتخاب‌شده نباید از ۸۰۰ مگابایت بیشتر شود.", "Combined uploaded media must not exceed 800 MiB."))
        st.stop()

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    progress = st.progress(0)
    status = st.empty()
    try:
        with tempfile.TemporaryDirectory() as td:
            work = Path(td)
            normalized = []
            music_path = work / "default_or_uploaded_music.ogg"
            music_ready = False
            if music:
                music_suffix = safe_file_suffix(music.name, {".mp3", ".wav", ".m4a", ".aac", ".ogg"}, ".mp3")
                music_path = work / ("uploaded_music" + music_suffix)
                save_bounded_fileobj(music, music_path, MAX_AD_MEDIA_BYTES)
                validate_audio_input(ffmpeg, music_path)
                music_ready = True
            else:
                status.write("تلاش برای دریافت موسیقی پیش‌فرض ...")
                # If the public host rate-limits downloads (HTTP 429), continue rendering
                # instead of failing the entire advertisement.
                audio_url = "https://upload.wikimedia.org/wikipedia/commons/5/5f/Soft_Corporate_by_MusicLFiles.ogg"
                try:
                    with requests.get(
                        audio_url,
                        headers={"User-Agent": "ZENITH-Advertising-Studio/1.0 (video editor)"},
                        stream=True,
                        timeout=(30, 120),
                    ) as audio_response:
                        audio_response.raise_for_status()
                        content_type = audio_response.headers.get("Content-Type", "").lower()
                        if not (content_type.startswith("audio/") or "application/ogg" in content_type):
                            raise RuntimeError("فایل موسیقی پیش‌فرض معتبر دریافت نشد.")
                        downloaded_audio_bytes = save_streaming_response(
                            audio_response, music_path, 100 * 1024 * 1024
                        )
                    validate_audio_input(ffmpeg, music_path)
                    if downloaded_audio_bytes < 100000:
                        music_path.unlink(missing_ok=True)
                        raise RuntimeError("فایل موسیقی پیش‌فرض معتبر دریافت نشد.")
                    music_ready = True
                except (requests.RequestException, RuntimeError, DownloadTooLargeError, ValueError) as audio_error:
                    music_path.unlink(missing_ok=True)
                    st.warning("موسیقی پیش‌فرض در دسترس نیست (احتمالاً محدودیت موقت سرور). رندر ادامه پیدا می‌کند؛ برای داشتن صدا، فایل موسیقی خودت را بارگذاری کن. جزئیات: " + str(audio_error)[:240])
            assets = [(item, "video") for item in (videos or [])] + [(item, "photo") for item in (photos or [])]

            # Match the actual render order to the Offline Ad Director's story order.
            def render_asset_rank(asset):
                name = Path(asset[0].name).stem.lower()
                if any(word in name for word in ["intro", "opening", "start", "شروع", "معرفی", "hero", "product", "main", "محصول", "اصلی"]):
                    return 0
                if any(word in name for word in ["detail", "close", "macro", "atomizer", "جزئیات", "نزدیک", "بافت"]):
                    return 1
                if any(word in name for word in ["triptych", "lifestyle", "people", "use", "استفاده", "خانواده", "محیط"]):
                    return 2
                if any(word in name for word in ["final", "ending", "end", "outro", "logo", "پایان", "لوگو", "برند"]):
                    return 3
                return 2

            assets = [item for _, item in sorted(enumerate(assets), key=lambda pair: (render_asset_rank(pair[1]), pair[0]))]
            crossfade_len = min(0.45, duration / (len(assets) * 5)) if transition.startswith("محو شدن نرم") and len(assets) > 1 else 0.0
            # Extend each shot to compensate for overlaps and preserve exact total duration.
            per_clip = (duration + crossfade_len * (len(assets) - 1)) / len(assets)

            for i, (uploaded, asset_type) in enumerate(assets):
                kind_label = "عکس" if asset_type == "photo" else "کلیپ"
                status.write(f"بررسی و آماده‌سازی {kind_label} {i+1} از {len(assets)} ...")
                allowed_suffixes = {".jpg", ".jpeg", ".png", ".webp"} if asset_type == "photo" else {".mp4", ".mov", ".mkv", ".avi", ".webm"}
                default_suffix = ".jpg" if asset_type == "photo" else ".mp4"
                suffix = safe_file_suffix(uploaded.name, allowed_suffixes, default_suffix)
                src = work / f"input_{i}{suffix}"
                dst = work / f"clip_{i:02d}.mp4"
                save_bounded_fileobj(uploaded, src, MAX_AD_MEDIA_BYTES)
                if asset_type == "photo":
                    image_width, image_height = validate_image_file(src)
                    status.caption(f"تصویر معتبر: {image_width}×{image_height} پیکسل")

                vf = f"scale={output_w}:{output_h}:force_original_aspect_ratio=increase,crop={output_w}:{output_h},setsar=1,fps=24,eq=contrast=1.06:saturation=1.10:brightness=0.005"
                strength = vfx_strength / 100.0
                if style == "لوکس مشکی و طلایی":
                    vf += ",curves=all='0/0 0.20/0.15 0.75/0.82 1/1'"
                elif style == "پرکنتراست و پرانرژی":
                    vf += ",eq=contrast=1.12:saturation=1.18"

                # Practical FFmpeg finishing effects: vignette, sharpening and restrained grade.
                if edit_preset.startswith("LUXURY"):
                    vf += f",vignette=PI/{5.0 - 1.2 * strength},eq=contrast={1.04 + 0.10 * strength:.3f}:saturation={1.02 + 0.12 * strength:.3f}"
                    if vfx_strength >= 20:
                        vf += f",unsharp=5:5:{0.25 + 0.45 * strength:.2f}:5:5:0"
                elif edit_preset.startswith("CINEMATIC"):
                    vf += f",vignette=PI/{4.5 - 1.0 * strength},eq=contrast={1.06 + 0.12 * strength:.3f}:saturation={0.94 + 0.08 * strength:.3f},unsharp=5:5:{0.20 + 0.35 * strength:.2f}:5:5:0"
                else:
                    vf += f",eq=contrast={1.10 + 0.16 * strength:.3f}:saturation={1.12 + 0.20 * strength:.3f},unsharp=5:5:{0.35 + 0.55 * strength:.2f}:5:5:0"


                # Extra selectable finishing effects implemented with FFmpeg filters.
                if fx_mode == "Glow نرم":
                    vf += f",gblur=sigma={1.0 + glow_amount/35:.2f},eq=brightness={glow_amount/500:.3f}"
                elif fx_mode == "فیلم قدیمی (Film)":
                    vf += f",noise=alls={grain_amount}:allf=t,eq=saturation=0.92"
                elif fx_mode == "سیاه‌وسفید":
                    vf += ",hue=s=0,eq=contrast=1.08"
                elif fx_mode == "RGB Split ساده (Glitch رنگی)":
                    vf += ",chromashift=cbh=3:cbv=0:crh=-3:crv=0"
                if use_flash:
                    vf += ",eq=brightness=0.10"

                if asset_type == "video":
                    # Loop short source clips to fill their assigned segment instead of
                    # rejecting them. This avoids forcing users to find/download longer footage.
                    vf += f",trim=duration={per_clip:.3f},setpts=PTS-STARTPTS"
                    input_args = ["-stream_loop", "-1", "-i", str(src), "-t", f"{per_clip:.3f}"]
                else:
                    frames = max(1, round(per_clip * 24))
                    # Restrained Ken Burns movement with a different camera path per still.
                    if i % 4 == 0:
                        zoom_expr = "min(zoom+0.00075,1.105)"
                        x_expr = "iw/2-(iw/zoom/2)"
                        y_expr = "ih/2-(ih/zoom/2)"
                    elif i % 4 == 1:
                        zoom_expr = "if(eq(on,0),1.105,max(zoom-0.00075,1.0))"
                        x_expr = "iw/2-(iw/zoom/2)"
                        y_expr = "ih/2-(ih/zoom/2)"
                    elif i % 4 == 2:
                        zoom_expr = "min(zoom+0.00055,1.075)"
                        x_expr = "(iw-iw/zoom)*(0.15+0.70*on/" + str(frames) + ")"
                        y_expr = "ih/2-(ih/zoom/2)"
                    else:
                        zoom_expr = "min(zoom+0.00055,1.075)"
                        x_expr = "(iw-iw/zoom)*(0.85-0.70*on/" + str(frames) + ")"
                        y_expr = "ih/2-(ih/zoom/2)"
                    vf += f",zoompan=z='{zoom_expr}':d=1:x='{x_expr}':y='{y_expr}':s={output_w}x{output_h}:fps=24,trim=duration={per_clip:.3f},setpts=PTS-STARTPTS"
                    input_args = ["-loop", "1", "-framerate", "24", "-i", str(src), "-t", f"{per_clip:.3f}"]

                # Optional dip-to-black transition on every shot; clean cuts remain the default.
                if transition == "محو شدن از سیاهی":
                    fade_len = min(0.35, per_clip / 4)
                    vf += f",fade=t=in:st=0:d={fade_len:.3f},fade=t=out:st={max(0, per_clip-fade_len):.3f}:d={fade_len:.3f}"
                vf += ",format=yuv420p"

                run_ffmpeg([
                    ffmpeg, "-y", *input_args, "-vf", vf,
                    "-an", "-c:v", "libx264", "-preset", "veryfast",
                    "-crf", "23" if quality == "1080p متعادل" else "26",
                    "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(dst)
                ])
                normalized.append(dst)
                progress.progress(int((i + 1) / (len(assets) + 2) * 65))

            status.write("اتصال سکانس‌ها و آماده‌سازی صدا ...")
            concat = work / "concat.txt"
            with concat.open("w", encoding="utf-8", newline="\n") as f:
                for p in normalized:
                    safe_path = p.as_posix().replace("'", "'\\''")
                    f.write(f"file '{safe_path}'\n")

            joined = work / "joined.mp4"
            if crossfade_len > 0 and len(normalized) > 1:
                # True scene-to-scene dissolves, rather than fading each shot to black.
                xfade_inputs = []
                for clip in normalized:
                    xfade_inputs += ["-i", str(clip)]
                graph_parts = []
                previous = "[0:v]"
                current_offset = per_clip - crossfade_len
                for idx in range(1, len(normalized)):
                    out_label = f"[xf{idx}]"
                    graph_parts.append(
                        f"{previous}[{idx}:v]xfade=transition=fade:duration={crossfade_len:.3f}:"
                        f"offset={current_offset:.3f}{out_label}"
                    )
                    previous = out_label
                    current_offset += per_clip - crossfade_len
                run_ffmpeg([
                    ffmpeg, "-y", *xfade_inputs, "-filter_complex", ";".join(graph_parts),
                    "-map", previous, "-an", "-c:v", "libx264", "-preset", "veryfast",
                    "-crf", "23" if quality == "1080p متعادل" else "26",
                    "-pix_fmt", "yuv420p", "-r", "24", "-movflags", "+faststart", str(joined)
                ])
            else:
                run_ffmpeg([ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(concat),
                            "-c", "copy", str(joined)])
            progress.progress(72)

            final = work / "ADVERTISING_SHOWREEL.mp4"
            cmd = [ffmpeg, "-y", "-i", str(joined)]
            if narration:
                voice_suffix = safe_file_suffix(narration.name, {".mp3", ".wav", ".m4a", ".aac", ".ogg"}, ".mp3")
                vp = work / ("voice" + voice_suffix)
                save_bounded_fileobj(narration, vp, MAX_AD_MEDIA_BYTES)
                validate_audio_input(ffmpeg, vp)
                cmd += ["-i", str(vp)]
            music_input_index = None
            if music_ready:
                cmd += ["-stream_loop", "-1", "-i", str(music_path)]
                music_input_index = 2 if narration else 1

            video_filters = [f"fade=t=in:st=0:d=0.7", f"fade=t=out:st={max(0, duration-0.8):.3f}:d=0.8"]
            # Simple overlays using pixel coordinates calculated in Python, avoiding FFmpeg commas.
            if motion_graphics and (mg_title.strip() or mg_subtitle.strip() or mg_cta.strip()):
                font_candidates = [
                    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                    "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
                    "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
                ]
                font_file = next((p for p in font_candidates if Path(p).exists()), None)
                if font_file:
                    title_file = work / "mg_title.txt"
                    subtitle_file = work / "mg_subtitle.txt"
                    cta_file = work / "mg_cta.txt"
                    title_file.write_text(mg_title.strip(), encoding="utf-8")
                    subtitle_file.write_text(mg_subtitle.strip(), encoding="utf-8")
                    cta_file.write_text(mg_cta.strip(), encoding="utf-8")
                    font_arg = font_file.replace("\\", "/").replace(":", "\\:")
                    common = f":fontfile='{font_arg}':expansion=none"
                    if mg_style.startswith("لوکس"):
                        title_y, subtitle_y, cta_y = int(output_h*0.70), int(output_h*0.76), int(output_h*0.84)
                        title_x = "(w-text_w)/2"
                    elif mg_style.startswith("مدرن"):
                        title_y, subtitle_y, cta_y = int(output_h*0.42), int(output_h*0.49), int(output_h*0.58)
                        title_x = "(w-text_w)/2"
                    else:
                        title_y, subtitle_y, cta_y = int(output_h*0.78), int(output_h*0.84), int(output_h*0.91)
                        title_x = "w*0.09"
                    # Editorial title card: controlled opening window; CTA reserved for the final beat.
                    # Keep overlays away from the product for most of the film.
                    title_enable = "gte(t,0.65)*lt(t,4.8)"
                    cta_enable = f"gte(t,{max(0, duration-3.0):.3f})"
                    if mg_title.strip():
                        title_motion_y = f"{title_y}+30*(1-min(max((t-0.65)/0.65,0),1))"
                        video_filters.append(
                            f"drawtext=textfile='{title_file.as_posix()}':x={title_x}:y='{title_motion_y}':"
                            f"fontsize=52:fontcolor=white:borderw=2:bordercolor=black@0.30:"
                            f"shadowcolor=black@0.65:shadowx=2:shadowy=3:enable='{title_enable}'{common}"
                        )
                    if mg_subtitle.strip():
                        subtitle_motion_y = f"{subtitle_y}+20*(1-min(max((t-0.85)/0.7,0),1))"
                        video_filters.append(
                            f"drawtext=textfile='{subtitle_file.as_posix()}':x=(w-text_w)/2:y='{subtitle_motion_y}':"
                            f"fontsize=28:fontcolor=0xE8D8B8:shadowcolor=black@0.65:shadowx=1:shadowy=2:"
                            f"enable='gte(t,0.85)*lt(t,4.8)'{common}"
                        )
                    line_y = int(output_h*0.68)
                    line_x = int(output_w*0.24)
                    line_width = int(output_w*0.52)
                    video_filters.append(
                        f"drawbox=x={line_x}:y={line_y}:w={line_width}:h=3:color=0xD6B46A@0.95:t=fill:"
                        f"enable='{title_enable}'"
                    )
                    if mg_cta.strip():
                        cta_width = int(output_w*0.44)
                        cta_x = int((output_w-cta_width)/2)
                        video_filters.append(
                            f"drawbox=x={cta_x}:y={cta_y}:w={cta_width}:h=48:"
                            f"color=0xD6B46A@0.94:t=fill:enable='{cta_enable}'"
                        )
                        cta_motion_y = f"{cta_y+12}+18*(1-min(max((t-{max(0, duration-3.0):.3f})/0.55,0),1))"
                        video_filters.append(
                            f"drawtext=textfile='{cta_file.as_posix()}':x=(w-text_w)/2:y='{cta_motion_y}':"
                            f"fontsize=24:fontcolor=black:shadowcolor=0xD6B46A@0.35:shadowx=0:shadowy=0:"
                            f"enable='{cta_enable}'{common}"
                        )
                else:
                    st.warning("فونت مناسب برای موشن‌گرافیک پیدا نشد؛ تیزر بدون نوشته ساخته می‌شود.")
            cmd += ["-vf", ",".join(video_filters), "-map", "0:v:0"]

            audio_fade = f"afade=t=in:st=0:d=0.35,afade=t=out:st={max(0, duration-0.8):.3f}:d=0.8"
            if narration and music_ready:
                graph = (
                    f"[1:a]volume={voice_level/100:.2f}[v];"
                    f"[{music_input_index}:a]volume={music_level/100:.2f}[m];"
                    f"[v][m]amix=inputs=2:duration=longest:dropout_transition=2,"
                    f"atrim=duration={duration},{audio_fade}[a]"
                )
                cmd += ["-filter_complex", graph, "-map", "[a]", "-c:a", "aac", "-b:a", "160k"]
            elif narration:
                cmd += ["-map", "1:a:0", "-af",
                        f"aresample=48000,apad,atrim=duration={duration},volume={voice_level/100:.2f},{audio_fade}",
                        "-c:a", "aac", "-b:a", "160k"]
            elif music_ready:
                cmd += ["-map", f"{music_input_index}:a:0", "-af",
                        f"aresample=48000,apad,atrim=duration={duration},volume={music_level/100:.2f},lowpass=f=15000,alimiter=limit=0.92,{audio_fade}",
                        "-c:a", "aac", "-b:a", "160k"]
            else:
                st.warning("تیزر بدون صدا رندر می‌شود؛ برای خروجی صوتی، موسیقی یا گویندگی بارگذاری کن.")

            cmd += ["-t", str(duration), "-c:v", "libx264", "-preset", "veryfast",
                    "-crf", "23" if quality == "1080p متعادل" else "26",
                    "-pix_fmt", "yuv420p"]
            cmd += ["-movflags", "+faststart", str(final)]

            status.write("رندر نهایی تیزر در حال انجام است ...")
            run_ffmpeg(cmd, timeout=1200)
            output_size = validate_output_file(final, ffmpeg=ffmpeg)
            progress.progress(100)
            status.success(f"تیزر آماده شد. حجم فایل: {output_size/(1024*1024):.1f} مگابایت")
            st.video(str(final))
            with final.open("rb") as download_file:
                st.download_button("⬇️ دریافت تیزر تبلیغاتی", data=download_file,
                                   file_name="ADVERTISING_SHOWREEL.mp4", mime="video/mp4",
                                   use_container_width=True)
    except subprocess.TimeoutExpired:
        st.error("زمان رندر تمام شد. تعداد یا مدت کلیپ‌ها را کمتر کن.")
    except Exception as e:
        st.error("ساخت تیزر کامل نشد.")
        st.code(str(e)[-3500:])

st.divider()
st.caption("نکته: موشن‌گرافیک این نسخه از قالب‌های متحرک آماده (تیتر، زیرتیتر، خط گرافیکی و دکمه دعوت به اقدام) ساخته می‌شود؛ این قابلیت تولید مولدِ هوش مصنوعی یا موشن‌گرافیک سه‌بعدی نیست. برای تولید AI واقعی باید بعداً سرویس و API جداگانه متصل شود. موسیقی پیش‌فرض Wikimedia در صورت محدودیت سرور ممکن است در دسترس نباشد.")
