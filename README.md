# Vyapari AI

Voice-first, multilingual business assistant for kirana shopkeepers.
Speak a sale, an expense, a payment or a question; the assistant records it or answers in the same language.

## Status

| Part | Scope | Tests |
|------|-------|-------|
| Backend core | SQLite, LLM-written SQL with a safety layer, Sarvam STT/TTS, LiteLLM plug-and-play + OmniRoute, agent, REST API | 46 |
| Connectors | Composio-style framework built from scratch: Gmail and Google Sheets, OAuth, encrypted tokens & OAuth credentials | 22 |
| Frontend | React + Context API: voice assistant, shop dashboard with demo seed, dedicated LLM key manager, connected apps | 8 |

Backend: `python -m pytest` (68 tests). Frontend: `npm test` (8 tests).

## Run

```
git clone https://github.com/devbharu/VyapariAi.git
cd VyapariAi

# terminal 1 (optional): local LLM via Ollama or OmniRoute
#   Or plug in a free Groq / Google Gemini / OpenRouter API key in backend/.env or the LLM page!

# terminal 2: backend
cd backend
python3 -m venv venv
./venv/bin/pip install -r requirements.txt
cp .env.example .env          # add LLM_* / SARVAM_API_KEY (or configure LLM & Google OAuth in the UI)
./venv/bin/python seed_demo.py # optional demo data (or click "Load demo data" in My shop)
./venv/bin/python app.py      # http://localhost:6001

# terminal 3: frontend
cd frontend
npm install
npm run dev                   # http://localhost:5173  (proxies /api to port 6001)
```

## Architecture

```
Mic -> Sarvam STT (auto language detect) -> Agent -> Sarvam TTS -> Speaker
                                              |
                     Planner LLM (OmniRoute) writes SQL or a tool call as JSON
                                              |
        +-------------------------------------+------------------------------+
        |                                                                    |
 SafeSqlExecutor                                                   ConnectorSession (3 meta tools)
 authorizer, read-only handle, atomic writes                       search_tools / manage_connections / execute_tool
        |                                                                    |
     SQLite                                                  Gmail, Google Sheets (OAuth, encrypted tokens)
        |
 Responder LLM writes the reply; the backend builds the UI artifact
```

### LLM-written SQL stays safe

The LLM is untrusted; security does not depend on the prompt.

1. SQLite authorizer allow-lists tables, columns and functions at engine level. DELETE, DDL, PRAGMA and ATTACH are always denied.
2. Reads use a `mode=ro` connection with a timeout and row cap.
3. Writes run in one atomic transaction; a statement that changes no rows or breaks a constraint rolls everything back.
4. Stock, credit balance and sale totals are maintained by database triggers; the LLM cannot write them.
5. Every write and failure goes to `audit_log`, which the LLM cannot read. Failed SQL is fed back for up to two repair attempts.
6. Untrusted text (speech, catalog, history) is escaped and fenced; system prompts are fixed text.

### Connectors (Composio concepts, built in-house)

| Composio | Here |
|----------|------|
| Toolkit | `Connector` subclass (`GmailConnector`, `SheetsConnector`) |
| Tool | method declared with `@tool(...)`, slug like `GMAIL_SEND_EMAIL` |
| Auth config | `OAuthProvider` (Google), authorization-code flow written from scratch |
| Connected account | row in `CredentialStore`, tokens encrypted with Fernet, separate SQLite file |
| Session + meta tools | `ConnectorSession.search_tools / manage_connections / execute_tool` |

Adding an app: subclass `Connector`, decorate methods with `@tool`, register it in `container.py`.

Connector safeguards: email can only go to the connected account or addresses you approve in the Apps page; sheet values are written as plain data (never formulas); outbound requests are limited to `googleapis.com`; tokens refresh automatically; the LLM's SQL can never read the credential store.

To data-bind exports, the planner returns `SELECT` statements plus `"$rows"` (sheets) or `"$text"` (email) placeholders; the backend substitutes the real query result.

### Google setup (for Gmail and Sheets)

