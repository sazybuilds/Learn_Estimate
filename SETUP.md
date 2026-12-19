# Setup and run guide

This guide is for a local Windows development setup. The app runs with SQLite and the offline mock scorer by default; PostgreSQL and Gemini are optional.

## Requirements

- Python 3.11 or newer
- Node.js 20.9 or newer and npm
- Docker Desktop only if you want to use the included PostgreSQL container
- A Gemini API key only if you want live LLM scoring

## 1. Configure local settings

From the project root:

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

The example config uses a local SQLite database and the offline `mock` scorer. If `.env` already exists, edit it instead of overwriting it. The database file is created automatically in `backend` the first time the API starts.

## 2. Install and start the backend

Open a PowerShell terminal:

```powershell
Set-Location "C:\path\to\Learn_Estimate\backend"
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pytest -q
python -m scripts.demo
uvicorn app.main:app --reload --env-file ..\.env
```

The API is at `http://localhost:8000`; interactive API documentation is at `http://localhost:8000/docs`. Keep this terminal running while you use the frontend.

If PowerShell blocks virtual-environment activation, either allow it for your user according to your organization's policy or run the venv interpreter directly, for example `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`.

## 3. Install and start the frontend

Open a second PowerShell terminal:

```powershell
Set-Location "C:\path\to\Learn_Estimate\frontend"
if (-not (Test-Path .env.local)) { Copy-Item .env.local.example .env.local }
npm install
npm run dev
```

Open `http://localhost:3000`. By default, enter a topic and write one to five questions; lesson notes are optional. If you choose **Generate questions from lesson notes**, provide at least 50 characters of notes instead. Share the generated join code. Students open `/join`, enter the code and a display name, then answer the shared questions before the server-enforced deadline. The teacher dashboard shows who has joined/submitted and, after the final question, question-level strengths and gaps for each student plus recurring class indicators. Student responses support typing and browser speech dictation where available.

With `LLM_PROVIDER=gemini`, supplied notes are the grading reference. If you leave notes blank, Gemini evaluates using the topic, teacher-written question, and its general knowledge; those judgments are not independently verified. Student answers and supplied notes are sent to Google's Gemini service. The default mock scorer is offline and lexical, so it does not demonstrate semantic grading.

## Test with another device on your local network

The app can be tested across devices on the same trusted Wi-Fi network. This is still a development setup without authentication; do not expose it to the public internet or use sensitive student data.

1. Find the host computer's LAN IPv4 address with `ipconfig` (for example, `192.168.1.25`).
2. In the root `.env`, allow the frontend's LAN origin:

   ```dotenv
   CORS_ORIGINS=http://localhost:3000,http://192.168.1.25:3000
   ```

3. In `frontend\.env.local`, point the browser API client at the host computer:

   ```dotenv
   NEXT_PUBLIC_API_URL=http://192.168.1.25:8000/api
   ```

   Replace the example address with the actual LAN IPv4 address, then restart both dev servers so they read the updated settings.
4. Start the backend so it listens on the LAN interface:

   ```powershell
   uvicorn app.main:app --reload --host 0.0.0.0 --env-file ..\.env
   ```

5. Start Next.js so it listens on the LAN interface:

   ```powershell
   npm run dev -- --hostname 0.0.0.0
   ```

6. On the host, open `http://localhost:3000`, create a classroom session, and share the join code. On each student device, open `http://192.168.1.25:3000/join`, enter the code and a name, and leave the page open. The teacher can start a question once students appear in the lobby.

Both devices must be on the same trusted network. Allow Node/Python through Windows Firewall for private networks if prompted. The frontend must use the LAN IP for the API because `localhost` on a phone refers to the phone itself. LAN origins must also be listed in `CORS_ORIGINS`.

## Optional: PostgreSQL with Docker

Install and start Docker Desktop first. From the project root, start the database:

```powershell
docker compose up -d db
docker compose ps
```

In the backend terminal, set the connection string before starting Uvicorn:

```powershell
Set-Location "C:\path\to\Learn_Estimate\backend"
$env:DATABASE_URL = "postgresql+psycopg2://exam:exam@localhost:5432/exam"
uvicorn app.main:app --reload --env-file ..\.env
```

The app creates its tables at startup. The credentials in `docker-compose.yml` are for local development only; replace them and use a managed secrets mechanism for any shared or production environment. PostgreSQL data is kept in a Docker volume. Stop the container with `docker compose down`; `docker compose down -v` also deletes that database volume and its data.

Without Docker, install PostgreSQL locally and open `psql` as a database administrator:

```sql
CREATE ROLE exam WITH LOGIN PASSWORD 'choose-a-local-password';
CREATE DATABASE exam OWNER exam;
```

Then set `$env:DATABASE_URL = "postgresql+psycopg2://exam:<password>@localhost:5432/exam"` in the backend PowerShell terminal before starting the API.

## Optional: Gemini scoring

The mock scorer never makes network calls. To use Gemini, add your key to the root `.env` and set:

```dotenv
LLM_PROVIDER=gemini
GEMINI_API_KEY=your-key
GEMINI_MODEL=gemini-3.8-flash
```

Restart the backend after changing the environment. If `.env` already sets a different `GEMINI_MODEL`, update that value too. `gemini-2.0-flash` was shut down on June 1, 2026; `gemini-3.8-flash` is the current default. The API sends teacher-provided notes and student answers to Google's Gemini service for concept extraction, question generation, and grading. Without notes, Gemini evaluates teacher-written questions using general knowledge, which is not independently verified. Do not enable this for sensitive notes or answers unless that external processing is acceptable. Invalid model output is rejected with HTTP 502 rather than being silently presented as an AI grade.

## Tests and labelled comparison

Run backend unit and API integration tests from `backend`:

```powershell
python -m pytest -q
```

Run the small labelled-answer comparison from the same directory:

```powershell
$env:LLM_PROVIDER = "gemini"
$env:GEMINI_API_KEY = "your-key"
python -m scripts.evaluate
```

The script reports mean absolute error and Pearson correlation for both the active scorer and keyword baseline against `sample_data/evaluation_answers.json`. The dataset is intentionally small and illustrative, not a statistically representative benchmark. With `LLM_PROVIDER=mock`, the script prints a warning: those lexical mock scores are not semantic evaluation evidence.

## Troubleshooting

- **Frontend cannot reach the API:** verify Uvicorn is running on port 8000 and `.env.local` contains `NEXT_PUBLIC_API_URL=http://localhost:8000/api`.
- **PostgreSQL connection refused:** start Docker Desktop and run `docker compose ps`; confirm the API terminal has the PostgreSQL `DATABASE_URL`.
- **Gemini returns an error:** verify the API key, model name, network access, and provider quota. The app will not relabel a baseline score as an LLM score when Gemini output fails validation.
- **Want a clean local reset:** stop the backend and remove only `backend\app.db` to clear the SQLite development data. For PostgreSQL, consult the warning above before deleting its Docker volume.

## Current scope and production caveats

This is a local-use prototype: it has no authentication or authorization, stores learner answers as plain database records, uses synchronous LLM calls, and creates tables with SQLAlchemy `create_all` rather than database migrations. Do not expose it publicly or put sensitive learner data into it without adding access controls, privacy review, migrations, and operational safeguards.
