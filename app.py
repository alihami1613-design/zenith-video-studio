import json
import re
from datetime import datetime
from pathlib import Path

from project_storage import load_projects as load_project_files, save_project as save_project_file, project_path as get_project_path

import streamlit as st
from workflow import approve_stage, revoke_stage, stage_is_unlocked, completion_count

APP_DIR = Path(__file__).parent
DATA_DIR = APP_DIR / "projects"
DATA_DIR.mkdir(exist_ok=True)
st.set_page_config(page_title="ZENITH Video Studio", page_icon="🎬", layout="wide")

LANGS = {
 "fa": {
  "title":"ZENITH VIDEO STUDIO","subtitle":"استودیوی حرفه‌ای تولید و تدوین ویدئو",
  "lang":"زبان محیط / Interface language","projects":"پروژه‌ها","new":"پروژه جدید",
  "create":"ساخت پروژه جدید","title_field":"عنوان پروژه","type":"نوع محتوا",
  "long":"مستند بلند","short":"ویدئوی کوتاه","brand":"کانال / برند",
  "other":"سایر","output_lang":"زبان خروجی","topic":"موضوع یا ایده اولیه",
  "create_btn":"ایجاد پروژه","missing":"عنوان و موضوع پروژه را وارد کن.",
  "created":"پروژه ساخته شد.","save_error":"ذخیره پروژه انجام نشد؛ متن را کوتاه‌تر کن یا فضای ذخیره‌سازی را بررسی کن.","project":"پروژه","content":"نوع محتوا",
  "channel":"برند","language":"زبان","workflow":"گردش کار تولید",
  "topic_header":"موضوع پروژه","approval_notice":"هر مرحله باید به‌صورت دستی بررسی و تأیید شود. مراحل بعدی تا تأیید مراحل قبلی قفل هستند.",
  "status":"وضعیت","pending":"در انتظار بررسی","approved":"تأیید شد",
  "review":"نیازمند بازبینی","notes":"خروجی، متن یا یادداشت این مرحله",
  "save":"ذخیره یادداشت","saved":"ذخیره شد.","approve":"تأیید مرحله",
  "revoke":"لغو تأیید","locked":"این مرحله قفل است؛ ابتدا مراحل قبلی را تأیید کنید.",
  "progress":"پیشرفت تأیید مراحل","download":"دانلود پرونده پروژه (JSON)",
  "backup_notice":"برای پشتیبان‌گیری، پروندهٔ JSON را دانلود و خارج از برنامه نگه دار؛ در نسخهٔ آنلاین، فایل‌های محلی ممکن است پس از راه‌اندازی مجدد یا انتشار دوباره باقی نمانند.",
  "footer":"ZENITH VIDEO STUDIO • فضای کاری مستقل • تأیید انسانی",
  "stages":["۱. ایده و زاویه روایت","۲. تحقیق و منابع","۳. متن گویندگی","۴. سناریوی تصویری و پرامپت‌ها","۵. تصاویر، ویدئوها و صدا","۶. تدوین و صداگذاری","۷. بازبینی و خروجی نهایی"],
  "types":["مستند بلند","ویدئوی کوتاه"],"languages":["English","فارسی","دو زبانه"],
  "brands":["ZENITH BEYOND","ARTNOVA","سایر"],"choose":"انتخاب پروژه"
 },
 "en":{
  "title":"ZENITH VIDEO STUDIO","subtitle":"Professional video production workspace",
  "lang":"Interface language","projects":"Projects","new":"New project",
  "create":"Create a project","title_field":"Project title","type":"Content type",
  "long":"Long documentary","short":"Short video","brand":"Channel / brand",
  "other":"Other","output_lang":"Output language","topic":"Topic or initial idea",
  "create_btn":"Create project","missing":"Please enter a title and topic.",
  "created":"Project created.","save_error":"Project could not be saved; shorten the text or check available storage.","project":"Project","content":"Content type",
  "channel":"Brand","language":"Language","workflow":"Production workflow",
  "topic_header":"Project topic","approval_notice":"Each stage requires your manual review and approval. Later stages stay locked until previous stages are approved.",
  "status":"Status","pending":"Pending review","approved":"Approved",
  "review":"Needs review","notes":"Stage output, text or notes",
  "save":"Save notes","saved":"Saved.","approve":"Approve stage",
  "revoke":"Revoke approval","locked":"This stage is locked. Approve the previous stages first.",
  "progress":"Stage approval progress","download":"Download project file (JSON)",
  "backup_notice":"Download the project JSON and keep a copy outside the app; local files on the hosted version may not survive restarts or redeploys.",
  "footer":"ZENITH VIDEO STUDIO • Independent workspace • Human approval",
  "stages":["1. Idea & narrative angle","2. Research & sources","3. Voice-over script","4. Visual storyboard & prompts","5. Images, video & audio","6. Editing & sound","7. Review & final export"],
  "types":["Long documentary","Short video"],"languages":["English","Persian","Bilingual"],
  "brands":["ZENITH BEYOND","ARTNOVA","Other"],"choose":"Select project"
 }
}
if "ui_lang" not in st.session_state: st.session_state.ui_lang="fa"
def T(key): return LANGS[st.session_state.ui_lang][key]
def slugify(s):
 s=re.sub(r"[^\w\-]+","-",s.strip(),flags=re.UNICODE).strip("-")
 return s[:48] or "project"
