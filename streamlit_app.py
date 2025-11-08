import os
import re
from datetime import datetime
from typing import Dict, List

import requests
import streamlit as st


st.set_page_config(
    page_title="GitHub Repo Knowledge Map",
   
    layout="wide",
)

API_BASE = os.getenv("KNOWLEDGE_MAP_API", "http://127.0.0.1:9000")
SECTION_ICON_REGEX = re.compile(r"^[🏗️🧭📂📘🕸️🧩]")
SECTION_MATCHERS = {
    "snapshot": re.compile(r"(snapshot|overview)", re.IGNORECASE),
    "learning": re.compile(r"(learning path|tutorial|onboarding)", re.IGNORECASE),
    "structure": re.compile(r"(project structure|structure)", re.IGNORECASE),
    "keyfiles": re.compile(r"(key files|files explained)", re.IGNORECASE),
    "architecture": re.compile(r"(architecture|knowledge map)", re.IGNORECASE),
    "issues": re.compile(r"(issues|contribution)", re.IGNORECASE),
}
FILTER_OPTIONS = [
    ("snapshot", "Repo Snapshot"),
    ("learning", "Suggested Learning Path"),
    ("structure", "Project Structure"),
    ("keyfiles", "Key Files Explained"),
    ("architecture", "Architecture Knowledge Map"),
    ("issues", "Beginner-Friendly Issues"),
]

THEMES = {
    "Light": {
        "background": "linear-gradient(135deg,#fdf2ff 0%,#dff5ff 45%,#f6fbff 100%)",
        "sidebar_bg": "rgba(255,255,255,0.35)",
        "card_bg": "rgba(255,255,255,0.85)",
        "text": "#0f172a",
        "muted": "#4c566a",
        "accent": "#2563eb",
        "accent_2": "#7c3aed",
        "shadow": "0 30px 80px rgba(76, 29, 149, 0.15)",
    },
    "Dark": {
        "background": "radial-gradient(circle at 10% 20%, #1f2937 0%, #0f172a 35%, #020617 100%)",
        "sidebar_bg": "rgba(15,23,42,0.8)",
        "card_bg": "rgba(15,23,42,0.85)",
        "text": "#e2e8f0",
        "muted": "#94a3b8",
        "accent": "#38bdf8",
        "accent_2": "#a855f7",
        "shadow": "0 30px 80px rgba(0,0,0,0.45)",
    },
}


