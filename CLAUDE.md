# Memora — MVP Architecture & Build Plan

## Context

Memora is a private journaling app for Android whose differentiator is **retrieval, not writing**:
a knowledge graph lets an LLM answer questions about your past by following relationships between
people, places, topics and dates (GraphRAG), and cite the entries it used.

MVP, exactly three features: **write an entry, read an old entry, ask a question with cited
answers.** The author is a final-year CS student, strong in Python, new to mobile, who needs each
phase to end in something demoable and needs to defend every choice in an interview.

| Constraint | Decision |
|---|---|
| Platform | Android, Expo **dev build (APK)** |
| Budget | **Free tiers only** |
| Dev setup | **No Docker, no local Android builds.** Cloud databases + EAS Build; only FastAPI and Metro run locally until Phase 3 |
| LLM | **Gemini free tier** |
| Users | **Single user now, `user_id`-partitioned from day one** |
| LLM privacy | Free tier; **synthetic entries only** for development and demos |

Free-tier Gemini prompts may be used to train Google's models. So the provider sits behind
`server/app/llm/base.py`, and the README states the data-use position.

---

## How to work on this project

- **Current status:** Phase 0 code written; waiting on cloud accounts, `server/.env` and the first
  EAS build. Update this line as phases complete.
- Build one phase at a time, in order. Each phase ends in something runnable and demoable.
- Scope is the three MVP features. Don't add others without asking.
- The author is new to mobile and must defend every choice in an interview, so explain each piece
  simply.
- This folder is the repo root.

---

## Stack

- **Expo + React Native + TypeScript**, dev build.
- **FastAPI** with Pydantic for validated LLM output.
- **Supabase**: Auth, plus Postgres + `pgvector` as the **source of truth**.
- **Neo4j**: a disposable **derived graph index**.

**Be honest about Neo4j.** Postgres alone could serve this MVP. Neo4j earns its place because the
graph is the point of the project, and it expresses relationship hops clearly. Temporal filtering on
its own is just SQL. The claim to defend is *"entity hop, then date window, finds entries that share
no words with the question"*, and the eval in Phase 5 tests it.

---

## Architecture

```
┌───────────────────────────────────┐
│ Expo / React Native (Android APK) │──── sign up / login / refresh ──► Supabase Auth
│ Write │ Timeline │ Entry │ Ask    │
│ Session: AES-encrypted in         │
│ AsyncStorage, key in SecureStore  │
└────────────────┬──────────────────┘
                 │ HTTPS + Bearer JWT
                 ▼
┌──────────────────────────────────────────┐      GitHub Actions cron (every 6h)
│ FastAPI (Render)  — holds all secrets    │ ◄─── POST /internal/heartbeat
│ verifies JWT → user_id                   │ ◄─── POST /internal/sweep
│ /entries  /ask  /export  /internal/*     │      (X-Internal-Token header)
│ llm/base.py ─► extract model / answer    │
└──────┬─────────────────┬───────────┬─────┘
       ▼                 ▼           ▼
 Supabase Postgres    Neo4j Aura   Gemini API
 SOURCE OF TRUTH      DERIVED      gemini-3.5-flash-lite (parse/extract)
 entry text           entities +   gemini-3.8-flash      (final answer)
 embeddings           entry ids    gemini-embedding-001
 extraction JSON      + dates
 extraction status    (no entry text)
```

The phone talks to **Supabase Auth and your API only**. It never touches Postgres tables, Neo4j or
Gemini. The APK contains the Supabase publishable key, which is designed to be public, and no
other key.

### Postgres schema (truth)

```
entries
  id uuid pk, user_id uuid not null, text, entry_date date, created_at timestamptz
  embedding vector(768)
  extraction jsonb                 -- saved LLM output
  extraction_status text           -- pending | done | failed
  attempts int default 0
  next_attempt_at timestamptz      -- backoff, also the claim lease
  last_error text                  -- error type only, never entry text

entity_aliases (user_id, kind, alias, canonical_name)   -- unique (user_id, kind, alias)
```

- `entry_date` is the user's local date (defaults to today, editable), so writing about yesterday,
  or writing just after midnight, lands on the right day.
