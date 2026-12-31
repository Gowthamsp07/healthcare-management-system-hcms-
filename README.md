# GM Care

**Care, connected.** A clean, lightweight workspace for coordinating the people, teams, appointments, rooms, medications, and procedures behind a clinic.

This project pairs a Flask REST API and SQLite database with a responsive web dashboard. It grew from a database coursework project and keeps the original CRUD resources and schema while giving the experience a more considered, modern identity.

## What you can explore

- A responsive clinic overview with live counts from the API
- A private assistant that summarizes live data across all ten tables, cites its sources, and can draft appointment and care assignments
- Patient, doctor, nurse, appointment, department, medication, procedure, room, prescription, and care journey screens
- REST endpoints for the project’s core records
- SQLite relationships and foreign key constraints
- A Vercel serverless entry point for hosting

## Run locally

Python 3.10 or newer is recommended.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python seed_demo.py
python app.py
```

Open [http://127.0.0.1:5000](http://127.0.0.1:5000). `seed_demo.py` adds 568 fictional sample records to the bundled SQLite database and stops if patient rows already exist. The names look natural, while insurance references and contact details remain clearly synthetic. Use `python seed_demo.py --refresh` to replace old numbered labels and roll seeded dates forward without removing records. Do not put real patient data in a public demo.

The public demo starts without a sign-in and uses only the fictional sample database. The downloaded legacy database stays on your computer and is not opened automatically or bundled on Vercel. To opt in to local read-only retrieval from that database, set `LEGACY_DATABASE_PATH`; this turns sign-in on so those records stay protected.

For an authenticated local session with the legacy database enabled, set PowerShell environment variables before starting Flask:

```powershell
$env:APP_USERNAME = 'gmcare-local'
$env:LEGACY_DATABASE_PATH = (Resolve-Path 'srm (2)/srm/updated_database.db').Path
$env:SESSION_SECRET = python -c "import secrets; print(secrets.token_urlsafe(48))"
$env:APP_PASSWORD_HASH = python -c "from getpass import getpass; from werkzeug.security import generate_password_hash; print(generate_password_hash(getpass()))"
python app.py
```

## Deploy on Vercel

1. In Vercel, choose **Add New → Project**, import `Gowthamsp07/healthcare-management-system-hcms-`, and keep the project root at the repository root.
2. The public fictional demo does not require sign-in. To make the deployment private, set `APP_AUTH_REQUIRED=1` and add these environment variables in **Project Settings → Environment Variables**:
   - `SESSION_SECRET`: a unique random secret. Generate one with `python -c "import secrets; print(secrets.token_urlsafe(48))"`.
   - `APP_USERNAME`: the sign-in name for the private demo.
   - `APP_PASSWORD_HASH`: a Werkzeug password hash. Generate it locally with `python -c "from getpass import getpass; from werkzeug.security import generate_password_hash; print(generate_password_hash(getpass()))"` and keep the result out of Git.
3. Deploy. Vercel detects the Flask app in `app.py`, installs `requirements.txt`, and serves files from `public/` through its CDN.

When authentication is enabled, passwords are checked against a hash, sign-in attempts are throttled, cookies are HTTP-only and secure on Vercel, cross-origin writes are rejected, and security headers are set. The public demo contains fictional records only. Static assets are served from `public/` and no longer wait for third-party font or JavaScript CDNs.

## GM Care assistant

The floating **AI Bot** uses retrieval-augmented generation over live relational data. It reads records from all ten tables, applies BM25 ranking, and returns grounded snippets with source-table citations. Summary and count questions use direct aggregate SQL. Natural-language scheduling can resolve demo patient and doctor names and dates such as “tomorrow” or “next Tuesday”; it drafts the appointment and waits for confirmation before writing.

For semantic reranking and natural-language generation, configure an OpenAI-compatible provider in the Vercel environment:

- `RAG_API_KEY`: provider API key
- `RAG_API_BASE`: provider API base URL (defaults to `https://api.openai.com/v1`)
- `RAG_EMBEDDING_MODEL`: defaults to `text-embedding-3-small`
- `RAG_CHAT_MODEL`: defaults to `gpt-4.1-mini`
- `RAG_EXTERNAL_DATA_APPROVED`: set to `1` only after approving the data flow

With the approval flag enabled, the bot sends the user’s question and up to 80 BM25 candidate snippets to the configured provider for embedding rerank, then sends the top eight snippets for answer generation. If the local legacy database is connected, its matching snippets can be included in that provider request. The UI shows proposed appointment and care changes and requires a human click before any database write. Without those provider settings, the bot stays local and uses BM25 retrieval plus SQL-backed summaries; it does not send data outside the app. Successful writes refresh open GM Care tabs in the same browser and reload the current screen so counts and tables query the latest database state.

The assistant supports operational scheduling and assignments only. It does not delete records or make medication, diagnosis, or treatment decisions. Its answers are operational context, not medical advice.

The SQLite demo database is copied to `/tmp` on Vercel so a function can accept writes, but that storage is temporary and can reset when an instance restarts. For persistent hosted writes, move the database to a managed service such as Neon or Supabase and configure its connection using Vercel environment variables.

## API overview

| Resource | Collection | Single record |
| --- | --- | --- |
| Patients | `/patient` | `/patient/<id>` |
| Doctors | `/doctor` | `/doctor/<id>` |
| Appointments | `/appointment` | `/appointment/<id>` |
| Departments | `/department` | `/department/<department_id>` |
| Nurses | `/nurse` | `/nurse/<id>` |
| Medications | `/medication` | `/medication/<code>` |
| Rooms | `/room` | `/room/<room_no>` |
| Procedures | `/procedure` | `/procedure/<code>` |
| Prescriptions | `/prescribes` | — |
| Care journeys | `/undergoes` | — |
| Summary counts | `/common` | — |

## Project layout

```text
app.py                 Flask app and API routes
api/index.py           Vercel Python entry point
package/               REST resources and SQLite model
config.json            Local database configuration
updated_database       Bundled SQLite database
public/                CDN-served dashboard, screens, scripts, and assets
vercel.json            Vercel routing and build configuration
requirements.txt       Python dependencies
seed_demo.py           Reproducible fictional sample data generator
```

## Stack

Python · Flask · Flask-RESTful · SQLite · HTML · CSS · JavaScript · Vercel

