# Pukku — AI Browser Agent

Full-stack AI Browser Agent that understands text and voice commands, plans browser actions with **LangGraph + Groq**, controls permitted Chrome tabs via a **Chrome Extension (MV3)**, streams live progress & previews to a **React + Vite** workspace, and persists users and task history in **Neon PostgreSQL**.

## Architecture

- **Backend (`Backend/`):** FastAPI (clean routes → thin controllers → services), LangGraph (`supervisor` → `browser_agent` / `research_agent` → `executor` → `evaluator` → `recovery`), async SQLAlchemy + `asyncpg` for Neon PostgreSQL, Groq LLM + Whisper STT.
- **Chrome Extension (`Chrome-Extension/`):** Manifest V3 service worker + WebSocket gateway + auto-synced JWT auth + `chrome.debugger` trusted input & DOM inspection.
- **Frontend (`Frontend/`):** React + Vite feature-wise architecture, WebSocket live task progress & browser preview, free Web Speech API STT + SpeechSynthesis TTS.

## Quick Start

### 1. Backend
```powershell
cd Backend
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
# Copy .env.example to .env and fill DATABASE_URL + GROQ_API_KEY
uvicorn app.main:app --reload --port 8000
```

### 2. Frontend
```powershell
cd Frontend
npm install
npm run dev
```

### 3. Chrome Extension
1. Open `chrome://extensions` and enable **Developer mode**.
2. Click **Load unpacked** and select `Chrome-Extension/`.
3. Sign in at `http://localhost:5173` — the extension connects automatically.
