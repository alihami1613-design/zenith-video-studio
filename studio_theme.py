"""Shared premium styling for ZENITH Studio Streamlit pages."""
import streamlit as st

def apply_theme(direction="rtl"):
    align = "right" if direction == "rtl" else "left"
    border_side = "left" if direction == "rtl" else "right"
    st.markdown(f"""
    <style>
    :root {{ color-scheme: dark; }}
    html,body,[class*="css"] {{ direction:{direction}; text-align:{align}; }}
    .block-container {{ max-width:1450px; padding-top:1.6rem; padding-bottom:3rem; }}
    [data-testid="stAppViewContainer"] {{ background:radial-gradient(ellipse at 12% 0%,#29241b 0%,#111214 42%,#0b0c0e 100%); }}
    [data-testid="stSidebar"] {{ background:linear-gradient(180deg,#171719,#101113); border-{border_side}:1px solid #5b4825; }}
    [data-testid="stSidebar"] * {{ text-align:{align}; }}
    h1 {{ color:#e2c06d; font-weight:800; }} h2,h3 {{ color:#d5b66a; }}
    p,label,li {{ line-height:1.8; }}
    input,textarea {{ background:#17181b!important; border:1px solid #51442c!important; border-radius:10px!important; direction:{direction}; }}
    div[data-testid="stMetric"] {{ background:linear-gradient(145deg,#1c1c1e,#131416); border:1px solid #51442c; border-radius:14px; padding:16px; }}
    div[data-testid="stExpander"] {{ background:rgba(23,24,26,.75); border:1px solid #50432a; border-radius:12px; }}
    .stButton>button,[data-testid="stFormSubmitButton"] button,[data-testid="stDownloadButton"] button {{ border:1px solid #9b7a38; border-radius:10px; transition:all .18s ease; font-weight:700; }}
    .stButton>button:hover,[data-testid="stFormSubmitButton"] button:hover {{ border-color:#e4c36e; color:#e4c36e; box-shadow:0 0 12px #9b7a3830; }}
    hr {{ border-color:#51442c; }} [data-testid="stProgress"]>div>div {{ background-color:#c7a456; }}
    div[data-testid="stAlert"] {{ border-radius:12px; }}
    </style>
    """, unsafe_allow_html=True)
