# Memora

A private journaling app for Android that answers questions about your past and cites the entries
it used. Design and build plan: [CLAUDE.md](CLAUDE.md).

- `app/`: Expo / React Native app (TypeScript)
- `server/`: FastAPI backend, the only component that holds secrets

## Where each part runs

| Part | Now | From Phase 3 |
|---|---|---|
| FastAPI, Metro | this laptop | FastAPI on Render |
| Postgres | Supabase free tier | same |
| Graph | Neo4j Aura free tier | same |
| Android APK | built by EAS in the cloud | same |

## Setup (Windows PowerShell)

**1. Create the free accounts**

- Supabase: new project, then **Connect > Session pooler** and copy the connection string.
- Neo4j Aura: new **Free** instance, and download the credentials file. It is shown only once.
- Gemini: API key from <https://aistudio.google.com/apikey>.
- Expo: account at <https://expo.dev>.

**2. Backend**

```powershell
cd server
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env        # then fill it in
.venv\Scripts\python -m app.setup_db           # tables, constraints
.venv\Scripts\python -m app.llm.check_models   # which Gemini models work
.venv\Scripts\python -m uvicorn app.main:app --reload --host 0.0.0.0
```

`--host 0.0.0.0` lets the phone connect over Wi-Fi. If Windows Firewall asks, allow **private**
networks. Tests: `.venv\Scripts\python -m pytest`.

**3. Phone app.** Build the APK once; rebuild only when native packages or `app.json` change.

```powershell
cd app
npm install
npx eas-cli@latest login
npx eas-cli@latest build --profile development --platform android
```

Install the APK from the link EAS prints. Then, with the phone on the same Wi-Fi as the laptop:

```powershell
npx expo start --dev-client
```

Scan the QR code. The screen should show backend, postgres and graph all **OK**.

## Who sees what

| Service | Sees |
|---|---|
| Supabase | Everything: entry text, embeddings, extracted entities, aliases |
| Neo4j Aura | Names of people, places and topics, plus entry ids and dates. No entry text |
| Gemini | Entry text and questions |

Free-tier Gemini prompts may be used to train Google's models, so this project uses **synthetic
entries only**. Memora is not end-to-end encrypted: the server needs plaintext to analyse entries.
