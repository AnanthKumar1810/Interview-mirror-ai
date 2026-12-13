# InterviewMirror AI

A multilingual voice interview coach with a React frontend, a FastAPI backend,
Gnani Prisma speech recognition, and Gnani Timbre speech synthesis. It supports
English, Hindi, and Telugu, saves interview sessions in SQLite, and provides
transcript-based practice feedback. An experimental LiveKit path is also available.

Open the landing page at `http://127.0.0.1:8082/`, then choose **Start practising**
to enter the integrated real-time interview. The backend root redirects to this
frontend. The former standalone `static/` page is no longer served as an app.

### Voice lab

[Download the standalone demo](https://raw.githubusercontent.com/AnanthKumar1810/Interview-mirror-ai/421dfdedfaa9ee6089caaff34bcd1284f44fa728/frontend/public/voice-lab.html) and open the saved HTML in a browser, or visit [/voice-lab.html](http://127.0.0.1:8082/voice-lab.html) in the local stack. The replay and text scorer work offline. Microphone support depends on a secure context and browser permissions. The browser speech service may transmit audio. Its recognition and voices are independent of Gnani.

For live measurements, finish a default WebSocket interview and open Voice lab in the **same tab** from Home. Session storage holds only counts and millisecond samples for the most recent measured session. Review turns in order against your recollection or a consented reference, leaving ambiguous turns unrated. Export JSON before closing the tab. Ratings are in memory. The LiveKit path has separate metrics.

- Reply latency uses the last mic frame over an adaptive energy threshold before the turn-final message and the next scheduled Web Audio start. Noise can bias this estimate. Silent or unpaired turns have no latency sample. Percentiles use nearest rank. A three-question session is too small for general p95 claims.
- Barge-in timing estimates the first frame of the three-frame detector through local stop dispatch. It excludes speaker hardware delay. Test with headphones by talking over the question, then verify that old audio stays silent and the next question plays.
- For Gnani WER, paste a human reference and the actual Prisma transcript for each clip, selecting its language. Empty hypotheses count as deletions. The scorer pools word edits and reference tokens per language, using NFC, lowercase and Unicode letter/mark/number tokens. Record sample counts, accents, recording conditions and model before comparing runs.
- Replay models a speech_end-only baseline and a final-segment timer with cancellation on resumed speech or partials. The slider changes replay only. At 1,800 ms on eight scripted cases the baseline misses four and cuts short two of four finalized turns. The final-driven policy misses one and cuts short one of seven. These are synthetic policy checks. The long pause and missing-final cases expose remaining failure modes.

Run `node frontend/scripts/check-voice-lab.mjs` and `python -m pytest tests/test_ws_router.py -q` from the root.

### Local setup

Start the full local experience from the repository root:

```powershell
Copy-Item .env.example .env
# Add GNANI_API_KEY to your local .env for speech features.
docker compose up --build
```

Then open `http://127.0.0.1:8082/`. See [frontend/README.md](frontend/README.md)
for the manual frontend/backend setup and interview flow details.

**Current implementation:** FastAPI with Gnani Prisma STT and Timbre TTS. The
five interview domains have authored fallback questions. Verified resume and
public GitHub evidence can tailor project questions; candidates may separately
opt in to Gemini refinement. Scoring remains deterministic practice feedback,
not an expert-calibrated semantic evaluator. Evon and translation access are
unavailable with the current Gnani STT/TTS-only key.

**Optional RTC path:** The Format step can opt into a separate LiveKit Agents
WebRTC pipeline with the official Gnani Prisma/Timbre plugin, local Silero VAD,
English/Hindi semantic turn detection and Telugu VAD endpointing. The existing
FastAPI/Gnani WebSocket pipeline stays the default. RTC setup, security,
limitations and a device-level smoke test are in [the RTC guide](docs/RTC_LIVEKIT.md).
The [RTC turn-taking lab](docs/RTC_TURN_TAKING_LAB.md) adds scripted replay,
SpeechHandle cancellation and anonymous callback metrics; replay timings are synthetic.

See [the 2026-11-14 live first-answer fix and verification](docs/LIVE_TURN_FIX_2026-11-14.md) for the current hands-free streaming status and remaining device-level tests.

**ClearView realtime snapshot, 15 Nov 2026.** This folder combines the FastAPI/Gnani speech backend with the ClearView React frontend. Backend speech uses Gnani Prisma STT and Timbre TTS; current interview scoring and follow-up selection are deterministic practice logic, not a Gnani semantic evaluator.

See [three-report reconciliation](docs/REPORT_RECONCILIATION.md) for findings verified against this source version. The Progress review view reads account-owned sessions from SQLite, including transcripts and feedback. The scorer now flags dense, disconnected keyword lists, but remains an uncalibrated practice aid. Prisma v2.5 word boosting is limited to single letter-only technical terms from the selected interview focus and still requires transcript review.

**Measured locally:** 9-case synthetic dataset with 0 human-reviewed labels; among 2 developer-defined adversarial probes, scores >=70 changed from 1/2 (baseline) to 0/2 (new scorer). This does not establish real-world scoring validity. Live Gnani STT/TTS and a small human-recorded Hindi/Telugu speech check are now documented in [live results](docs/LIVE_GNANI_RESULTS_2026-11-13.md). No noisy Telugu interview WER or live Evon evaluation has been measured.

**Implementation guides:** [Architecture](docs/ARCHITECTURE.md) · [Gnani engineering scope](docs/GNANI_VOICE_ENGINEERING_SCOPE.md) · [Deployment and security](docs/DEPLOYMENT_AND_SECURITY.md) · [Changelog](docs/IMPLEMENTATION_CHANGELOG.md).

**Backend development:** use Python 3.13 and install `requirements-dev.txt`. For a frontend-connected local app, use Docker Compose above or follow the two-process instructions in [frontend/README.md](frontend/README.md). Set `GNANI_API_KEY` **only in your local `.env`** to test real STT/TTS. The default enhancement is **off**, with experimental spectral and optional DeepFilterNet3 choices. The UI asks for consent before forwarding recordings to Gnani.

**Deployment status:** user accounts, Argon2 password hashes, bearer authentication and SQLite persistence are now implemented and tested. Expert-calibrated scores, live real-provider benchmarking and public deployment controls are still outstanding; see the security runbook.

With the available Gnani STT/TTS key, follow the [STT/TTS-only delivery plan](docs/GNANI_STT_TTS_ONLY_PLAN.md). The live app's numeric feedback is an uncalibrated text-based practice rubric. The Gnani Evon semantic A/B/C experiment is separate and awaits actual Evon access.

The larger [paired human-recorded ASR engineering check](docs/ENGINEERING_ASR_EVALUATION_2026-11-13.md) reports 24 Hindi/Telugu clips, 48 first-attempt Prisma calls, failure/retry behavior, exact-script WER/CER and latency. Its public benchmark code is `eval_harness/engineering_asr.py`; transcript-level data and the key stay local.

---

## Experimental local LLM KV cache

Opt in to [native llama.cpp KV prefix caching](docs/KV_CACHE.md) for bounded, session-aware conversational acknowledgment selection. The deterministic question bank and scoring remain authoritative; use the synthetic benchmark to measure cache reuse on your hardware.

## Current authenticated storage and noise benchmarking

- [Authentication and durable SQLite](docs/AUTH_AND_STORAGE.md) — set `IM_AUTH_REQUIRED=true`, configure a random `IM_JWT_SECRET`, and use the signup form. With `IM_ENV=production`, invalid auth configuration fails closed.
- [Independent noise quality measurements](docs/NOISE_SEPARATE_EVALUATION.md) — 4 synthetic, paired audio fixtures and reproducible signal quality evaluation. ASR WER for these noise-processing comparisons has not been measured. The separate raw-speech Hindi/Telugu ASR check is linked above.
- [Expert scoring reference datasets](docs/EXPERT_LABEL_RESOURCES.md) — SemEval labelled short answers and interview question/rubric resources, not direct expert interview scores.
- **Verification:** install backend test requirements with `python -m pip install -r requirements-dev.txt` and run `python -m pytest -q`. In `frontend/`, run `npm ci`, `npm test`, `npm run lint`, and `npm run build`. Automated checks do not validate real microphones, speakers, or provider access. See [the realtime integration report](docs/CLEARVIEW_REALTIME_INTEGRATION_2026-11-15.md) for the last recorded probe and its limits. A configured key is not proof of provider access.
- Keep `.env`, `.data`, WAV files and sensitive reports out of public GitHub commits.

---

## Optional per-answer noise comparison

The ClearView interview setup now offers an **off-by-default** experimental spectral-filter comparison. When enabled, the server holds up to 30 seconds of current-turn PCM in memory. After the raw streaming transcript is complete, the server sends one additional spectrally filtered WAV to Gnani Prisma v2.5/v3.0 and shows the two transcripts plus filter/provider timings. The raw streaming result remains the answer used by the rubric. The extra request can cost credits and adds turn-finalization delay; audio is not written to disk or SQLite. Agreement is not accuracy. See the user-facing disclosure in the format step and [noise evaluation notes](docs/NOISE_SEPARATE_EVALUATION.md).

This mode is meant to collect exploratory comparisons. Meaningful validation still needs consented natural speech and independent reference transcripts; do not use the earlier synthetic probe to select a denoiser.

<details>
<summary>Earlier build history and setup notes (superseded)</summary>

These notes describe earlier source archives. Use the current setup and verification
instructions above for this checkout. Historical test counts and provider-access
limitations apply to those earlier archives.

## InterviewMirror AI — Submission Preparation Build

**A GitHub-ready, offline-tested English/Telugu technical interview practice demo.**

This release preserves the unified project's Gnani Prisma STT, Timbre TTS, three-question interview, evidence-linked practice rubric, curated adaptive follow-ups, and final report. It adds a **safe local audio preflight** so microphone recording, audio encoding, playback, and saving can be tested **without a Gnani API key**.

> **Historical archive status (superseded):** 35 offline automated tests passed in an earlier source archive. Earlier user screenshots of a local build showed automatic transcription and question playback, but this exact archive was not independently authenticated against Gnani, and its parity with the original Windows checkout is unconfirmed. Do not overwrite the Windows checkout without comparing files.

## Internship preparation: Phase 1 evaluation harness

A new, independently tested evaluation harness and CI score-regression gate are documented in **[PHASE1_EVALUATION_GUIDE.md](PHASE1_EVALUATION_GUIDE.md)**. Its 9-case dataset is synthetic and **not human-labelled**; heuristic repeatability is not proof of validity. The optional Ollama numerical judge is experimental and disconnected from the live app.

## Windows quick start

1. Unzip and open the extracted `InterviewMirrorAI-GitHub-Ready` folder in VS Code or PowerShell.
2. Run this from the project folder:

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\QUICKSTART_WINDOWS.ps1
   ```

3. When you see that Uvicorn is running, open **http://127.0.0.1:8001**.

The script installs the dependencies in `.venv`, creates `.env` from `.env.example` if missing, runs offline tests, and launches Uvicorn. It doesn't contact Gnani unless you manually request a live speech operation after adding a key.

If PowerShell says `QUICKSTART_WINDOWS.ps1` does not exist, you're in the wrong extracted directory (for example, the older `Gnani-Live-v2` folder). Run `Get-ChildItem -Name` and confirm `QUICKSTART_WINDOWS.ps1` is present.

## Test your microphone *without Gnani*

1. Leave `.env` with `GNANI_API_KEY=` blank.
2. Click **Start interview**, then **Record answer**.
3. Speak for 3–10 seconds; click **Stop recording**.
4. Wait for **Local audio check** showing clip duration, audio format, and input-level warning if needed.
5. Click **Replay recording** to listen, or **Save WAV** to keep a copy for later live Prisma testing.
6. Type the answer in the text box, click **Get feedback**, and complete the three-question interview.

**Why this matters:** a broken microphone/encoder can be diagnosed without wasting credits. The local preflight (`POST /api/audio/check`) validates the WAV but does **not** generate a transcript, contact Gnani, or store audio. WAV remains temporarily in the browser until the next question/restart; save it before moving on if you need the file. The actual voice input should be intelligible when replayed; the signal-level estimate alone does not prove speech quality.

## Enable real Gnani later

1. Open `.env` locally and add `GNANI_API_KEY=...`. **Never send the key in chat or commit `.env` to Git.**
2. Restart Uvicorn.
3. The homepage displays **KEY LOADED (UNVERIFIED)**. This does **not** mean Gnani authenticated successfully.
4. Try **Listen to question** (Timbre) and record a short real answer (Prisma). The app checks WAV characteristics *before* attempting an STT call. Calls may consume Gnani credits.
5. Verify with the included `verify_live.py` and repeat in English (`en-IN`) and Telugu (`te-IN`). Consult `GO_LIVE_CHECKLIST.md`.

## Important routes

| Endpoint | Purpose |
|---|---|
| `/api/health`, `/api/status`, `/api/diagnostics` | Local configuration, never proofs of live authorization |
| `POST /api/session`, `POST /api/answer` | Three-question practice interview |
| `GET /api/report/{session_id}` | Downloadable JSON practice report |
| **`POST /api/audio/check`** | **New: free local microphone/WAV format check** |
| `POST /api/transcribe` | Real Prisma STT; key required and quiet audio rejected |
| `POST /api/speak` | Real Timbre TTS; key required |
| `/api/sessions/...` | Compatibility routes for known older route names, not a guaranteed UI drop-in |

## Limitations of the earlier source archive

- That archive was implemented without Gnani API key access or credits. Current live-provider checks are linked above.
- Original Windows `app/main.py` UI wasn't supplied; this release uses the separately tested unified interface.
- Browser microphone capture must be manually checked in Chrome/Edge on localhost. This environment could run a simulated browser interaction, but administrator restrictions blocked testing actual local-host microphone permission.
- Score = evidence-linked **practice heuristic**, not fact-checked technical correctness, pronunciation measurement, or a hiring recommendation.
- **Historical limitation, now superseded:** the original build used in-memory sessions. This upgrade uses SQLite with optional authenticated user accounts; see the current guide below.

Implementation rationale: **[AUDIO_PREFLIGHT_AND_DESIGN.md](AUDIO_PREFLIGHT_AND_DESIGN.md)**. Submission and live testing: **[GO_LIVE_CHECKLIST.md](GO_LIVE_CHECKLIST.md)**. Existing integration notes: **[INTEGRATION_AND_VALIDATION.md](INTEGRATION_AND_VALIDATION.md)**.

## Publishing source code

Read **[PUBLISH_TO_GITHUB.md](PUBLISH_TO_GITHUB.md)** for safe GitHub creation, staging checks, and push commands. See **[PROJECT_STATUS.md](PROJECT_STATUS.md)** for a truthful inventory of what is and is not verified. The repository excludes `.env`, audio recordings, local databases, and caches.

</details>
