"""Baseline integrity checks for the ZENITH Video Studio Streamlit project."""
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
def read(path):
    return (ROOT / path).read_text(encoding="utf-8")
def test_main_app_and_pages_exist():
    assert (ROOT / "app.py").is_file()
    for page in ("Auto_Studio.py", "Documentary_Editor.py", "Advertising_Studio.py", "Timeline_Editor.py"):
        assert (ROOT / "pages" / page).is_file()
def test_manual_approval_workflow_is_present():
    app = read("app.py").lower()
    assert "approve" in app or "تایید" in app or "تأیید" in app
    assert "stage" in app or "مرحله" in app
def test_channel_specific_pages_remain_separate():
    sleep_page = read("pages/Auto_Studio.py")
    documentary_page = read("pages/Documentary_Editor.py")
    advertising_page = read("pages/Advertising_Studio.py")
    assert "LUNAVERA" in sleep_page or "sleep" in sleep_page.lower()
    assert "Documentary" in documentary_page or "documentary" in documentary_page.lower()
    assert "Advertising" in advertising_page or "advertising" in advertising_page.lower()
def test_secrets_not_committed_as_environment_values():
    example = read(".env.example")
    assert "YOUR_API_KEY" not in example
    assert "LLM_API_KEY=" in example


def test_streamlit_page_configuration_precedes_theme():
    auto = read("pages/Auto_Studio.py")
    assert "st.set_page_config" in auto
    assert auto.index("st.set_page_config") < auto.index("apply_theme(")


def test_dashboard_handles_project_name_and_collision():
    app = read("app.py")
    assert r'r"[^\w\-]+"' in app
    assert "while project_path(pid).exists()" in app



def test_all_studio_pages_use_shared_bilingual_controls():
    assert (ROOT / "studio_i18n.py").is_file()
    for page in ("Auto_Studio.py", "Documentary_Editor.py", "Advertising_Studio.py", "Timeline_Editor.py"):
        source = read(f"pages/{page}")
        assert "setup_language" in source
        assert "apply_theme(direction=" in source

def test_gitignore_protects_local_secrets_and_user_project_data():
    rules = read(".gitignore")
    assert ".streamlit/secrets.toml" in rules
    assert ".env" in rules
    assert "projects/*.json" in rules
    assert ".venv/" in rules
    assert "outputs/" in rules
    assert "!.env.example" in rules


def test_readme_explains_local_project_backup_limitation():
    guide = read("README_FA.md")
    assert "پشتیبان‌گیری پروژه‌ها" in guide
    assert "دانلود JSON" in guide
    assert "Streamlit Cloud" in guide


def test_dashboard_handles_project_storage_errors_in_both_languages():
    from pathlib import Path

    app = Path("app.py").read_text(encoding="utf-8")
    assert '"save_error":"ذخیره پروژه انجام نشد' in app
    assert '"save_error":"Project could not be saved' in app
    assert "except (OSError, ValueError) as error:" in app
    assert "if save_project(obj):" in app


def test_readme_documents_current_media_and_project_limits():
    from pathlib import Path

    readme = Path("README_FA.md").read_text(encoding="utf-8")
    assert "۵ مگابایت" in readme
    assert "۸۰۰ مگابایت" in readme
    assert "۱ گیگابایت" in readme
    assert "۱۰ مگابایت" in readme



def test_timeline_editor_reports_render_and_trim_timeouts_clearly():
    source = read("pages/Timeline_Editor.py")
    assert 'except subprocess.TimeoutExpired:' in source
    assert "Clip trimming timed out" in source
    assert "Rendering or processing timed out" in source
    assert "temporary files are cleaned up automatically" in source


def test_lunavera_auto_studio_reports_render_timeouts_clearly():
    source = read("pages/Auto_Studio.py")
    assert "except subprocess.TimeoutExpired:" in source
    assert "Video generation timed out" in source
    assert "Temporary files are cleaned up" in source


def test_render_pages_use_scoped_temp_storage_and_handle_timeouts():
    for page in ("Auto_Studio.py", "Documentary_Editor.py", "Advertising_Studio.py", "Timeline_Editor.py"):
        source = read(f"pages/{page}")
        assert "with tempfile.TemporaryDirectory()" in source, page
        assert "except subprocess.TimeoutExpired" in source, page
        assert "subprocess.Popen(" not in source, page



def test_readme_discloses_timeline_project_persistence_boundary():
    guide = read("README_FA.md")
    assert "فایل JSON داشبورد فقط فراداده" in guide
    assert "تایم‌لاین فعلی یک فضای کاریِ نشست‌محور" in guide
    assert "Undo/Redo" in guide



def test_project_note_widgets_are_namespaced_by_project_id():
    source = read("app.py")
    assert 'key=f"note_{obj[\'id\']}_{key}"' in source


def test_timeline_audio_widget_state_uses_stable_asset_ids():
    source = read("pages/Timeline_Editor.py")
    assert 'key=f"aud_gain_{audio_item[\'asset_id\']}"' in source
    assert 'key=f"aud_start_{audio_item[\'asset_id\']}"' in source
    assert 'st.session_state[f"aud_{suffix}_{item[\'asset_id\']}"]' in source
    assert 'key=f"aud_gain_{audio_idx}"' not in source
    assert 'key=f"aud_start_{audio_idx}"' not in source



