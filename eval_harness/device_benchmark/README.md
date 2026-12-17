# Acoustic benchmark

Run from the repository root. Python standard library only. Proposed targets are response p50 under 800 ms, p95 under 1500 ms, interruption p95 under 250 ms and fewer than 5% premature endpoints. The default fixed pause alone exceeds the response budget. Report failed gates honestly. Test each language separately within the run.

## Windows procedure

```powershell
# In repository root, with a local copy of the proposed files:
py -3.13 -m unittest discover -s eval_harness/device_benchmark -p 'test_*.py' -v
# Optional existing offline checks, after installing repo dev requirements:
python -m pytest -q
python -m eval_harness.rtc_turn_replay
# Start existing app, never overwrite existing .env:
if (!(Test-Path .env)) { Copy-Item .env.example .env }
# Set GNANI_API_KEY locally in .env; real calls cost credits.
docker compose up --build
```

Open http://127.0.0.1:8082/ in Chrome or Edge; grant microphone permission and speech-provider consent. Follow docs/RTC_LIVEKIT.md for optional RTC setup. Do not select RTC if unavailable; mark that configuration untested. Use a separate run for each actual path, policy, speaker, microphone/speaker combination, browser/network and noise condition. Confirm selected endpointing mode in the app; if no selectable policy exists, label the actual default. Keep enhancement off for initial baseline, then compare separately. Record browser version, OS, model selection, AEC/AGC settings if known, volume, mic distance, network type, and actual policy parameters in a local notes file. Never claim device measurements based on synthetic replay.

```powershell
py -3.13 eval_harness/device_benchmark/benchmark.py prepare --out .data/device-bench/ws-quiet-01 --path ws --policy fixed --condition quiet --speaker S01 --device 'OMEN internal mic/speaker; Edge' --network 'home Wi-Fi' --repeats 5 --seed 1810
```

This creates a randomized plan (24 cases x 5 = 120 trials) and blank CSV; no calls to Gnani. Run a one-repeat pilot in a different folder first; it cannot pass coverage. Use the same seed and speakers when comparing policies. Freeze source commit, model configuration and fixture version. Record clean baseline before modifying endpointing. For credible generalization repeat with at least 3 consenting speakers; this script gates each run individually, not pooled inference. Do not collect actual resumes or personal interview answers.

## Capture and annotate

Use a second phone camera recording the screen and physical audio continuously (speaker mode), preferably 60 fps; or a local recording tool capturing screen plus an independent room microphone with both voices on a single timeline. Do not use a virtual microphone or injected audio for the physical-device claim. Headset testing requires a separate capture path that can independently record actual headphone output; do not use software playback timestamps as audible onset. Set fixed mic distance and volume. Verify camera hears both voices and screen events are legible. Use a media editor with millisecond timeline; measure at the nearest frame/audio sample available and report uncertainty (frame duration plus reviewer ambiguity). Keep files local in .data. Record consent, device parameters and recording method. In noise runs use a fixed, reproducible background source, placement and volume, documenting SPL/SNR if calibrated; otherwise label noise uncalibrated. Use the same source for comparisons. Avoid private conversations in background.

Follow plan order. Fresh session when necessary; record session boundaries and do not let failed attempts disappear. Use 1200 ms internal pause in pause case (verify from recording, target +/- 150 ms); additional exploratory 600/900/1800/2200 ms runs are recommended but are not scored in the standard manifest. For overlap use a sufficiently long question, start at least 1 s before its expected natural finish (compare a noninterrupted rendition). If setup invalid, mark failed and note why; don't replace the trial. Use the scripted statement as a prompt, but transcribe the actual spoken words independently, not from provider output. For short answer use a suitable yes/no question if possible; otherwise document that it was a short-answer robustness probe. Use a separate run for noise and for each transport.

