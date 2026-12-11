# DanceGPT: how to run it, and how it was implemented

This note is for the DanceGPT folder. Part 1 is the order of commands that starts the app. Part 2 is the order in which the system was built, from the syllabus files to the answer a student sees.

DanceGPT is a study companion for the four Bharatanatyam Gandharva theory levels: Preliminary, Junior, Intermediate, and Senior. A student signs in, picks a level, and asks theory questions. The tutor searches indexed syllabus pages and answers from those pages, or refuses when the material is outside that level.

Four things have to be running at once:

| Piece | What it is | Address |
| --- | --- | --- |
| PostgreSQL | Accounts, chats, notes, flashcards | `localhost:5433` |
| AI service | FastAPI tutor in `ai/` | http://127.0.0.1:8000 |
| API | Express app in `backend/` | http://localhost:3001 |
| Frontend | Next.js app in `frontend/` | http://localhost:3000 |

Use a separate terminal for the AI service, the API, and the frontend. PostgreSQL stays in the background under Docker.

## Part 1. How to run the project

### What you need first

- Node.js 18 or newer
- Python 3.10 or newer
- Docker Desktop, so PostgreSQL can start from `docker-compose.yml`
- A Gemini API key from [Google AI Studio](https://aistudio.google.com)

The syllabus index is already in `data/lancedb/` in this copy of the project. You do not need to OCR the PDFs again just to chat.

### Step 1. Set the environment file

From the project folder:

```bash
cd /Users/iyertrisha/danceGpt
cp .env.example .env
```

Open `.env` and set at least these values:

```env
GEMINI_API_KEY=your_gemini_key_here
GEMINI_MODEL=gemini-flash-lite-latest
DATABASE_URL=postgresql://dancegpt:dancegpt@127.0.0.1:5433/dancegpt
AI_SERVICE_URL=http://127.0.0.1:8000
```

`GEMINI_API_KEY` is required. Without it, chat and AI flashcards stop. Leave `AI_SERVICE_URL` as `127.0.0.1`, not `localhost`. Docker can also bind port 8000, and `localhost` sometimes hits that container instead of this tutor.

### Step 2. Start PostgreSQL

```bash
docker compose up -d
```

This starts Postgres 16. The database name, user, and password are all `dancegpt`. Docker publishes it on host port **5433**, so it does not collide with a Postgres already using 5432.

Wait until the container is healthy:

```bash
docker compose ps
```

### Step 3. Create the tables

Run the four SQL files in this order. The last one loads the pre-made Junior and Senior flashcard decks.

```bash
psql "$DATABASE_URL" -f backend/db/migrations/001_initial_schema.sql
psql "$DATABASE_URL" -f backend/db/migrations/002_flashcard_decks.sql
psql "$DATABASE_URL" -f backend/db/migrations/003_template_decks.sql
psql "$DATABASE_URL" -f backend/db/migrations/004_seed_template_flashcards.sql
```

If `psql` is not on your PATH, the same files can be applied with:

```bash
docker exec -i dancegpt_postgres psql -U dancegpt -d dancegpt < backend/db/migrations/001_initial_schema.sql
```

Repeat that form for `002`, `003`, and `004`.

### Step 4. Start the AI service

```bash
cd ai
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m uvicorn main:app --host 127.0.0.1 --port 8000 --reload
```

On Windows, activate the virtual environment with `.venv\Scripts\activate`.

The first start downloads the embedding model `BAAI/bge-m3` and the reranker `BAAI/bge-reranker-v2-m3`. That is about 2 GB and only happens once. Leave this terminal open. The service reads the root `.env`, including `GEMINI_API_KEY`, and opens the LanceDB files in `data/lancedb/`.

Check it:

```bash
curl http://127.0.0.1:8000/health
```

You should see `{"status":"ok"}`.

### Step 5. Start the API

Open a new terminal:

```bash
cd /Users/iyertrisha/danceGpt/api
npm install
npm run dev
```

The API listens on **http://localhost:3001**. It reads the same root `.env`, talks to Postgres, and forwards tutor questions to `AI_SERVICE_URL`.

Check it:

```bash
curl http://localhost:3001/health
```

A healthy reply includes `"status":"ok"` and a database time. If this port is already taken, start it with `PORT=3002 npm run dev` and set `NEXT_PUBLIC_API_URL=http://localhost:3002` before starting the frontend. The frontend otherwise calls port 3001.

### Step 6. Start the website

Open a third terminal:

```bash
cd /Users/iyertrisha/danceGpt/frontend
npm install
npm run dev
```

Open **http://localhost:3000**.

### Step 7. Use the app

1. Sign up with an email and password.
2. Choose an exam level: Preliminary, Junior, Intermediate, or Senior. Retrieval stays off until a real level is saved on the account.
3. Open Chat and ask a syllabus question, for example “What is an adavu?” at Junior.
4. Notes are saved for that account in Postgres.
5. Flashcards has the seeded Junior and Senior decks. Generating a new deck calls the AI service, so the Gemini key and the AI process both have to be up.

### If something fails

| What you see | What to do |
| --- | --- |
| `502` or `503` on chat | The AI process on port 8000 is down, or `GEMINI_API_KEY` is empty. Restart step 4 and confirm `curl http://127.0.0.1:8000/health`. |
| API cannot reach the tutor | Keep `AI_SERVICE_URL=http://127.0.0.1:8000`. Stop any other container that is using port 8000. |
| Postgres connection failed | Confirm `docker compose ps` and that `DATABASE_URL` uses port `5433`. |
| No syllabus flashcards | Run migration `004_seed_template_flashcards.sql` again. |
| Answers say the material is missing | `data/lancedb/` is empty or was moved. The index step in Part 2 rebuilds it. |

### Optional: rebuild the syllabus index

Skip this if `data/lancedb/` is already populated. Rebuilding needs Google Cloud Vision credentials for OCR, named in `GOOGLE_APPLICATION_CREDENTIALS` or available through `gcloud auth application-default login`.

Put a syllabus PDF in `data/uploads/`, then from the project folder, with the AI virtual environment active:

```bash
python scripts/ocr_ingest.py your_file.pdf Junior Tala
python scripts/chunk_and_index.py
```

`ocr_ingest.py` reads each page and stores the text. `chunk_and_index.py` splits that text, embeds it, and writes LanceDB. Both scripts use `DATABASE_URL`.

To rebuild the AI template flashcard decks instead of using the SQL seed:

```bash
cd backend
npm run seed:template-decks
```

That also needs the Gemini key and a populated LanceDB.

## Part 2. How the project was implemented

The work was split so the browser never reads the syllabus index. The website stores the account and the conversation. The Python service decides which pages a level is allowed to see, then asks Gemini to write from those pages.

### Step 1. Split the system into three programs

The running app is three programs plus two stores.

- `frontend/` is a Next.js site. Pages live under `frontend/app/`: login, signup, chat, notes, and flashcards. `frontend/lib/api.ts` calls the Express API at `http://localhost:3001`.
- `backend/` is Express. `backend/index.js` mounts `/auth`, `/chat`, `/notes`, and `/flashcards`, and checks Postgres on `/health`.
- `ai/` is FastAPI. `ai/main.py` loads the root `.env` and mounts the chat and study routers.
- PostgreSQL, started by `docker-compose.yml`, holds users, sessions, notes, flashcard decks, and chat messages.
- LanceDB, a folder at `data/lancedb/`, holds the syllabus chunks and their vectors. There is no separate vector-database server.

A chat message travels browser to Express to FastAPI. Express saves the user message, sends the question, the saved exam level, and recent turns to `POST /ai/chat`, then saves the answer that comes back.

### Step 2. Store accounts and study data

`backend/db/migrations/001_initial_schema.sql` creates the tables for users, sessions, documents, notes, and chat. Later migrations add flashcard decks and seed the syllabus decks.

Sign-up stores a password hash and the chosen exam level. The level is one of Preliminary, Junior, Intermediate, or Senior. In code those are tiers 1, 2, 3, and 4 (`ai/tiers.py`). Every later retrieval call uses that saved level. The student does not type the level into the question.

Notes and flashcards are ordinary Express routes over Postgres. They do not search LanceDB except when a new deck is generated by the AI service.

### Step 3. Turn syllabus PDFs into searchable chunks

This is an offline job. It is not part of starting the website.

1. `scripts/ocr_ingest.py` turns each PDF page into an image with PyMuPDF and sends it to Google Cloud Vision, because many syllabus pages are scans and some mix English with Devanagari.
2. The recognised text is saved, and a row in the `documents` table is marked `ocr_done`, with a level and a topic.
3. `scripts/chunk_and_index.py` reads those documents and cuts the text into windows of 500 characters with an overlap of 50 characters.
4. Each window is embedded with `BAAI/bge-m3`. Only the dense head is used, so each chunk is one 1,024-number vector.
5. `ai/lancedb_client.py` writes the chunk into the `chunks` table: text, vector, document, page, tier, topic, subtopic, and a cognitive-demand rank.

The index used by the reported system has 539 chunks: 21 Preliminary, 335 Junior, 175 Intermediate, and 8 Senior.

### Step 4. Label each chunk before it can be retrieved

A similarity search on its own will return a Senior page for a Preliminary question if that page is the nearest vector. The exam level is therefore stored on the chunk and checked before the cutoff.

`ai/curriculum.py` builds that check. `curriculum_predicate` keeps only tiers the student is allowed to read. It can also require a topic or subtopic, and it drops chunks whose cognitive rank is above the ceiling inferred for the question. Preliminary is tier 1 and Senior is tier 4. An unlabelled or higher tier is treated as not allowed.

Topics and aliases come from `data/curriculum_hierarchy.json`. Cognitive labels on the indexed chunks are heuristic labels from the audit, not a second trained model.

### Step 5. Answer one question

`query_rag_detailed` in `ai/rag.py` is the tutor. For one chat turn it does the following.

1. Reject the call if the account has no valid exam level, or if `GEMINI_API_KEY` is missing.
2. Decide whether the question is about dance. Computer-science and other off-domain questions are refused before retrieval. If the wording is unclear, a short classifier call makes the decision.
3. Rewrite the question into a search query and a topic, and set a cognitive ceiling.
4. Embed that query with `BAAI/bge-m3`.
5. Search LanceDB with the curriculum predicate already applied. The candidate pool is `RAG_RETRIEVE_K`, default 24. In `auto` mode the search tries the exact topic and tier first, then widens only inside the permitted tiers.
6. Merge dense results with lexical search. LanceDB full-text search is the lexical list. If that call fails, BM25 is scored on the dense pool (`k1 = 1.5`, `b = 0.75`). The two lists are combined with reciprocal rank fusion, `k = 60`.
7. Rerank with `BAAI/bge-reranker-v2-m3` and keep 5 chunks (`RAG_CONTEXT_K`). Chunks above the student tier are removed again after reranking.
8. Judge the five chunks as aligned, ambiguous, advanced, or irrelevant. An ambiguous or irrelevant grade triggers another retrieval. For Intermediate and Senior, the search can fall back to earlier tiers when the higher exam pages are question papers rather than the lesson. An advanced chunk is used only when a simplification check allows it, and the answer is then rewritten at the student’s level.
9. Call Gemini (`gemini-flash-lite-latest` by default) with the system prompt, the kept excerpts, and up to six earlier turns. Token budgets are 220 for Preliminary and Junior, 450 for Intermediate, and 900 for Senior. The deployed temperature is 0.7. Evaluation runs set it to 0.
10. Run one verifier pass when `RAG_ENABLE_ANSWER_VERIFY` is on. The verifier checks that the answer is supported by the excerpts, correct, and inside the curriculum. A failure gets one retry. If the corpus still cannot support an answer, the student gets the fixed “not in the provided materials” reply, or a short knowledge fallback that stays at that level’s length.

Multi-query expansion and HyDE exist in the code and are off by default (`RAG_ENABLE_MQE=0`, `RAG_ENABLE_HYDE=0`).

### Step 6. Build the pages the student uses

The website is the Next.js app.

- Login and signup call `/auth` and store the exam level on the user.
- Chat lists sessions, posts a message to `/chat/message`, and shows the saved reply.
- Notes create and edit rows owned by that user.
- Flashcards lists seeded decks and can ask the AI service to build a new deck from retrieved syllabus text. Generated cards are checked for grounding before they are kept.

The browser never opens LanceDB and never holds the Gemini key. Both stay on the machine running `ai/`.

### Step 7. Measure the tutor

Evaluation is separate from the website. `scripts/evaluate_research.py` runs the benchmark in `research/benchmarks/curriculum_boundary_v1.jsonl` through the same `query_rag_detailed` path. `ai/metrics.py` and `ai/research_metrics.py` compute curriculum-boundary violations, policy accuracy, and the alias-proxy precision and recall on stored retrieval lists. Saved runs are under `research/artifacts/`. Tests for the gate, the verifier, and the metrics are in `ai/tests/` and run with:

```bash
ai/.venv/bin/python -m pytest ai/tests -q
```

That command checks the code. It does not start the website.