- 768-dimension embeddings, cosine distance, exact search. No ANN index at a few hundred rows.
- **Enable RLS on both tables with no policies.** Supabase exposes tables through its Data API, and
  the publishable key is in the APK. Without RLS, anyone could read the journal directly. The
  backend connects with a privileged database role that bypasses RLS, so **every backend query must
  still filter by `user_id`**.

Aliases and extraction JSON live in Postgres so that the whole graph can be rebuilt with **zero LLM
calls**.

### Graph schema (derived)

```
(:Entry {id, user_id, entry_date})
   │ MENTIONS {surface_form, match_method, score}
   ├──► (:Person {user_id, canonical_name})
   ├──► (:Place  {user_id, canonical_name})
   └──► (:Topic  {user_id, canonical_name})
(:Heartbeat {id})
```

- No `User`, `Alias` or `Day` nodes.
- Uniqueness constraints: `Entry(id)` and `(user_id, canonical_name)` per entity label.
- Index on `Entry(user_id, entry_date)`.
- `surface_form`, `match_method` and `score` make every merge auditable.

**User isolation:** all Cypher lives in `server/app/graph/queries.py`. Every node pattern on every
hop filters `user_id`, not just the first. Writes create relationships only between nodes of the
same user. A two-user test enforces it.

**"Around that time":**

```cypher
MATCH (p:Person {user_id:$uid, canonical_name:$name})<-[:MENTIONS]-(a:Entry {user_id:$uid})
WITH min(a.entry_date) AS anchor            // "when I met X" = first mention
MATCH (e:Entry {user_id:$uid})
WHERE e.entry_date >= anchor - duration({days:$window})
  AND e.entry_date <= anchor + duration({days:$window})
RETURN e.id
```

The query parser returns `anchor: first | last | each` and `window_days` (default 3). Anchoring on
*every* mention of a frequent person would cover the whole journal. "First mention = met" is a
heuristic; say so.

---

## Durable extraction

```
POST /entries → insert row (status=pending) → 201
             → BackgroundTasks runs the job (fast path, allowed to be lost)
POST /internal/sweep → picks up anything still pending and due (safety net)

job(entry):
  claim: push next_attempt_at +5 min (FOR UPDATE SKIP LOCKED, commit)
  if extraction is null: LLM extract → save
  if embedding  is null: embed       → save
  in one Neo4j transaction: delete this entry's MENTIONS → canonicalize → re-create
  status = done
```

- **429:** stays `pending`, `next_attempt_at` backs off, `attempts` unchanged.
- **Other errors:** `attempts += 1`, exponential backoff, `failed` after 5.
- `POST /entries/{id}/retry` resets a failed entry. The entry screen shows the status.
- Delete-then-create matters: re-extraction is non-deterministic, so `MERGE` alone would keep stale
  mentions.

## Entity resolution

```
normalise (Unicode NFKC, casefold, trim, collapse spaces, strip honorifics)
→ exact match on canonical name
→ alias table ("amma", "mom", "my mother" → "mother")
→ Places/Topics only: fuzz.ratio ≥ 90, both strings ≥ 5 chars → merge
→ People: never auto-merged by fuzzy score; log as "possible duplicate"
→ otherwise create a new node
```

- Use `fuzz.ratio`, not `partial_ratio` or `WRatio`, which reward substrings.
- **Why so strict for people:** a split node is fixed by adding an alias and rebuilding. A wrong
  merge quietly attributes one person's life to another.
- Known limitation: two different people called "Rahul" become one node.

---

## Models and LLM interface

`llm/base.py` exposes `extract_entry`, `parse_question`, `embed` and `answer`. Model names are
config:

| Env var | Value | Thinking | Used for |
|---|---|---|---|
| `LLM_MODEL_FAST` | `gemini-3.5-flash-lite` | `minimal` | ingest extraction, `/ask` call 1 |
| `LLM_MODEL_ANSWER` | `gemini-3.8-flash` | `low` | `/ask` final answer |
| `EMBED_MODEL` | `gemini-embedding-001` | n/a | entries and questions |

- Per entry: 2 API calls. Per question: 3, with parse and embed run in parallel.
- **Phase 0 check:** list the models your key can call and read your quotas at
  `aistudio.google.com/rate-limit`. The `gemini-3.8-flash` ID is unconfirmed (one docs lookup listed
  it, a later search found nothing), so check it before relying on it.
