# Voice and screening review

## Try the local workbench on Windows

Use a clean extraction of the source folder with Python 3.12. The commands below use a dedicated local database and a temporary signing key. The sample slots are for a demo. Running these commands again rotates the key and invalidates old login tokens. Avoid loading a real .env for the offline demo.

```powershell
py -3.12 -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r requirements-dev.txt
$env:IM_AUTH_REQUIRED = "true"
$env:IM_JWT_SECRET = (& $py -c "import secrets; print(secrets.token_urlsafe(48))")
$env:IM_DATABASE_PATH = ".data/screening-demo.sqlite3"
$env:IM_SCREEN_SLOTS = ((1,2,3 | ForEach-Object { [DateTime]::UtcNow.AddDays($_).ToString("yyyy-MM-dd'T'10:00'Z'") }) -join ",")
& $py -m uvicorn main:app --host 127.0.0.1 --port 8002
```

Open [the screening page](http://127.0.0.1:8002/api/screening/workbench). Create a disposable account with a test email and a unique password of at least 12 characters. The separate workbench uses account authentication. The original React demo assumes anonymous access, so run that demo separately with its normal configuration and a different database.

1. Choose **Try a new typed screening**, start a session and answer with a sentence mentioning Python and FastAPI. Saving an answer puts it in interview history.
2. Enter availability with a time zone. Check consent and save. Inspect the detected skill names. These are literal mentions from a small vocabulary and may include negations. They should never be used for automated hiring decisions.
3. Confirm a time and download the calendar file. Choose another slot to reschedule. One operator calendar is shared per database. Slot starts must be UTC at minute 00 or 30. Reservations last 30 minutes. A reschedule preserves the calendar UID and increments the sequence. The download does not update Google Calendar or send invitations automatically.
4. Sign out and back in. The prior availability prompt should reappear. Each account has one screening record. A new save replaces the skill list and availability, preserving the appointment and original expiration. The record expires after 30 days and is purged on a subsequent screening operation. Delete it to release the booking. Interview history and previous CRM exports have separate lifecycles. Account deletion cascades to local screening data.
5. For live voice only, configure GNANI_API_KEY on the backend before startup, give audio consent and select English, Hindi or Telugu. The workbench uses adaptive WebSocket timing. On a completed turn, end the voice session and select the newly answered interview. The regular React setup offers adaptive, 600 ms and 1800 ms pauses. Browser echo cancellation and noise suppression depend on device support. The extra echo check compares delayed playback samples and can miss distorted or very short echoes. Three loud frames can still be triggered by sustained noise.

## Optional external integrations

These are disabled without configuration. A public service needs a separate deployment review, HTTPS, access controls, rate limits, restricted logs and secret management. Keep tokens out of source control. Use only test data during initial setup.

- CRM export sends only the reviewed screening payload to IM_CRM_WEBHOOK over HTTPS using IM_CRM_TOKEN as a bearer token. The destination must implement an upsert by id, deduplicate the Idempotency-Key per version and reject older revisions. Retry manually after a timeout. No raw interview answer or account email is included. Free-text availability can contain sensitive details. A successful HTTP response confirms receipt only. There is no automatic remote deletion.
- For an optional English phone screening, install requirements-screening.txt in the server and operator environments. Set TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_FROM, IM_CALL_ORIGIN (server HTTPS origin without a path) and IM_CALL_ALLOWLIST (comma-separated E.164 numbers). Set IM_CALL_TO in the operator process only. Use the same SQLite file as the server. No public dial endpoint exists. The operator must independently check that the number belongs to the consenting candidate and matches the screening ID. Use the command below only with prior permission. It can incur charges.
- The phone flow uses Twilio Gather, separate from the Gnani web interview. Signed POST callbacks under /api/screening/voice/ enforce call ID, step order and a ten-minute window. The URL contains a temporary key. Suppress path logging on this route. Press 1 to opt in, say skills, then availability or “unchanged”, and use the keypad to select one of up to three UTC slots. New spoken skills are combined with earlier mentions. Each stage saves when answered. Hanging up before booking preserves the prior slot. Replayed steps are rejected. After a network failure check provider status before retrying. There is no automatic CRM export, dialing or recording by this application.

```powershell
# Paid operator action, never part of tests
& $py screening_phone.py SCREENING_ID --confirm-prior-consent
```

## Reproduce the checks

Run offline tests in a clean checkout without service credentials. Use Node 24 for the frontend. LiveKit is optional. Install its requirements for the adapter checks. For the full run here Python 3.12 used FastAPI 0.121.3, Starlette 0.50.0, httpx 0.28.1, Twilio 9.14.1 and the repository LiveKit pins. These are test environment versions. Existing runtime constraints are unchanged.

```powershell
& $py -m pip install -r requirements-livekit.txt
& $py -m pytest -q
& $py -m eval_harness.rtc_turn_replay
& $py -m eval_harness.ws_load --sessions 16
node --test tests/voice_client.test.cjs
& $py -m pip install playwright
& $py -m playwright install chromium
& $py -m eval_harness.screening_browser
cd frontend
npm ci
npm test
npx tsc --noEmit
npm run lint
npm run build
```

The browser smoke test runs an isolated server on port 18762 and uses a simulated mic. It saves a screenshot under .data. The load test drives in-process ASGI WebSockets using synthetic STT and TTS, checks three distinct answers per session and fails on early closure. It measures application behavior, never network or acoustic latency. The [device protocol](../eval_harness/device_benchmark/README.md) gives separate Windows steps for real microphone measurements. Use a fresh folder per condition. Treat any run without acoustic evidence as unverified.

## Review boundaries

The screening table is created on first backend startup, including for existing SQLite stores. Back up a real deployment before migration. The demo uses a separate file. Removing the patch leaves the additive table intact. The existing LiveKit transport was replay-tested, with no hosted room created. The changes to the microphone interruption algorithm are for the WebSocket clients. The optional phone flow handles speech and keypad turns, without full-duplex media streaming or multilingual phone recognition.