def project_path(pid): return get_project_path(DATA_DIR, pid)
def load_projects(): return load_project_files(DATA_DIR)
def save_project(obj):
 try:
  save_project_file(DATA_DIR, obj)
  return True
 except (OSError, ValueError) as error:
  st.error(T("save_error"))
  return False
STAGES=[("idea","Idea"),("research","Research"),("script","Script"),("storyboard","Storyboard"),("assets","Assets"),("edit","Edit"),("export","Export")]

rtl=st.session_state.ui_lang=="fa"
direction="rtl" if rtl else "ltr"
align="right" if rtl else "left"
st.markdown(f"""
<style>
:root {{ color-scheme:dark; }}
html,body,[class*="css"] {{ direction:{direction}; text-align:{align}; }}
.block-container {{ max-width:1480px; padding-top:1.5rem; padding-bottom:3rem; }}
[data-testid="stAppViewContainer"] {{ background:radial-gradient(ellipse at 12% 0%,#29241b 0%,#111214 42%,#0b0c0e 100%); }}
[data-testid="stSidebar"] {{ background:linear-gradient(180deg,#171719,#101113); border-{ 'left' if rtl else 'right' }:1px solid #5b4825; }}
[data-testid="stSidebar"] * {{ text-align:{align}; }}
h1 {{ color:#e2c06d; font-weight:800; letter-spacing:.04em; }} h2,h3 {{ color:#d5b66a; }}
p,label,li {{ line-height:1.8; }}
input,textarea {{ background:#17181b!important; border:1px solid #51442c!important; border-radius:10px!important; direction:{direction}; }}
div[data-testid="stMetric"] {{ background:linear-gradient(145deg,#1c1c1e,#131416); border:1px solid #51442c; border-radius:14px; padding:16px; }}
div[data-testid="stExpander"] {{ background:rgba(23,24,26,.75); border:1px solid #50432a; border-radius:12px; }}
.stButton>button,[data-testid="stFormSubmitButton"] button,[data-testid="stDownloadButton"] button {{ border:1px solid #9b7a38; border-radius:10px; transition:all .18s ease; font-weight:700; }}
.stButton>button:hover,[data-testid="stFormSubmitButton"] button:hover {{ border-color:#e4c36e; color:#e4c36e; box-shadow:0 0 12px #9b7a3830; }}
hr {{ border-color:#51442c; }} [data-testid="stProgress"]>div>div {{ background-color:#c7a456; }}
div[data-testid="stAlert"] {{ border-radius:12px; }}
</style>
""",unsafe_allow_html=True)

with st.sidebar:
 st.markdown("### ✦ ZENITH")
 st.selectbox(T("lang"),["fa","en"],format_func=lambda x:"فارسی" if x=="fa" else "English",key="ui_lang")
 st.header(T("projects"))
 projects=load_projects()
 selected=st.selectbox(T("choose"),[T("new")]+[p["id"] for p in projects],format_func=lambda x:T("new") if x==T("new") else next((p.get("title",x) for p in projects if p["id"]==x),x),key="dashboard_selected_project")