def apply_theme(theme: Dict[str, str]):
    css = f"""
    <style>
    .stApp {{
        background: {theme['background']};
        color: {theme['text']};
        font-size: 1rem;
    }}
    div[data-testid="stSidebar"] {{
        background: {theme['sidebar_bg']};
        color: {theme['text']};
    }}
    div[data-testid="stSidebar"] h1,
    div[data-testid="stSidebar"] h2,
    div[data-testid="stSidebar"] h3,
    div[data-testid="stSidebar"] label {{
        color: {theme['text']};
    }}
    div[data-testid="block-container"] {{
        padding-top: 2rem;
        padding-bottom: 4rem;
        max-width: 1100px;
    }}
    .hero-card {{
        background: {theme['card_bg']};
        border-radius: 30px;
        padding: 2.5rem 2rem;
        margin: 0 auto 1.5rem auto;
        max-width: 900px;
        text-align: center;
        box-shadow: {theme['shadow']};
    }}
    .hero-eyebrow {{
        letter-spacing: 0.2em;
        text-transform: uppercase;
        color: {theme['muted']};
        font-weight: 600;
        margin-bottom: 0.5rem;
    }}
    .hero-card h1 {{
        margin-bottom: 0.4rem;
        color: {theme['text']};
        font-size: 3.2rem;
    }}
    .hero-tagline {{
        max-width: 720px;
        margin: 0 auto;
        color: {theme['muted']};
        font-size: 1.05rem;
        text-align: center;
        display: block;
    }}
    .stTextInput>div>div>input {{
        border-radius: 16px;
        padding: 0.9rem 1rem;
        font-size: 1rem;
        color: {theme['text']};
        background: {theme['card_bg']};
        border: 1px solid rgba(255,255,255,0.2);
    }}
    .stTextInput>div>div>input::placeholder {{
        color: {theme['muted']};
        opacity: 0.7;
    }}
    .stButton>button {{
        background: {theme['card_bg']};
        color: {theme['text']};
        border-radius: 999px;
        border: 1px solid rgba(255,255,255,0.35);
        padding: 0.6rem 1.2rem;
        font-weight: 600;
        white-space: nowrap;
    }}
    button[data-testid="baseButton-secondary"] {{
        background: {theme['card_bg']};
        border-radius: 999px;
        border: 1px solid rgba(255,255,255,0.35);
        color: {theme['text']};
        padding: 0.4rem 1rem;
        font-weight: 600;
        white-space: nowrap;
    }}
    button[data-testid="baseButton-primary"] {{
        border: none;
        border-radius: 16px;
        padding: 0.95rem 1.5rem;
        font-size: 1rem;
        font-weight: 600;
        background: linear-gradient(135deg, {theme['accent']}, {theme['accent_2']});
        color: #fff;
        box-shadow: 0 18px 40px rgba(37, 99, 235, 0.3);
    }}
    .stDownloadButton>button, .stTextArea textarea {{
        background: {theme['card_bg']};
        color: {theme['text']};
        border: 1px solid rgba(255,255,255,0.25);
        border-radius: 18px;
    }}
    .stExpander {{
        border-radius: 18px;
        background: {theme['card_bg']};
        box-shadow: {theme['shadow']};
        border: none;
    }}
    </style>
    """
    st.markdown(css, unsafe_allow_html=True)


def chunk_sections(raw_text: str) -> List[Dict[str, str]]:
    if not raw_text.strip():
        return []

    sections: List[List[str]] = []
    current: List[str] = []

    for raw_line in raw_text.splitlines():
        line = raw_line.rstrip()
        if not line and not current:
            continue
        if SECTION_ICON_REGEX.match(line.strip()) and current:
            sections.append(current)
            current = [line]
            continue
        if not current and not line.strip():
            continue
        current.append(line)

    if current:
        sections.append(current)

    results: List[Dict[str, str]] = []
    for chunk in sections:
        raw_title = chunk[0].strip()
        display_title = re.sub(r"^[^\w]+", "", raw_title).strip() or raw_title
        body = "\n".join(chunk[1:]).strip()
        key = derive_section_key(raw_title)
        results.append({"title": display_title, "body": body, "key": key})
    return results


def derive_section_key(title: str) -> str:
    clean = re.sub(r"[^\w\s]", " ", title).strip()
    for key, pattern in SECTION_MATCHERS.items():
        if pattern.search(clean):
            return key
    return "other"


def fetch_roadmap(repo_url: str) -> Dict[str, str]:
    response = requests.get(
        f"{API_BASE}/map/",
        params={"repo_url": repo_url},
        timeout=120,
    )
    response.raise_for_status()
    return response.json()


def init_session_state():
    for key, default in (
        ("history", []),
        ("roadmap_text", ""),
        ("sections", []),
        ("repo_url", ""),
    ):
        if key not in st.session_state:
            st.session_state[key] = default


def save_history_entry(repo_url: str, roadmap: str, sections: List[Dict[str, str]]):
    history = st.session_state.get("history", [])
    history = [entry for entry in history if entry["repo_url"] != repo_url]
    history.insert(
        0,
        {
            "repo_url": repo_url,
            "roadmap": roadmap,
            "sections": sections,
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M"),
        },
    )
    st.session_state["history"] = history[:6]


def choose_theme():
    st.sidebar.header("Canvas")
    theme_selection = st.sidebar.radio("Background", list(THEMES.keys()), index=0)
    apply_theme(THEMES[theme_selection])


