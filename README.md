<div align="center">

<img src="docs/img/interviewmirror.svg" width="84" height="84" alt="InterviewMirror logo" />

# InterviewMirror AI

**Did the interviewer let you finish?**

Practise technical interviews in English, Hindi or Telugu. Speak your answer, check what the coach heard and see where your explanation could be clearer.

[**Try Voice lab**](#try-voice-lab) · [**Run locally**](#run-locally) · [How it works](#how-it-works) · [Results](#what-we-tested) · [Documentation](#more)

The eight scripted examples run offline without a microphone or API key.

<br />

<img src="docs/img/turn-replay.svg" width="900" alt="Synthetic replay of resumed speech. The candidate finishes at 3.40 seconds. Waiting for a speech-end event cuts the answer short at 2.40 seconds. Restarting the timer after the final transcript saves it at 5.30 seconds." />

</div>

---

## The problem

> **Interviewer** — Why did you introduce a message queue?<br />
> **Candidate** — We added a queue because…<br />
> *A pause.*<br />
> **Candidate** — …requests arrived faster than the workers could process them.

The second half explains the engineering decision. If the coach moves on during the pause, it scores an incomplete answer. If it waits too long after every sentence, the interview feels sluggish.

InterviewMirror lets you inspect both sides of that trade-off. You can compare when the coach moved on with the words it actually saved.

## What InterviewMirror does for you

- **Practise a technical interview.** Choose Software Engineering, AI / Machine Learning or Agentic AI. The default voice interview supports three, five or seven questions.
- **Talk through your own projects.** Optionally use a résumé or public GitHub repository to guide the questions. Ask for a repeat or clarification when you need one.
- **Check the transcript.** Compare what you said with the words Gnani captured before you interpret the feedback.
- **Find the next thing to practise.** Review relevance, technical coverage, clarity and supporting evidence for each answer.

## Try Voice lab

Voice lab is a standalone experiment on the voice-quality branch.

1. Download [voice-lab.html](https://github.com/AnanthKumar1810/Interview-mirror-ai/blob/421dfdedfaa9ee6089caaff34bcd1284f44fa728/frontend/public/voice-lab.html) using GitHub’s **Download raw file** button. Open the saved file in a browser.
2. Leave the pause at **1,800 ms**. Under **Turn timing**, compare **Resumed partial** with **Long thinking pause**.
3. Move the slider and watch which answers finish, get cut short or never get saved. The slider changes the replay only.

In **Resumed partial**, the recogniser hears the candidate start speaking again. The coach cancels the pending timer and waits for the next final transcript. In **Long thinking pause**, speech resumes too late for either policy. Try a longer delay and check what it costs on a normal answer.

## Run locally

For a spoken interview, use Docker Compose and a Gnani API key with Prisma and Timbre access.

From the repository root in PowerShell, create the settings file if needed.

```powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

Set `GNANI_API_KEY` in your local `.env`, then start the app.

```powershell
docker compose up --build
```

Open [InterviewMirror](http://127.0.0.1:8082/) and choose **Start practising**. After the interview, open your report to compare each transcript with its feedback. [Manual setup without Docker](frontend/README.md#manual-local-run)

## How it works

| Stage | What happens |
| --- | --- |
| Listen | The React client streams microphone audio through a FastAPI WebSocket. Gnani Prisma returns partial and final transcript segments. |
| Decide when to respond | The default browser interview uses an adaptive pause. A final segment starts the timer. Resumed speech can cancel it. |
| Review the answer | The interview engine handles repeats and clarifications separately. A deterministic rubric checks concept coverage and flags patterns such as keyword stuffing. |
| Continue | The coach chooses a follow-up and Gnani Timbre speaks it. SQLite stores the interview so you can review it later. |

An optional [LiveKit interview](docs/RTC_LIVEKIT.md) uses semantic turn detection for English and Hindi and voice activity detection for Telugu. The [evaluation workbench](docs/EVALUATION_WORKBENCH_2026-11-26.md) separately checks scoring consistency and transcript evidence.

## What we tested

The [eight scripted cases](https://github.com/AnanthKumar1810/Interview-mirror-ai/blob/421dfdedfaa9ee6089caaff34bcd1284f44fa728/frontend/public/voice-lab.html) produced these results with the same 1,800 ms delay. Each row accounts for all eight cases.

| Replay policy | Complete | Cut short | Missed |
| --- | ---: | ---: | ---: |
| Wait for `speech_end` | 2 | 2 | 4 |
| Final transcript + cancellable timer | 6 | 1 | 1 |

The second policy still misses a turn when no final transcript arrives. These are synthetic timing checks. Actual microphone-to-speaker delay still needs [device testing](docs/LIVE_TURN_FIX_2026-11-14.md).

A separate [speech recognition study](docs/ENGINEERING_ASR_EVALUATION_2026-11-13.md) compared two Prisma versions on 24 Hindi and Telugu read-speech clips. The report includes failed requests, retries and the effects of mixing writing systems.

## Feedback and privacy

Scores are practice guidance. They have not been calibrated against expert interviewers. Check the transcript before drawing conclusions about your answer.

Live speech uses Gnani. The optional browser speech demo may send audio to your browser’s speech service. Scripted replay runs locally. The [local Compose setup](docker-compose.yml) uses guest mode. Read the [security guide](docs/DEPLOYMENT_AND_SECURITY.md) before sharing a deployment.

## More

[Setup and testing](GUIDE.md) · [Voice architecture](docs/ARCHITECTURE.md) · [First-answer debugging](docs/LIVE_TURN_FIX_2026-11-14.md) · [RTC experiments](docs/RTC_TURN_TAKING_LAB.md) · [Changelog](docs/IMPLEMENTATION_CHANGELOG.md) · [Commit history](https://github.com/AnanthKumar1810/Interview-mirror-ai/commits/main/)

## Voice and screening

[Run the authenticated screening workbench](docs/VOICE_SCREENING.md) · [Measure real-device turn latency and recognition](eval_harness/device_benchmark/README.md)