1. Google Cloud Console: create a project, enable the Gmail API and Google Sheets API.
2. Create an OAuth client (Web application) with redirect URI `http://localhost:6001/api/connectors/oauth/callback` (matching `PUBLIC_API_URL` in `backend/.env`).
3. Put `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` in `backend/.env` or save them directly on the **Apps** (`/integrations`) page. While the app is in testing mode, add your account as a test user.
4. Open Apps in the UI and choose Connect.

## API

| Method | Path | Purpose |
|--------|------|---------|
| GET | /api/health, /api/languages | Liveness; 11 supported languages |
| POST | /api/voice/transcribe, /api/voice/speak | Speech to text; text to speech |
| POST | /api/agent/turn | Text turn: `text`, `mode`, `session_id`, `input_language`, `reply_language` |
| POST | /api/agent/voice-turn | Multipart `audio` (one or more segments) + same fields; returns transcript, reply, artifacts, audio |
| GET/POST | /api/dashboard/{summary,trend,top-products,inventory,low-stock,credit,sales,expenses,seed} | Dashboard data & idempotent demo seed |
| GET/POST/PUT/DELETE | /api/llm/{providers,config,test,keys} | LiteLLM providers, encrypted key CRUD, activation & history |
| GET/POST/PUT/DELETE/PATCH | /api/connectors... | List apps, Google OAuth credentials & flow, disconnect, approve recipients |

`mode`: `dictation` (executes quietly, short text, no audio) or `assistant` (conversational, spoken).
`reply_language`: `same` (follows the detected language) or any supported code.

## Frontend structure

```
src/
  api/         ApiClient (fetch wrapper, typed errors)
  services/    VoiceRecorder (MediaRecorder + level meter + 25s segmentation), AudioPlayer
  context/     Settings, Assistant, Dashboard, Connectors providers
  components/  assistant/ (mic dock, turns, pickers), artifacts/, charts/, ui/
  pages/       AssistantPage, DashboardPage + dashboard/*, LlmPage, IntegrationsPage
  styles/      tokens.css (design tokens) + one stylesheet per area
```

The assistant screen has no text box by design: the microphone is the only input. Tap to start, tap again to send (recordings support up to 5 minutes, automatically split into <25 second segments inside Sarvam's 30 second REST limit).

## One-shot Agent Setup Prompt

Copy and paste this prompt to an AI coding agent to set up, verify, and start the entire project in one shot:

```text
Clone, set up, and verify the Vyapari AI project end-to-end:

0. Clone the repository (if not already inside it):
   - Run `git clone https://github.com/devbharu/VyapariAi.git` and `cd VyapariAi`.

1. Backend setup (Python 3.12+):
   - Create a virtual environment at `backend/venv` if it does not exist and install `backend/requirements.txt` (includes Flask, cryptography, pytest, and litellm).
   - If `backend/.env` does not exist, copy `backend/.env.example` to `backend/.env`.
   - Ensure `PUBLIC_API_URL=http://localhost:6001` and `FRONTEND_URL=http://localhost:5173` in `backend/.env` (matching `backend/app.py` port 6001 and `frontend/vite.config.js` proxy target `http://localhost:6001`).
   - Run `backend/seed_demo.py` only if `backend/data/vyapari.db` has no products yet (or remind me I can click "Load demo data" in the My shop sidebar).

2. Frontend setup (Node.js):
   - Run `npm install` inside `frontend/`.

3. Verification (must all pass before starting servers):
   - Run `cd backend && ./venv/bin/pytest -v` and confirm all tests pass.
   - Run `cd frontend && npm test` and `cd frontend && npm run build` and confirm all tests and the production build pass.

4. Start the app:
   - Start the backend (`cd backend && ./venv/bin/python app.py` on http://localhost:6001) and frontend (`cd frontend && npm run dev` on http://localhost:5173).
   - Tell me the running URLs, which keys still need to be added if missing (`SARVAM_API_KEY` in `backend/.env` for voice STT/TTS, an LLM provider + API key on the `/llm` page or in `backend/.env`, and optional Google OAuth Client ID/Secret on `/integrations`), and remind me never to commit `.env` or `backend/data/`.
```