def render_history():
    st.sidebar.header("Recent Knowledge Maps")
    history = st.session_state.get("history", [])
    if not history:
        st.sidebar.info("No history yet — run your first repo.")
        return

    for idx, entry in enumerate(history):
        label = f"{entry['repo_url']} ({entry['timestamp']})"
        if st.sidebar.button(label, key=f"history-{idx}"):
            st.session_state["repo_url"] = entry["repo_url"]
            st.session_state["roadmap_text"] = entry["roadmap"]
            st.session_state["sections"] = entry["sections"]

    if st.sidebar.button("Clear history"):
        st.session_state["history"] = []


def render_filters() -> List[str]:
    st.sidebar.header("Sections")
    active = []
    for key, label in FILTER_OPTIONS:
        checked = st.sidebar.checkbox(label, True, key=f"filter-{key}")
        if checked:
            active.append(key)
    if not active:
        st.sidebar.warning("Enable at least one section to display results.")
    return active


def filter_sections(sections: List[Dict[str, str]], active_keys: List[str]):
    active_set = set(active_keys)
    return [
        section
        for section in sections
        if section["key"] in active_set or section["key"] == "other"
    ]


def render_sections(sections: List[Dict[str, str]], filters: List[str]):
    filtered = filter_sections(sections, filters)
    if not filtered:
        st.info("No sections match the current filters.")
        return

    for idx, section in enumerate(filtered):
        with st.expander(section["title"], expanded=(idx == 0)):
            st.markdown(section["body"])


def render_downloads():
    roadmap_text = st.session_state.get("roadmap_text", "")
    if not roadmap_text:
        st.button("Copy Roadmap", disabled=True)
        st.download_button(
            "Download Markdown",
            data="",
            file_name="roadmap.md",
            disabled=True,
        )
        return

    st.text_area("Roadmap (Markdown)", roadmap_text, height=200)
    st.download_button(
        "Download Markdown",
        data=roadmap_text.encode("utf-8"),
        file_name="roadmap.md",
    )


def main():
    init_session_state()
    choose_theme()
    filters = render_filters()
    render_history()

    st.markdown(
        """
        <div class="hero-card">
            <h1>GitHub Repo Knowledge Map</h1>
            <p class="center">Paste a public GitHub repository to generate a beginner-friendly tutorial, architecture snapshot, and contribution guide.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    repo_url = st.text_input(
        "Repository URL",
        st.session_state.get("repo_url", ""),
        placeholder="https://github.com/tiangolo/fastapi",
    )
    st.caption("Try one of these public repositories:")
    sample_cols = st.columns(3)
    samples = [
        "https://github.com/tiangolo/fastapi",
        "https://github.com/pallets/flask",
        "https://github.com/streamlit/streamlit",
    ]
    for col, sample in zip(sample_cols, samples):
        if col.button(sample, use_container_width=True):
            st.session_state["repo_url"] = sample
            st.rerun()

    analyze = st.button("Analyze Repo", type="primary", use_container_width=True)

    if analyze:
        if not repo_url.strip():
            st.error("Please enter a GitHub repository URL.")
        else:
            with st.status("Analyzing repository…", expanded=True) as status:
                try:
                    status.write("Calling FastAPI backend…")
                    payload = fetch_roadmap(repo_url.strip())
                    roadmap_text = payload.get("roadmap", "")
                    sections = chunk_sections(roadmap_text)
                    st.session_state["repo_url"] = repo_url.strip()
                    st.session_state["roadmap_text"] = roadmap_text
                    st.session_state["sections"] = sections
                    save_history_entry(repo_url.strip(), roadmap_text, sections)
                    status.update(label="Roadmap ready!", state="complete")
                except Exception as exc:
                    status.update(
                        label="Failed to analyze repository",
                        state="error",
                    )
                    st.exception(exc)

    if st.session_state.get("sections"):
        st.subheader("Knowledge Map")
        render_sections(st.session_state["sections"], filters)
        st.subheader("Share / Download")
        render_downloads()
    else:
        st.info("Run the agent to display roadmap sections here.")


if __name__ == "__main__":
    main()