Fill `observations.csv` in UTF-8 (Excel UTF-8 CSV or VS Code); preserve IDs. Each time is milliseconds from the start of the same evidence recording for that row. `evidence` is a local relative recording filename plus segment identifier, not a URL. `status` observed means reviewable evidence, failed means attempted but not evaluable (provider/device/setup failure), not_run means not attempted. Failed and not_run never count as passing coverage. Keep notes for every failure. For answer trials:
- speech_start_ms / speech_end_ms: acoustic onset and final intended speech offset, including speech continued after premature finalization.
- commit_ms: first visible irreversible answer acceptance (e.g. feedback/review state, not segment-final text); leave blank if absent. This is a UI-observed endpoint proxy, not internal endpoint time. Use a consistent visible cue across a configuration. If next audible reply occurs before the cue, timing is ambiguous; mark failed. Do not use TTS arrival or `tts_complete` as acoustic onset.
- reply_audio_ms: first audible next question/response after acceptance, excluding backchannel; blank if absent. If early finalization occurs, still mark it as premature and preserve the evidence.
- reference / hypothesis: actual speech reference and accepted transcript for this turn (empty if no transcript); never concatenate transcripts from unintended later turns. Preserve Indic script; exact-script scoring does not equate transliterations.
- tail_ok: yes if final intended word(s) preserved in accepted transcript (review last two lexical words or all if shorter), no otherwise; report recognition error separately from endpoint cause. action_ok: yes if one intended answer is accepted, no duplicate/extra scoring or wrong advancement, and initial question played completely for ordinary turns.
For interrupt trials: interrupt_start_ms is acoustic user onset during question playback; old_audio_stop_ms is last audible sample of the interrupted question (blank if it continues naturally or cannot distinguish cancellation). action_ok requires intended interruption/clarification behavior, no stale question resumption, no unintended scoring. For control trials: action_ok yes only if the fixture's expected behavior occurs; no score or accidental advancement. Default WS may not have identical backchannel behavior to RTC: evaluate against these proposed product targets and report unsupported capability as a failure, not an existing guarantee. Record details in notes. Leave irrelevant cells blank. Distinguish provider failure from observation failure in notes. A second reviewer should independently annotate all suspected cutoff/interrupt failures and a random 20% of remaining trials; reconcile disagreements before scoring, retain both original sheets locally. Report disagreement and annotation uncertainty separately; scorer does not compute reviewer agreement.

```powershell
py -3.13 eval_harness/device_benchmark/benchmark.py score --run .data/device-bench/ws-quiet-01
```

Exit 0 = all gates pass; 2 = incomplete or failure. Malformed observations error out. `summary.json` includes aggregate results and pseudonymous configuration, not transcript or audio. Review metadata for privacy before sharing. All timestamp distributions use nearest rank p50/p95 and report sample counts; endpoint and response distributions exclude premature and missing commits, and the latency gates require complete valid timing coverage (therefore no premature commits can pass the combined gate). No latency imputation. WER/CER are micro-aggregated on observed answers, including empty hypotheses as deletions. Failed attempts are separate and fail coverage. Thresholds are proposed, not measured or industry-certified. No provider claims or production readiness inferred.

## Integration and limitations

Existing `ws_protocol.py` exposes `transcript.is_turn_final`, `turn_state`, `playback_start`, `playback_stop`, `barge_in`, `tts_audio_meta` and `tts_complete`; optional next step is a local sanitized browser trace on a monotonic clock, aligned to recording via a measured sync marker. This v1 deliberately does not hook the production UI or claim automatic internal stage timing. RTC callback metrics remain independent of acoustic measurements. Browser-visible cue timing is not provider EOT timing. For reconnect and repeated-turn reliability, separately run 10 complete three-question sessions per configuration and 5 intentional connection interruptions; record complete sessions, duplicate turns, stale playback, reconnect outcome and failures, aiming for 10/10 complete and zero duplicate/stale turns. These are manual exploratory checks, not automated gates in v1.