def test_timeline_visual_widget_state_uses_stable_asset_ids():
    source = read("pages/Timeline_Editor.py")
    assert 'key=f"visual_position_{visual_id}"' in source
    assert 'key=f"visual_start_{visual_id}"' in source
    assert '"visual_id":visual_id,"upload_id":upload_id' in source
    assert 'key=f"visual_position_{visual_idx}"' not in source



def test_project_stage_action_buttons_are_namespaced_by_project_id():
    source = read("app.py")
    assert "save_{obj['id']}_{key}" in source
    assert "approve_{obj['id']}_{key}" in source
    assert "unapprove_{obj['id']}_{key}" in source



def test_lunavera_music_uploader_has_an_explicit_channel_scoped_key():
    source = read("pages/Auto_Studio.py")
    assert 'key="lunavera_music_upload"' in source



def test_timeline_export_uses_stream_aware_audio_detection():
    source = read("pages/Timeline_Editor.py")
    assert 'has_audio=ffmpeg_has_audio_stream((probe.stderr or "") + "\\n" + (probe.stdout or ""))' in source
    assert "has_base_audio = ffmpeg_has_audio_stream(probe_text)" in source
    assert 'has_audio="Audio:" in (probe.stderr or "")' not in source


def test_timeline_editor_discloses_session_only_project_persistence():
    source = read("pages/Timeline_Editor.py")
    assert "این تایم‌لاین فعلاً فقط در نشست فعلی نگهداری می‌شود" in source
    assert "this timeline is currently session-based" in source


def test_timeline_video_probe_errors_reject_import_but_unknown_duration_keeps_placeholder():
    source = read("pages/Timeline_Editor.py")
    assert "except Exception as exc:" in source
    assert "Could not validate video file {f.name}; it was not added: {exc}" in source
    assert "except Exception:\n            source_duration = None" not in source
    assert "initial_duration = source_duration or 5.0" in source


def test_timeline_import_deduplicates_by_upload_identity_not_filename():
    source = read("pages/Timeline_Editor.py")
    assert "existing_media_uploads = {" in source
    assert "st.session_state.timeline_video + st.session_state.timeline_audio + st.session_state.timeline_visual" in source
    assert "uploaded_file_identity(f) not in existing_media_uploads" in source
    assert '"clip_id": uuid.uuid4().hex, "upload_id": uploaded_file_identity(f)' in source
    assert '"asset_id": uuid.uuid4().hex, "upload_id": uploaded_file_identity(f)' in source



def test_timeline_visual_layers_match_previous_settings_by_upload_identity():
    source = read("pages/Timeline_Editor.py")
    assert 'visual_item.setdefault("upload_id", uploaded_file_identity(source)' in source
    assert 'upload_id = uploaded_file_identity(visual_file)' in source
    assert 'item.get("upload_id") == upload_id' in source
    assert 'candidate.get("name") == visual_file.name' not in source


def test_dashboard_creation_and_project_selection_widgets_have_stable_keys():
    source = read("app.py")
    for key in (
        "dashboard_selected_project",
        "dashboard_new_project_title",
        "dashboard_new_project_type",
        "dashboard_new_project_brand",
        "dashboard_new_project_language",
        "dashboard_new_project_topic",
    ):
        assert f'key="{key}"' in source
    assert 'with st.form("new_project", clear_on_submit=False):' in source


def test_documentary_pexels_downloads_share_combined_budget_with_uploaded_audio():
    source = read("pages/Documentary_Editor.py")
    assert "pexels_downloaded_bytes = total_upload_bytes" in source
    assert "MAX_DOC_TOTAL_UPLOAD_BYTES - pexels_downloaded_bytes" in source
    assert "مجموع فایل‌های ورودی و فوتیج‌های دریافتی" in source


def test_documentary_editor_widgets_have_stable_keys():
    source = read("pages/Documentary_Editor.py")
    for key in (
        "documentary_footage_mode",
        "documentary_pexels_api_key",
        "documentary_narration_volume",
        "documentary_music_volume",
        "documentary_render_60s",
    ):
        assert f'key="{key}"' in source


def test_audio_inputs_are_validated_in_lunavera_and_advertising_studios():
    auto = read("pages/Auto_Studio.py")
    advertising = read("pages/Advertising_Studio.py")
    assert "validate_audio_input(ffmpeg, music_path)" in auto
    assert advertising.count("validate_audio_input(ffmpeg,") >= 3


def test_advertising_editor_controls_have_stable_keys():
    source = read("pages/Advertising_Studio.py")
    for key in (
        "ad_duration", "ad_orientation", "ad_color_style", "ad_export_quality",
        "ad_edit_preset", "ad_transition", "ad_vfx_strength", "ad_motion_graphics",
        "ad_mg_title", "ad_mg_subtitle", "ad_mg_cta", "ad_mg_style", "ad_fx_mode",
        "ad_glow_amount", "ad_grain_amount", "ad_use_flash", "ad_music_level", "ad_voice_level",
    ):
        assert f'key="{key}"' in source


def test_lunavera_downloader_removes_partial_files_before_retry_or_failure():
    source = read("pages/Auto_Studio.py")
    assert "path.unlink(missing_ok=True)\n            last_error = e" in source
    assert "except Exception:\n            # Also remove partial files" in source
    assert "if total == 0:\n                    path.unlink(missing_ok=True)" in source


def test_timeline_prunes_widget_state_for_removed_video_clips():
    source = read("pages/Timeline_Editor.py")
    assert "prune_clip_widget_state(" in source
    assert '[item["clip_id"] for item in st.session_state.timeline_video]' in source
    assert source.index("prune_clip_widget_state(") < source.index("def move_clip(")
