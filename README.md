<div align="center">

<img src="docs/img/interviewmirror.svg" width="76" height="76" alt="" />

# InterviewMirror AI

**Practise a technical interview in English, Hindi or Telugu.**<br />
Answer aloud, check what the interviewer heard, and see which parts of your explanation need work.

[Get started](#get-started) · [First interview](#your-first-voice-interview) · [Screening](#screening-and-scheduling) · [Troubleshooting](#troubleshooting) · [Developer guide](#developer-guide)

[![Tests](https://github.com/AnanthKumar1810/Interview-mirror-ai/actions/workflows/tests.yml/badge.svg?branch=feature%2Fvoice-screening-and-benchmarks)](https://github.com/AnanthKumar1810/Interview-mirror-ai/actions/workflows/tests.yml?query=branch%3Afeature%2Fvoice-screening-and-benchmarks)
![Python](https://img.shields.io/badge/Python-3.11–3.13-336998)
![Node](https://img.shields.io/badge/Node.js-22%20or%2024-267254)
![Interface](https://img.shields.io/badge/React%20%2B%20FastAPI-WebSocket-0b7668)

</div>

> **First visit?** [Try the voice timing demo](#try-the-voice-lab) in a browser without installing anything. To get feedback on your own answer without an API key, follow the [typed walkthrough](#try-a-typed-answer).

## Get started

For everything except Voice lab, [get the project](#get-the-project) first. Then pick one path.

| I want to… | Start here | What I need |
| --- | --- | --- |
| See how the interviewer handles a pause | [Voice lab](#try-the-voice-lab) | Browser only |
| Get feedback on a written answer | [Python backend](#run-with-python-and-node), then [typed walkthrough](#try-a-typed-answer) | Python only, no key |
| Practise a spoken interview | [Docker Compose](#run-with-docker) or [manual setup](#run-with-python-and-node) | Gnani Prisma and Timbre access, microphone |
| Save my availability and book an interview | [Screening workbench](#screening-and-scheduling) | Python, local account, no key for typed use |
| Experiment with WebRTC | [LiveKit setup](#optional-livekit-webrtc) | Gnani, a LiveKit server, a worker |
| Test accuracy, interruptions or concurrency | [Run the checks](#test-and-measure) | Offline tests first, then a device for acoustic measurements |

**What you can do without credentials.** Explore the setup screens, run the scripted replay, submit typed answers through the API, use the authenticated typed workbench and run offline tests. The main React interview requires live speech credentials. A local language model is optional.

<p align="center">
  <img src="docs/img/interview-setup.png" width="940" alt="Interview setup showing three interview lengths, Standard voice, LiveKit WebRTC and the adaptive pause selector" />
  <br /><sub>The Format step of the React app. Start with Quick Practice and Standard voice.</sub>
</p>

### Try the voice lab

Imagine answering “Why did you introduce a message queue?”

> “We added a queue because…”<br />
> *You stop for a moment to find the right words.*<br />
> “…requests arrived faster than the workers could process them.”

The second half is the reason for your decision. A coach that moves on too early never hears it.

1. Open [voice-lab.html on GitHub](https://github.com/AnanthKumar1810/Interview-mirror-ai/blob/421dfdedfaa9ee6089caaff34bcd1284f44fa728/frontend/public/voice-lab.html). Use **Download raw file**, then open the saved HTML in a browser. This standalone demo lives at a separate, pinned revision.
2. Under **Turn timing**, leave the pause at **1,800 ms** and choose **Resumed partial**. Watch when the first timer is cancelled.
3. Try **Long thinking pause**. Increase the delay until the candidate can finish, then try a normal answer with the same setting. Notice how long the interviewer waits.

![A synthetic replay showing how restarting the timer lets the speaker finish](docs/img/turn-replay.svg)

The slider changes only the replay. The app has its own pause selector.

## Get the project

Use the feature branch below for the screening workbench, device benchmark and pause controls. If you already have the repository, use the second set of commands.

```bash
git clone --branch feature/voice-screening-and-benchmarks https://github.com/AnanthKumar1810/Interview-mirror-ai.git
cd Interview-mirror-ai
```

<details>
<summary>Already cloned the repository?</summary>

Run these commands inside the checkout. Check for local edits first and save any work you want to keep before switching.

```bash
git status --short
git fetch origin
git switch feature/voice-screening-and-benchmarks
git pull --ff-only
```

If you cloned only one branch, fetch this one explicitly with `git fetch origin feature/voice-screening-and-benchmarks:refs/remotes/origin/feature/voice-screening-and-benchmarks` before switching.

</details>

<details>
<summary>Prefer a ZIP download?</summary>

[Download this branch as a ZIP](https://github.com/AnanthKumar1810/Interview-mirror-ai/archive/refs/heads/feature/voice-screening-and-benchmarks.zip). Extract it and open a terminal inside the folder containing `main.py`, `docker-compose.yml` and `frontend/`. This is the **repository root** used throughout the guide.

</details>

### Configure speech if you need it

Skip this step for typed practice. For voice, obtain a Gnani API key with **both** Prisma streaming speech recognition and Timbre speech synthesis enabled. Provider usage can cost credits.

Create a local configuration file once. The commands preserve an existing file.

**Windows PowerShell**

```powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
```

**macOS or Linux**

```bash
test -f .env || cp .env.example .env
nano .env
```

Set `GNANI_API_KEY` in the root `.env` and save. Leave the other values at their defaults for your first voice interview. Keep keys out of screenshots, commits and the frontend. Restart the backend after a change.

## Run with Docker

Use this path for the standard guest app. You need Git or the ZIP download and Docker with the Compose plugin. Python and Node run inside the containers.

```bash
docker compose version
docker compose up --build -d
docker compose ps
```

Wait for the backend to become **healthy** and the frontend to start. The first build downloads dependencies.

| Open | What you should see |
| --- | --- |
| [http://127.0.0.1:8082](http://127.0.0.1:8082/) | InterviewMirror home page |
| [http://127.0.0.1:8082/app/new](http://127.0.0.1:8082/app/new) | New interview wizard |
| [http://127.0.0.1:8002/api/health](http://127.0.0.1:8002/api/health) | JSON with `status` set to `ok` |
| [http://127.0.0.1:8002/api/docs](http://127.0.0.1:8002/api/docs) | Interactive API documentation |

The backend root redirects to the frontend. A health response with `provider_configured: true` means a key is present. A successful spoken turn is the check for provider access.

```bash
# Inspect startup failures. Press Ctrl+C to stop following logs.
docker compose logs --tail=80 -f backend frontend

# After editing the speech key
docker compose up -d --force-recreate backend

# Stop the stack and retain the SQLite volume
docker compose down
```

The supplied [Compose file](docker-compose.yml) binds both ports to loopback, sets `IM_AUTH_REQUIRED=false` and passes the Gnani key to the backend. Other optional settings in the host `.env` are not automatically injected. Use the native instructions for the authenticated workbench and RTC worker. Avoid `down -v` unless you intend to delete stored interviews.

## Run with Python and Node

Use this path for development or a Python-only trial. Stop Docker first if it occupies ports 8002 and 8082.

| Component | Recommended starting point | Check |
| --- | --- | --- |
| Backend | Python 3.12. CI also exercises 3.11 and 3.13 | `py -3.12 --version` on Windows or `python3 --version` elsewhere |
| React app | Node.js 22 with npm, or Node.js 24 | `node --version` and `npm --version` |
| Voice | A current browser with microphone access | Use loopback locally or HTTPS on a remote host |

### Start FastAPI in terminal 1

Start in the repository root. Calling the virtual environment interpreter directly avoids PowerShell activation issues.

**Windows PowerShell**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8002
```

**macOS or Linux**

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m uvicorn main:app --host 127.0.0.1 --port 8002
```

Keep this terminal open. Visit [health](http://127.0.0.1:8002/api/health). With no key, expect `"mode": "mock"`. You can now [submit a typed answer](#try-a-typed-answer) without starting Node.

### Start React in terminal 2

Open another terminal in the repository root.

```bash
cd frontend
npm ci
npm run dev -- --host 127.0.0.1 --port 8082 --strictPort
```

Open [the app](http://127.0.0.1:8082/). Vite forwards `/api` and `/ws` to the backend. If the page loads but interviews fail, open [the proxied health check](http://127.0.0.1:8082/api/health) and compare it with the direct backend response.

Press **Ctrl+C** in each terminal to stop. On subsequent runs, repeat only the server commands unless dependencies changed. The older PowerShell launchers use different ports. Keep both terminals on this guide’s port pair.

## Try a typed answer

With the guest backend running, open [API docs](http://127.0.0.1:8002/api/docs). Expand each endpoint, choose **Try it out**, edit the JSON and select **Execute**.

1. **POST `/api/session`** starts a software engineering interview.

   ```json
   {"track": "software", "language": "en-IN"}
   ```

   Copy the returned `session_id`. The opening question asks you to describe a difficult bug and how you found the root cause.

2. **POST `/api/answer`** saves one answer. Replace the example ID with your own.

   ```json
   {
     "session_id": "PASTE_SESSION_ID_HERE",
     "text": "I reproduced a duplicate invoice bug by retrying a timed-out request. The trace showed two inserts for the same order. I added an idempotency key and a regression test that sends the request twice."
   }
   ```

3. Look for `answered: 1`, `feedback` and `next_question`. Answer twice more with the same ID for a complete three-question session.
4. **GET `/api/report/{session_id}`** shows the transcript, dimension scores and review priorities. You can check it after the first answer.
5. **DELETE `/api/session/{session_id}`** removes that test session if you no longer need it.

<details>
<summary>Run the same example from PowerShell</summary>

```powershell
$api = "http://127.0.0.1:8002/api"
$session = Invoke-RestMethod -Method Post -Uri "$api/session" -ContentType "application/json" -Body '{"track":"software","language":"en-IN"}'
$session.question
$body = @{session_id=$session.session_id; text="I reproduced a duplicate invoice, traced both inserts, added an idempotency key and wrote a retry test."} | ConvertTo-Json
$answer = Invoke-RestMethod -Method Post -Uri "$api/answer" -ContentType "application/json" -Body $body
$answer.feedback
$answer.next_question
Invoke-RestMethod -Uri "$api/report/$($session.session_id)"
```

</details>

## Your first voice interview

1. Select **Start practising**. For a short trial, choose **Software Engineering** and **English**. The other tracks are AI / Machine Learning and Agentic AI. Hindi and Telugu are available too.
2. Under **Format**, choose **Quick Practice** (three questions), **Standard voice** and **Adaptive**. The WebSocket path also supports five and seven questions.
3. Continue to **Personalise**. Leave the résumé and GitHub fields empty for the first test. Select **Start interview** and allow microphone access when prompted.
4. Listen to the first question. Say “Can you repeat the question?” The coach should repeat it without counting that request as your answer.
5. Give one concrete example. Pause briefly halfway through, then finish. Check that the last few words appear in the transcript before the next question.
6. Open your report. If the transcript missed the result of your experiment, check recognition and timing before interpreting the feedback.

### Choose how long the coach waits

| Standard voice setting | Delay after a segment | Useful when |
| --- | --- | --- |
| **Adaptive** | Typically 1.5 s, extended to 2.2 s after recognised connectors or shortened to 1.2 s for long punctuated answers | You want room to think mid-sentence |
| **Quick** | 0.6 s | You answer in short phrases and want to compare cutoffs |
| **Fixed** | 1.8 s | You need a repeatable baseline |

These are pause windows. The time until you hear the next question also includes speech recognition, answer processing, synthesis and playback.

### Personalise the questions

- **Résumé** — Use a text-based PDF or DOCX up to 5 MB. The extractor reads the first 20 PDF pages and caps extracted text at 50,000 characters. For a scanned document, paste selected highlights.
- **GitHub** — Supply a public repository such as `owner/project`. The service reads GitHub metadata. A repository name alone does not establish what you personally built.
- **Optional controls** — The React setup exposes noise comparison and Gemini preferences. In this revision the standard browser client omits `noise_eval_enabled` and `allow_gemini` from its outgoing session message. Do not assume either experiment ran just because the control was selected.

## Screening and scheduling

The [screening workbench](docs/VOICE_SCREENING.md) is a separate, signed-in page served by FastAPI. Use it to turn an answered interview into a reviewable summary, remember availability and reserve a time. It runs without the React server.

### Start a private local demo

Use a fresh terminal in the repository root with the virtual environment from [the Python setup](#start-fastapi-in-terminal-1). Stop the previous backend first. These examples create three future demo times at 10:00 UTC (3:30 pm IST), use a separate database and generate a temporary signing key.

**Windows PowerShell**

```powershell
$py = ".\.venv\Scripts\python.exe"
$env:IM_AUTH_REQUIRED = "true"
$env:IM_JWT_SECRET = (& $py -c "import secrets; print(secrets.token_urlsafe(48))")
$env:IM_DATABASE_PATH = ".data/screening-demo.sqlite3"
$env:IM_SCREEN_SLOTS = ((1,2,3 | ForEach-Object { [DateTime]::UtcNow.AddDays($_).ToString("yyyy-MM-dd'T'10:00'Z'") }) -join ",")
& $py -m uvicorn main:app --host 127.0.0.1 --port 8002
```

**macOS or Linux**

```bash
export IM_AUTH_REQUIRED=true
export IM_JWT_SECRET="$(.venv/bin/python -c 'import secrets; print(secrets.token_urlsafe(48))')"
export IM_DATABASE_PATH=.data/screening-demo.sqlite3
export IM_SCREEN_SLOTS="$(.venv/bin/python -c 'from datetime import datetime,timezone,timedelta; print(",".join((datetime.now(timezone.utc)+timedelta(days=i)).strftime("%Y-%m-%dT10:00Z") for i in (1,2,3)))')"
.venv/bin/python -m uvicorn main:app --host 127.0.0.1 --port 8002
```

Open **[the workbench](http://127.0.0.1:8002/api/screening/workbench)**. Create a test account with an email address and a unique password of at least 12 characters. Regenerating the signing key invalidates old tokens. Sign in again if needed.

### Walk through a booking

1. Expand **Try a new typed screening**. Start a session and save an answer such as “I built a Python API with FastAPI and tested retries.”
2. Pick that session. Enter “Weekdays after 6 pm IST”, review the consent text and select **Save screening**.
3. Check the summary. The detector looks for known skill names. It can pick up “Java” in “I have never used Java”. Treat mentions as prompts for a conversation.
4. Choose a time and confirm. Download the calendar file to import the 30-minute event. Choose another available time to reschedule. Only one booking can occupy a slot in the shared calendar.
5. Sign out and back in. The workbench should ask whether the previous availability is still correct. Delete the screening to forget that preference and release its slot.

<details>
<summary>See the mobile booking screen with sample data</summary>

<img src="docs/img/screening-workbench.png" width="390" alt="Authenticated screening page showing a sample Python and FastAPI answer, saved availability, booking and export review" />

</details>

**Switching back to guest practice** — Stop the workbench and close its terminal. Start the standard backend in a fresh terminal with the original guest settings. The React demo does not sign in to this workbench.

### Optional phone and CRM connections

| Integration | Configure on the server | What triggers it |
| --- | --- | --- |
| Calendar | `IM_SCREEN_SLOTS` as comma-separated UTC times, e.g. `YYYY-MM-DDTHH:00Z` or `YYYY-MM-DDTHH:30Z` | Confirm a slot, then import the downloaded ICS file. No automatic calendar sync. |
| CRM | HTTPS `IM_CRM_WEBHOOK` and `IM_CRM_TOKEN` | Review the exact payload and confirm the export. The receiver must handle repeat delivery of the same version. |
| Twilio | Install `requirements-screening.txt`. Configure the account, caller number, HTTPS callback origin and allowlist using the [operator guide](docs/VOICE_SCREENING.md#optional-external-integrations). | An operator initiates one call after checking the number and obtaining permission. Calls can incur charges. |

The phone flow collects consent, spoken skills, availability and a keypad slot selection in English. It uses Twilio prompts, separate from the multilingual WebSocket interview. You can test signed callbacks and CRM retries offline with `python -m pytest -q tests/test_screening.py` after installing the development requirements.

## How it works

```mermaid
flowchart TD
    A["Browser microphone"] --> B{"Voice connection"}
    B -->|Standard| C["FastAPI WebSocket"]
    B -->|WebRTC| D["LiveKit room and worker"]
    C --> E["Gnani Prisma transcript"]
    D --> E
    E --> F{"Turn complete?"}
    F -->|Speaker resumes| E
    F -->|Yes| G{"What did the speaker ask?"}
    G -->|Repeat or clarify| H["Keep the current question"]
    G -->|Answer| I["Evaluate transcript and save feedback"]
    I --> J["SQLite session and report"]
    I -->|More questions| K["Choose a follow-up"]
    H --> L["Gnani Timbre voice"]
    K --> L
    L --> M["Browser playback"]
```

**When you speak over the coach**, the standard browser client checks microphone energy against a noise estimate and compares it with recent playback. After three consecutive qualifying frames, it stops playback, signals an interruption and forwards the buffered onset. At 32 ms per frame, that preserves about 96 ms of microphone input. This is a buffer length, not a measured interruption latency.

**When you pause**, the WebSocket handler waits for a final transcript segment. Resumed speech or a new partial can cancel the pending commit. An unfinished partial can trigger a request to repeat the last phrase. The interviewer can still cut off a thought if your pause exceeds the selected window.

**When you review feedback**, start with the transcript. The standard practice rubric allocates up to 25 points for relevance, 35 for technical coverage, 20 for clarity and 20 for evidence. For example, “I fixed it” gives less evidence than a reproduction, trace, fix and regression test. The scores are uncalibrated coaching guidance. Do not use them to rank applicants.

## Optional LiveKit WebRTC

Start with working standard voice access. Use native setup for this path and [activate the virtual environment](#test-and-measure) in the worker terminal. The Docker demo does not launch an RTC worker.

1. Run `npm ci` in `frontend/` if you have not already.
2. In the root `.env`, set `IM_LIVEKIT_ENABLED=true`, `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET` and `GNANI_API_KEY`. Keep secrets on the server.
3. Restart FastAPI and React. In another terminal at the root, use the same Python environment and database path as FastAPI.

   ```bash
   python -m pip install -r requirements-livekit.txt
   python rtc_agent.py download-files
   python rtc_agent.py dev
   ```

4. Under **Format**, select **LiveKit WebRTC (experimental)**. This path uses three questions. English and Hindi use semantic turn detection. Telugu uses voice activity detection.
5. If the room opens but stays silent, confirm the worker registered with the same LiveKit project as the backend. Check [RTC setup](docs/RTC_LIVEKIT.md) and [turn diagnostics](docs/RTC_TURN_TAKING_LAB.md).

## Configuration reference

Start with [the example environment file](.env.example). Copy only the settings you need. The screening variables are described [above](#optional-phone-and-crm-connections) and can be added to the native backend environment.

| Setting | Default or purpose |
| --- | --- |
| `GNANI_API_KEY` | Empty. Required for live Prisma and Timbre speech. |
| `IM_BACKEND_ORIGIN` | Vite proxy target, normally `http://127.0.0.1:8002`. Set in the **frontend process** if you move the backend. |
| `IM_FRONTEND_ORIGIN` | Backend root redirect, normally `http://127.0.0.1:8082`. |
| `IM_DATABASE_PATH` | Native SQLite location, normally `.data/interviewmirror.sqlite3`. Use different files for guest and authenticated demos. |
| `IM_SESSION_TTL_SECONDS` | REST sessions default to 86,400 seconds. The WebSocket store creates sessions with a one-day lifetime. |
| `IM_PROVIDER_CALLS_PER_MINUTE` | Default 60 for routes using the process-local provider budget. This is not a distributed billing limit. |
| `IM_AUTH_REQUIRED`, `IM_JWT_SECRET` | Guest mode is the local default. Authentication needs a random secret of at least 32 characters. |
| `IM_ENV` | Local development by default. Read the [deployment checklist](docs/DEPLOYMENT_AND_SECURITY.md) before exposing any service. |
| `GITHUB_TOKEN`, `GEMINI_API_KEY` | Optional server-side GitHub metadata and question refinement. Avoid granting access to private repositories for a public demo. |
| `OLLAMA_MODEL`, `OLLAMA_BASE_URL` | Optional local coaching experiments. The default Ollama URL is `http://127.0.0.1:11434`. Standard practice works without Ollama. |
| `IM_KV_CACHE_URL` | Optional dedicated llama.cpp server for [local prefix reuse](docs/KV_CACHE.md). Disabled by default. |

## What leaves your computer

| Action | Where the data goes |
| --- | --- |
| Scripted replay or offline tests | Runs locally after dependencies or demo files are downloaded. Use synthetic inputs. |
| Typed practice with default local settings | Answers and feedback are stored in SQLite. The React app also keeps local state in browser storage. |
| Spoken interview | Microphone audio goes to Gnani for recognition. The interviewer’s text goes to speech synthesis. WebRTC also transports audio through LiveKit. |
| Upload résumé | The backend extracts text in memory. Derived personalisation details can appear in stored session data. Remove private details before uploading. |
| Enter a GitHub profile or repository | The backend can request public metadata from GitHub. Optional Gemini refinement can send selected profile details to Gemini when enabled on a supported path. |
| Save screening | One record per account retains availability, skill mentions and booking details for up to 30 days. Expired records are removed during later screening operations. |
| Confirm CRM export or authorise a phone call | The configured CRM receives the reviewed summary. Twilio handles the phone workflow. Deleting a local record does not erase external copies. |

Keep the guest app on loopback. Treat session IDs and transcripts as private. Use the session deletion endpoint for interview history and the workbench deletion control for screening data. Clearing browser storage alone leaves the backend database intact. See [authentication and storage](docs/AUTH_AND_STORAGE.md).

## Test and measure

From the repository root, select the virtual environment created earlier. Use a clean test configuration without live credentials.

```powershell
# Windows PowerShell
.\.venv\Scripts\Activate.ps1
```

```bash
# macOS or Linux
source .venv/bin/activate
```

If PowerShell blocks activation, use `.\.venv\Scripts\python.exe` in place of `python` in the commands below.

### Offline checks

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
python -m eval_harness.rtc_turn_replay
python -m eval_harness.ws_load --sessions 8
node --test tests/voice_client.test.cjs
```

For optional RTC adapter tests, install `requirements-livekit.txt` as well. The load harness runs three turns per session through the application with simulated speech. Eight completed sessions should yield **24 verified answers**.

<details>
<summary>Frontend, browser and build checks</summary>

Run the browser test from the root with port 18762 free. It starts an isolated backend and uses a simulated microphone and speech providers.

```bash
python -m pip install playwright
python -m playwright install chromium
python -m eval_harness.screening_browser
```

Run the React checks in the frontend directory.

```bash
cd frontend
npm ci
npm test
npx tsc --noEmit
npm run lint
npm run build
```

</details>

### What the results mean

| Evidence | Observed result | Scope |
| --- | --- | --- |
| [Voice lab](#try-the-voice-lab), eight scripted turns at 1,800 ms | Waiting for speech-end captured 2 complete answers, cut off 2 and missed 4. The cancellable timer captured 6, cut off 1 and missed 1. | Synthetic event replay |
| [Concurrent session harness](eval_harness/ws_load.py) | 32 sessions completed with 96 answers checked for missing, duplicated or mixed content. | Local application test with simulated STT and TTS |
| [Recognition study](docs/ENGINEERING_ASR_EVALUATION_2026-11-13.md) | Compared two Prisma versions on 24 Hindi and Telugu clips and documented retries and failures. | Read speech, separate from conversational microphone tests |

### Real-device benchmark

Create a fresh trial plan for each device, noise condition, transport and pause policy. The example prepares **120 trials** across English, Hindi and Telugu. Replace the device and network labels with your actual setup.

```bash
python -m eval_harness.device_benchmark.benchmark prepare --out .data/device-bench/ws-quiet-01 --path ws --policy fixed --condition quiet --speaker S01 --device "Laptop microphone and speakers" --network "Home Wi-Fi" --repeats 5 --seed 1810
```

Choose **Fixed** in the UI to match that plan. Read the [recording and annotation protocol](eval_harness/device_benchmark/README.md) before recording. Capture both voices on one timeline, fill in `observations.csv`, and label failures. Keep recordings private.

```bash
python -m eval_harness.device_benchmark.benchmark score --run .data/device-bench/ws-quiet-01
```

Read `summary.json` for per-language word and character error rates, premature turns, missed interruptions and response percentiles. Exit code 2 means an incomplete or failed gate. The proposed targets include response p50 below 800 ms, p95 below 1,500 ms and interruption p95 below 250 ms. **The fixed 1,800 ms pause alone exceeds the response budget.** Use it as a baseline. Compare Quick and Adaptive in separate runs and inspect lost words alongside latency.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| The site does not open on 8002 | The UI runs on **8082**. Check `/api/health` on 8002 and confirm the frontend is running separately. |
| Docker shows an unhealthy backend | Run `docker compose logs --tail=80 backend` from the project root. Check for a port conflict, a failed installation or a database permission error. |
| `ModuleNotFoundError` after installing packages | Run `python -c "import sys; print(sys.executable)"`. Install requirements with that same interpreter using `python -m pip`. |
| Voice says credentials are missing | Check the root `.env`, restart the backend and inspect `/api/health`. Under Compose, recreate the backend. A configured key can still lack streaming access. |
| Health works but the interview disconnects | Check the browser Network panel for `/ws/interview`. Confirm the frontend proxy reaches the same backend and any reverse proxy supports WebSocket upgrades. |
| No microphone prompt | Check browser site permissions and the operating system’s microphone controls. Use localhost on the same machine or a secure origin. |
| The coach cuts you off | Switch Quick to Adaptive or Fixed. Compare the transcript with your last spoken words. Test in a quiet room before changing the timing. |
| The coach interrupts itself | Try headphones and reduce speaker volume. The playback comparison can miss distorted echoes or mistake sustained noise for speech. |
| Development console says `RealtimeInterviewClient` was already declared | This can occur when the setup screen preloads the script twice. Check whether `window.RealtimeInterviewClient` exists and note the steps if startup fails. |
| Screening asks for authentication | Use the native [workbench setup](#screening-and-scheduling). The included guest Compose stack explicitly disables authentication. |
| No appointment times appear | Check that the UTC slots are in the future, unbooked, on a half hour and end before the screening expires. Restart after editing the settings. |
| A booking or export returns 409 | Refresh and inspect the latest version. Another request may have changed the record or reserved the slot. |
| A PDF yields no text | Use a selectable-text PDF, DOCX, or paste a short project description. Scanned images need OCR first. |

## Developer guide

| To change… | Start with… |
| --- | --- |
| Setup screens, interview and reports | [React routes](frontend/src/routes) and [browser state](frontend/src/lib/im/store.ts) |
| Microphone capture and playback | [AudioWorklet](frontend/public/audio-worklet.js), [browser client](frontend/public/realtime-client.js) and [React transport](frontend/src/lib/im/realtime.ts) |
| WebSocket turn handling | [Router](ws_router.py), [message definitions](ws_protocol.py) and [turn regressions](tests/test_handsfree_turn_regressions.py) |
| Questions and follow-ups | [Question bank](coach.py), [state machine](interview_state.py), [adaptive prompts](adaptive.py) and [dialogue policy](conversational_engine.py) |
| Scoring and evaluation | [Rubric](robust_evaluation.py), [evaluation workbench](docs/EVALUATION_WORKBENCH_2026-11-26.md) and [test workflow](.github/workflows/tests.yml) |
| Accounts and persistence | [FastAPI entry point](main.py), [authentication](auth_service.py) and [SQLite](storage.py) |
| Scheduling, CRM and calls | [Workbench UI](static/screening.html), [screening API](recruiting.py), [phone adapter](screening_phone.py) and [tests](tests/test_screening.py) |
| WebRTC | [Agent worker](rtc_agent.py), [turn policy](rtc_policy.py) and [RTC experiments](docs/RTC_TURN_TAKING_LAB.md) |

For a bug report, include the operating system, browser, language, voice connection, pause setting, expected behaviour and a minimal reproduction using invented answers. Remove tokens, names and transcripts. For a code change, add a regression test and state which checks used simulated providers.

[Architecture](docs/ARCHITECTURE.md) · [Streaming protocol](docs/STREAMING_PROTOCOL.md) · [Voice debugging notes](docs/LIVE_TURN_FIX_2026-11-14.md) · [Security checklist](docs/DEPLOYMENT_AND_SECURITY.md) · [Changelog](docs/IMPLEMENTATION_CHANGELOG.md)
