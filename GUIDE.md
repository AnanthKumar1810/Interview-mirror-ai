# InterviewMirror setup and testing

[Project overview](README.md) · [Voice lab](#compare-two-turns) · [Test commands](#run-the-checks) · [Experiments](docs/RTC_TURN_TAKING_LAB.md) · [Engineering log](docs/IMPLEMENTATION_CHANGELOG.md)

## Choose a starting point

| I want to… | Start here | Requirements |
| --- | --- | --- |
| Explore why an answer gets cut short | Save [Voice lab](https://github.com/AnanthKumar1810/Interview-mirror-ai/blob/421dfdedfaa9ee6089caaff34bcd1284f44fa728/frontend/public/voice-lab.html) locally and open it | A browser for scripted replay |
| Practise a spoken interview | [Run the app](README.md#run-locally) and select **Start practising** | Docker Compose, a microphone and a Gnani key with speech access |
| Develop the UI and API separately | [Manual local run](frontend/README.md#manual-local-run) | Python, Node.js and npm |
| Compare answer evaluators | [Evaluation workbench](docs/EVALUATION_WORKBENCH_2026-11-26.md) | Python and the evaluation fixtures |
| Test WebRTC | [LiveKit setup](docs/RTC_LIVEKIT.md) | A configured LiveKit service, separate worker and Gnani speech access |

Keep credentials in local environment settings. Never commit a key, session database, candidate audio or raw evaluation report. The included Compose configuration is for local guest use. For authenticated sessions, see [authentication and storage](docs/AUTH_AND_STORAGE.md) and [deployment controls](docs/DEPLOYMENT_AND_SECURITY.md).

## Compare two turns

Use **Resumed partial** in the offline lab. These times are relative to the start of the scripted example.

| Time | Event | Why it matters |
| --- | --- | --- |
| 0.50 s | A transcript segment becomes final | The final-transcript policy starts its timer. |
| 0.60 s | A speech-end event arrives | The other policy starts its timer. |
| 1.55 s | Recognition produces another partial segment | The final-transcript policy cancels the timer. |
| 2.40 s | The speech-end timer expires | This policy commits a second before the candidate finishes. |
| 3.40 s | The scripted answer ends | This is the reference time used to classify early cutoffs. |
| 3.50 s | The last transcript becomes final | The final-transcript policy restarts the timer. |
| 5.30 s | The new timer expires | The answer is complete, with a 1.90-second wait after speech ends. |

Now try **Long thinking pause**. At 1,800 ms both policies interrupt. At 3,500 ms the final-transcript policy preserves the ending. A longer timer can also delay a reply when the speaker has already finished. The separate **Missing final** case shows why increasing the timer cannot solve every missed turn.

## Measure a real session

The standalone lab runs a synthetic replay and a browser speech demo. Its session timeline requires the instrumented client on the [voice-quality branch](https://github.com/AnanthKumar1810/Interview-mirror-ai/tree/feature/voice-quality-lab). The default branch runs the interview and produces a practice report.

For the instrumented client, finish a WebSocket interview and open Voice lab from Home in the same tab. Review each turn against a consented reference, leave ambiguous turns unrated and export the data before starting another interview. The lab stores timings in the tab. The application separately saves answers in SQLite.

**Reply delay** spans the last qualifying microphone frame to scheduled browser playback. Noise can move the starting point. **Interruption delay** measures the detector onset through local stop dispatch. A recording on a shared clock is needed to establish what reached the listener. Three questions provide too few samples for a general p95 claim.

## Interpret the feedback

The default rubric assesses concept coverage and flags patterns such as disconnected keyword lists. A fluent answer can still be factually wrong. The [evaluation workbench](docs/EVALUATION_WORKBENCH_2026-11-26.md) distinguishes stable scores from agreement with an independent human reviewer. Optional [llama.cpp prefix caching](docs/KV_CACHE.md) supports short conversational acknowledgements.

## Run the checks

From the repository root in a clean Python environment with Node.js available, run the following commands. To include the optional RTC adapter, install both requirements files together using `python -m pip install -r requirements-dev.txt -r requirements-livekit.txt`.

```sh
python -m pip install -r requirements-dev.txt
python -m pytest -q -rs
cd frontend
npm ci
npm test
npm run lint
npm run build
```

These automated checks cannot establish human scoring agreement or microphone quality. The [scoring baseline notes](docs/CI_BASELINE_RECONCILIATION_2026-11-20.md) explain why the older nine-case results differ from the 13-case practice queue.

## Investigate a failure

| Symptom | Check |
| --- | --- |
| Interview does not start | Confirm the API is available and the key grants both Prisma and Timbre access. Browser microphone access needs localhost or a secure origin and permission. |
| First answer stalls | Read the [streaming investigation](docs/LIVE_TURN_FIX_2026-11-14.md) and compare the sequence of partial and final events. |
| Recognition changes after filtering | Review [noise evaluation](docs/NOISE_SEPARATE_EVALUATION.md). The optional comparison buffers up to 30 seconds, sends an additional filtered request and can consume more credits. Scoring uses the original stream. |
| Two transcripts disagree | Use a human reference and the appropriate language in Voice lab. Empty hypotheses count as deletions. See the [Hindi and Telugu comparison](docs/ENGINEERING_ASR_EVALUATION_2026-11-13.md) for script and transliteration limitations. |
| A rating looks suspicious | Inspect the [evidence workbench](docs/EVALUATION_WORKBENCH_2026-11-26.md), [expert reference resources](docs/EXPERT_LABEL_RESOURCES.md) and [scoring limitations](docs/REPORT_RECONCILIATION.md). |

## Project history

The [implementation changelog](docs/IMPLEMENTATION_CHANGELOG.md) and [commit history](https://github.com/AnanthKumar1810/Interview-mirror-ai/commits/main/) document earlier changes. The [November integration notes](docs/CLEARVIEW_REALTIME_INTEGRATION_2026-11-15.md) describe the transition to the current frontend. Earlier setup instructions remain in [the previous README revision](https://github.com/AnanthKumar1810/Interview-mirror-ai/blob/9998f2e47a8cd9af57d38e55176b103d63f29cab/README.md).