st.title("🎬 "+T("title"))
st.caption(T("subtitle"))
# This app currently has no per-user authentication or project ownership isolation.
st.warning("⚠️ این برنامه فعلاً ورود کاربری و جداسازی پروژه‌ها ندارد؛ روی فضای عمومی اطلاعات حساس وارد نکن. / This workspace currently has no user login or project isolation. Do not enter sensitive data on a public deployment.")
if selected==T("new"):
 st.subheader(T("create"))
 with st.form("new_project", clear_on_submit=False):
  title=st.text_input(T("title_field"),key="dashboard_new_project_title")
  content_type=st.radio(T("type"),T("types"),horizontal=True,key="dashboard_new_project_type")
  brand=st.selectbox(T("brand"),T("brands"),key="dashboard_new_project_brand")
  language=st.selectbox(T("output_lang"),T("languages"),key="dashboard_new_project_language")
  topic=st.text_area(T("topic"),height=140,key="dashboard_new_project_topic")
  submitted=st.form_submit_button(T("create_btn"))
 if submitted:
  if not title.strip() or not topic.strip(): st.error(T("missing"))
  else:
   pid=datetime.now().strftime("%Y%m%d-%H%M%S")+"-"+slugify(title)
   base_pid=pid; suffix=2
   while project_path(pid).exists():
    pid=f"{base_pid}-{suffix}"; suffix+=1
   obj={"id":pid,"title":title.strip(),"content_type":content_type,"brand":brand,"language":language,"topic":topic.strip(),"created_at":datetime.now().isoformat(timespec="seconds"),"approval_mode":True,"stage_status":{k:T("pending") for k,_ in STAGES},"notes":{k:"" for k,_ in STAGES},"approved":{k:False for k,_ in STAGES}}
   if save_project(obj):
    st.success(T("created"))
    st.rerun()
else:
 obj=next(p for p in projects if p["id"]==selected)
 # ensure legacy project structures remain compatible
 obj.setdefault("notes",{});obj.setdefault("approved",{});obj.setdefault("stage_status",{})
 for key,_ in STAGES:
  obj["notes"].setdefault(key,"");obj["approved"].setdefault(key,False);obj["stage_status"].setdefault(key,T("pending"))
 st.subheader(obj.get("title",""))
 m1,m2,m3=st.columns(3)
 m1.metric(T("content"),obj.get("content_type","—"));m2.metric(T("channel"),obj.get("brand","—"));m3.metric(T("language"),obj.get("language","—"))
 st.info(T("approval_notice"))
 st.markdown("### "+T("topic_header"));st.write(obj.get("topic",""))
 st.markdown("### "+T("workflow"))
 for index,(key,_) in enumerate(STAGES):
  label=T("stages")[index]
  unlocked=stage_is_unlocked(obj["approved"],index)
  with st.expander(("✓ " if obj["approved"].get(key,False) else ("🔒 " if not unlocked else ""))+label,expanded=unlocked and not obj["approved"].get(key,False)):
   st.write(f'{T("status")}: **{T("approved") if obj["approved"].get(key,False) else T("pending")}**')
   note=st.text_area(T("notes"),value=obj["notes"].get(key,""),key=f"note_{obj['id']}_{key}",height=150)
   col1,col2=st.columns([1,2])
   with col1:
    if st.button(T("save"),key=f"save_{obj['id']}_{key}"):
     obj["notes"][key]=note
     if save_project(obj): st.success(T("saved"))
   with col2:
    if not unlocked: st.warning(T("locked"))
    elif obj["approved"].get(key,False):
     if st.button(T("revoke"),key=f"unapprove_{obj['id']}_{key}"):
      # Revoking this approval also invalidates downstream approvals.
      revoke_stage(obj,key)
      if save_project(obj): st.rerun()
    elif st.button(T("approve"),key=f"approve_{obj['id']}_{key}"):
     try:
      obj["notes"][key]=note;approve_stage(obj,key)
      if save_project(obj): st.rerun()
     except ValueError:
      st.warning(T("locked"))
 done=completion_count(obj)
 st.progress(done/len(STAGES),text=f'{T("progress")}: {done}/{len(STAGES)}')
 st.download_button(T("download"),data=json.dumps(obj,ensure_ascii=False,indent=2),file_name=f'{obj["id"]}.json',mime="application/json")
 st.caption(T("backup_notice"))
st.divider();st.caption(T("footer"))