- The lite model's extraction quality shapes the whole graph. The eval measures it; if it misses
  entities, raise the thinking level before changing models.
- Measure `/ask` latency per stage before optimising further.

## Keep-alive, backups, hosting

**Keep-alive:** `.github/workflows/keepalive.yml`, cron `17 */6 * * *` (off the busy top of the hour).

1. `curl` `/health` with retries and a 2-minute timeout, to wake Render.
2. `POST /internal/heartbeat`: a **write** to Neo4j (`Heartbeat.at = now`) and a write to Postgres.
3. `POST /internal/sweep`.

- Both endpoints require `X-Internal-Token`, compared with `hmac.compare_digest`; the token is a
  GitHub secret and a Render env var.
- Use `curl --fail` so errors notify you. A *dropped* run notifies nobody, hence four chances a day.
- GitHub disables schedules in **public** repos after 60 days without activity. Keep the repo
  private (uses a few hundred of the free minutes per month) or re-enable it when warned.
- Check the Aura and Supabase dashboards before any demo.

**Backups:** `scripts/backup.py` dumps entries and aliases to a folder outside the repo, run weekly
from your laptop. Do **not** upload exports as GitHub Actions artifacts. `GET /export` stays as the
user-facing download.

**Recovery if Aura is deleted:** new instance → create constraints → `scripts/rebuild_graph.py`
replays saved extraction JSON in date order. No LLM calls.

**Hosting:** Supabase + Aura from the start, for development and the demo alike, so both share the same
data. FastAPI runs on the laptop until Phase 3, then on Render. APKs come from EAS Build. Everywhere,
use Supabase's **session pooler** connection string (the direct one is
IPv6-only by default). Cloudflare Tunnel is optional for testing on the phone off your network.

---

## Phased build order

**Phase 0 — Skeleton.**
Dev build on your phone (EAS); FastAPI `/health`; Supabase and Aura; `.gitignore` before `.env`;
migrations and constraints; model and quota check.
*Demo:* phone shows "backend OK / postgres OK / graph OK".

**Phase 1 — Write an entry.**
`POST /entries` into Postgres with constant `DEV_USER_ID`, status `pending`; compose screen;
`GET /export`.
*Demo:* write on the phone, see the row.

**Phase 2 — Read an entry.**
`GET /entries` (paginated), `GET /entries/{id}`; timeline and detail screens.
*Demo:* scroll and open entries. Two of three features done.

**Phase 3 — Auth, then deploy.** The backend `user_id` swap is one line. The rest is real work,
mostly mobile:
- sign-up and login screens, logout;
- session persistence using Supabase's `LargeSecureStore` pattern (sessions can exceed SecureStore's
  ~2 KB, so an AES key goes in SecureStore and the encrypted session in AsyncStorage);
- token refresh, started and stopped with app foreground/background;
- API client: attach token; on 401 refresh once, retry once, else go to login; keep unsaved draft
  text;
- loading state while the session restores, so login doesn't flash;
- backend JWT verification (JWKS signature, issuer, audience, expiry);
- migrate `DEV_USER_ID` rows to your real user ID;
- **disable public sign-ups** (or allowlist IDs) once your accounts exist, so strangers can't spend
  your quota.

Then deploy to Render, add the heartbeat workflow and the backup script.
*Demo:* log in on the deployed app; user B gets 404 on user A's entry.

**Phase 4 — Graph enrichment.**
First write the golden set (below). Then extraction job, status and retry, sweep, resolution,
embeddings, backfill of existing entries, rebuild script.
*Demo:* your graph in Neo4j Browser; kill the server mid-extraction and watch the sweep finish it.

**Phase 5 — Ask with citations.**

```
question ─┬─► [fast model] parse: entities, date range, anchor, window
          └─► [embed] question vector
   graph:  resolve entities (same resolver) → user-scoped hops + date window ─┐
   vector: pgvector top-N, filtered by user_id ───────────────────────────────┴─► rank fusion → top 5
   fetch text from Postgres by id AND user_id
   [answer model] answer with entry_ids (structured output)
   server drops any cited id that was not in the context
```

- Rank fusion: reciprocal rank fusion, simple and explainable. Graph candidates are ranked by number
  of matched entities, then closeness to the anchor date.
