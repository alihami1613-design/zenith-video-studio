"""Streamlit custom component for direct timeline clip positioning."""
from pathlib import Path
import streamlit.components.v1 as components

_component = components.declare_component(
    "zenith_timeline_drag",
    path=str(Path(__file__).parent / "components" / "timeline_drag"),
)

def timeline_drag(clips: list[dict], duration: float, key: str = "timeline_drag"):
    """Render a draggable video lane and return the most recent drop event."""
    return _component(clips=clips, duration=float(duration), key=key, default=None)
