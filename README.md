## GitHub Repo Knowledge Map

Agent that turns any public GitHub repository into a beginner-friendly learning roadmap and contribution guide.

### Features
- **End-to-end repo digestion** – crawls the full tree via the free GitHub API, identifies high-signal files (README, entrypoints, configs) and summarizes them with Gemini 2.0 Flash.
- **Architecture knowledge map** – parses Python files locally, extracts imports, and builds a NetworkX dependency graph to highlight core modules and orchestrators.
- **Actionable learning path** – auto-generates an ordered tutorial for new contributors plus a written document saved to `output/roadmap.txt`.
- **Contribution radar** – surfaces open issues labelled `good first issue` or `help wanted` so interns know where to jump in.
- **Productive frontend** – filter roadmap sections, watch live status updates, download/copy the Markdown, and reopen cached repos from a history shelf.

### Prerequisites
- Python 3.10+
- Google Generative AI key (`GEMINI_API_KEY`) with access to Gemini 2.0 Flash
- (Optional) GitHub personal access token (`GITHUB_TOKEN`) to raise API limits

### Setup
```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt

export GEMINI_API_KEY="your-key"
# optional but recommended to avoid rate limits
export GITHUB_TOKEN="ghp_..."
```

### Run the Agent
1. **Start the FastAPI backend**
   ```bash
   uvicorn backend.app:app --host 0.0.0.0 --port 9000 --reload
   ```
2. **Streamlit frontend**
   ```bash
   export KNOWLEDGE_MAP_API="http://127.0.0.1:9000"  # optional if using default
   streamlit run streamlit_app.py
   ```
3. Paste a public GitHub URL (e.g. `https://github.com/encode/httpx`) and click **Analyze Repo**.

The API responds with the textual roadmap and writes the same content to `output/roadmap.txt` for easy sharing in onboarding docs.

### API Quick Test
```bash
curl "http://127.0.0.1:9000/map/?repo_url=https://github.com/tiangolo/fastapi"
```

### Notes
- Only public repositories are supported.
- File analysis is capped at ~80 KB per file to keep responses fast.
- The import graph currently focuses on Python modules; extend `_select_files` in `backend/main.py` to support other languages.