- If nothing relevant is retrieved, say so instead of guessing.
- Rate-limit `/ask`.
- ID validation proves a citation was **supplied**, not that it **supports** the claim. Tappable
  citations let the user check.

*Demo:* ask a question, tap a citation, and show the vector-only vs hybrid table.

**Phase 6 — Polish (optional).** Offline cache, biometric lock, empty and error states.

---

## Evaluation harness (`server/tests/eval/`)

- `entries.json`: ~40 synthetic entries, about 20 that answer questions and 20 distractors.
- `questions.json`: 5 multi-hop or temporal questions with expected entry IDs, plus 1 plain semantic
  question (vector should do fine) and 1 unanswerable one.
- Metric: **recall@5** and mean reciprocal rank, for vector-only vs hybrid.
- Extraction, embeddings and question parses are recorded once as fixtures, so pytest is repeatable
  and uses no quota. A separate `-m live` run refreshes them.
- Write the expected IDs **before** building retrieval, and add 2 held-out questions you don't tune
  against.
- Seven-odd questions are an illustration, not statistics. If hybrid doesn't win, report that and
  find out why.

## Security checklist

- No secrets in the APK; Gemini, Neo4j, database and internal tokens are server env vars.
- RLS on, and `user_id` filtered in every SQL query and Cypher pattern.
- `user_id` only from the verified JWT.
- Parameterised SQL and Cypher.
- TLS only; no cleartext traffic in release builds.
- Never log entry text or tokens.
- Cap entry and question length; rate-limit `/ask`.
- README states what Gemini, Supabase and Neo4j each see (names and places are in the graph).
- Not end-to-end encrypted: server-side LLM analysis needs plaintext.

## Repo layout

```
memora/
├── app/src/{screens,api,auth,components}
├── server/app/{routers,db,graph,llm,pipeline,security}
├── server/tests/{eval,test_isolation.py,test_resolution.py,test_jobs.py}
├── scripts/{backup.py,rebuild_graph.py}
├── .github/workflows/keepalive.yml
└── README.md
```

---

## Interview cheat-sheet

| Question | Answer |
|---|---|
| Why a graph as well as vectors? | Vectors find similar text. The graph goes from a person to dates to nearby entries that share no words with the question. My eval compares the two. |
| Couldn't Postgres do this? | For this scale, yes, with joins. I used Neo4j to make relationship queries the core of the project, and kept it disposable. |
| What is the source of truth? | Postgres. The graph rebuilds from saved extraction output with no LLM calls. |
| What if the server dies mid-extraction? | The entry is already saved as `pending`. A lease expires and the sweep retries. In-process tasks are only the fast path. |
| Why not an in-process scheduler? | The free host sleeps, so the clock has to live outside it. |
| How do you stop bad entity merges? | Aliases for known names, no fuzzy auto-merge for people, surface forms kept for audit. A split is recoverable; a wrong merge corrupts answers. |
| Why two models? | Cheap, fast one for structured parsing; stronger one only where the user reads the output. |
| Are citations reliable? | Invented IDs are impossible to show. Whether an entry supports the claim still needs the user's check. |
| How is user data isolated? | ID from the verified token, filtered on every query and hop, RLS closing the public API, tested with two users. |
| Biggest accepted risk? | Free-tier prompts may train Google's models, so data is synthetic and the provider is swappable. |

## Verification

- **Phase 0:** phone reaches `/health`; model list and quotas recorded.
- **Phase 1–2:** 10 entries appear in Postgres, timeline and `/export`.
- **Phase 3:** user B gets 404 on user A's entry; publishable key alone returns no rows from the
  Data API; expired token triggers refresh, revoked session returns to login; internal endpoints
  reject a missing token; a manual workflow run advances `Heartbeat.at`.
- **Phase 4:** "Mom"/"Amma"/"my mother" give one node; "Priya"/"Priyan" and "Ram"/"Raj" stay
  separate; forced 429 leaves `pending` with attempts unchanged; killing the server mid-job ends in
  `done` after a sweep; running a job twice gives the same graph; rebuild into an empty Neo4j matches.
- **Phase 5:** run the eval; every returned citation is in the supplied context; a two-user test shows
  no cross-user retrieval.
