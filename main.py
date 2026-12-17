"""InterviewMirror AI — FastAPI with SQLite persistence and optional authenticated sessions."""
from __future__ import annotations

import os
import json
import uuid
import time
import threading
from collections import deque
from dataclasses import dataclass, field, asdict, fields
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, UploadFile, File, Form, Request, Depends
from fastapi.responses import RedirectResponse, Response
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from coach import QUESTION_BANK, TRACK_LABELS, evaluate
from gnani_semantic import Case, LocalEvon, evaluate_paths, ProviderUnavailable, InvalidModelOutput
from adaptive import select_followup
from kv_cache import CACHE as KV_CACHE, configured_url as kv_cache_url
from gnani import GnaniClient, GnaniError
from audio_tools import ALLOWED_AUDIO_MIME, MAX_AUDIO_BYTES, inspect_pcm16_wav
from speech_enhancement import enhance_pcm16_wav
from robust_evaluation import evaluate_for_app
from storage import SQLiteStore, ConflictError
from auth_service import auth_required, principal, issue_token, parse_token, hash_password, verify_password, validate_deployment_config
import sqlite3
import recruiting
import io

ROOT = Path(__file__).parent
load_dotenv(ROOT / ".env")
validate_deployment_config()
STORE = SQLiteStore(os.getenv("IM_DATABASE_PATH", str(ROOT / ".data" / "interviewmirror.sqlite3")))

def current_owner(request: Request) -> str | None:
    return principal(request, STORE)

app = FastAPI(title="InterviewMirror AI", version="0.1.0", docs_url="/api/docs")


@app.middleware("http")
async def basic_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Cache-Control"] = "no-store" if request.url.path.startswith("/api/") else "no-cache"
    return response

SUPPORTED_LANGUAGES = {"en-IN": "English", "te-IN": "Telugu", "hi-IN": "Hindi"}
MAX_ANSWERS = 3
SESSION_TTL_SECONDS = min(max(int(os.getenv("IM_SESSION_TTL_SECONDS", "86400")), 60), 604800)
# Best-effort per-process safety budget. Production reverse proxies must enforce
# their own per-user limits and concurrency quotas; this is not user auth.
_PROVIDER_CALLS = deque()
_PROVIDER_RATE_LOCK = threading.Lock()


def _reserve_provider_call() -> None:
    limit = min(max(int(os.getenv("IM_PROVIDER_CALLS_PER_MINUTE", "60")), 1), 600)
    with _PROVIDER_RATE_LOCK:
        now = time.monotonic()
        while _PROVIDER_CALLS and _PROVIDER_CALLS[0] <= now - 60:
            _PROVIDER_CALLS.popleft()
        if len(_PROVIDER_CALLS) >= limit:
            raise HTTPException(429, "Speech provider call budget exceeded. Try again later.")
        _PROVIDER_CALLS.append(now)


@dataclass
class Session:
    track: str
    language: str
    question_index: int = 0
    answers: list = field(default_factory=list)
    pending_question: dict | None = None
    pending_kind: str = "core"
    pending_reason: str = ""
    personalized_seed: dict | None = None
    created: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

# Best-effort per-process login throttle; proxy-level shared throttling is still
# mandatory for a production deployment with multiple replicas.
_AUTH_REQUESTS: dict[str, deque] = {}
_AUTH_LOCK = threading.Lock()


def _limit_auth(request: Request) -> None:
    ip = request.client.host if request.client else 'unknown'
    with _AUTH_LOCK:
        q = _AUTH_REQUESTS.setdefault(ip, deque())
        now = time.monotonic()
        while q and q[0] < now - 300:
            q.popleft()
        if len(q) >= 30:
            raise HTTPException(429, 'Too many authentication attempts')
        q.append(now)


class CredentialsRequest(BaseModel):
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=12, max_length=128)


def normalized_email(email: str) -> str:
    value = email.strip().lower()
    if value.count('@') != 1 or '.' not in value.split('@')[-1] or ' ' in value:
        raise HTTPException(422, 'Enter a valid email address')
    return value


@app.post('/api/auth/register', status_code=201)
def register(request: CredentialsRequest, http_request: Request):
    _limit_auth(http_request)
    email = normalized_email(request.email)
    # Fails closed if the operator did not configure a signing key.
    from auth_service import security_key
    security_key()
    try:
        user_id = STORE.create_user(email, hash_password(request.password))
    except sqlite3.IntegrityError:
        raise HTTPException(409, 'An account with that email already exists')
    return {'access_token': issue_token(user_id), 'token_type': 'bearer', 'expires_in': 3600}


@app.post('/api/auth/login')
def login(request: CredentialsRequest, http_request: Request):
    _limit_auth(http_request)
    from auth_service import security_key
    security_key()
    email = normalized_email(request.email)
    account = STORE.user_by_email(email)
    if not verify_password(request.password, account['password_hash'] if account else None):
        raise HTTPException(401, 'Incorrect email or password')
    return {'access_token': issue_token(account['id']), 'token_type': 'bearer', 'expires_in': 3600}


@app.get('/api/auth/me')
def me(user_id: str | None = Depends(current_owner)):
    if user_id is None:
        raise HTTPException(401, 'Authentication is disabled in local demo mode')
    return STORE.user_by_id(user_id)


@app.post('/api/auth/logout')
def logout(request: Request, user_id: str | None = Depends(current_owner)):
    if user_id is None:
        raise HTTPException(401, 'Not authenticated')
    token = request.headers.get('Authorization', '')[7:]
    claims = parse_token(token, STORE)
    STORE.revoke_token(claims['jti'], int(claims['exp']))
    return {'signed_out': True}


@app.delete('/api/auth/me')
def delete_account(user_id: str | None = Depends(current_owner)):
    if user_id is None:
        raise HTTPException(401, 'Not authenticated')
    STORE.delete_user(user_id)
    return {'deleted': True}


@app.get('/api/my/sessions')
def my_sessions(user_id: str | None = Depends(current_owner)):
    if user_id is None:
        raise HTTPException(401, 'Authentication required for account history')
    return {'sessions': STORE.recent_sessions(user_id)}


class StartRequest(BaseModel):
    track: str = "agentic"
    language: str = "en-IN"
    resume_text: str | None = None
    github_repo: str | None = None
    target_questions: int = 3
    role: str = "Software Engineer"
    allow_gemini: bool = False


@app.post("/api/rtc/session")
async def start_rtc_session(request: StartRequest, user_id: str | None = Depends(current_owner)):
    """Create an owner-scoped interview and a short-lived, room-scoped RTC token."""
    if os.getenv("IM_LIVEKIT_ENABLED", "false").lower() != "true":
        raise HTTPException(503, "RTC interviews are disabled")
    if not all(os.getenv(key) for key in ("LIVEKIT_URL", "LIVEKIT_API_KEY", "LIVEKIT_API_SECRET", "GNANI_API_KEY")):
        raise HTTPException(503, "RTC or Gnani credentials are incomplete")
    if request.track not in QUESTION_BANK or request.language not in SUPPORTED_LANGUAGES:
        raise HTTPException(422, "Unsupported track or language")
    if request.target_questions != 3:
        raise HTTPException(422, "RTC currently supports three-question interviews")
    if request.allow_gemini:
        raise HTTPException(422, "RTC interview requires Gnani-only speech and deterministic questions")
    _reserve_provider_call()
    # This path intentionally shares the deterministic questions, scoring and
    # persistent owner checks with the established WebSocket interview.
    from livekit import api
    from rtc_policy import turn_mode
    from datetime import timedelta
    created = await run_in_threadpool(start_session, request, user_id)
    session_id = created["session_id"]
    room = f"im-{session_id}"
    try:
        async with api.LiveKitAPI() as lk:
            await lk.room.create_room(api.CreateRoomRequest(name=room, empty_timeout=120, max_participants=2))
            await lk.agent_dispatch.create_dispatch(api.CreateAgentDispatchRequest(
                room=room,
                agent_name="interview-mirror",
                metadata=json.dumps({"session_id": session_id, "owner_id": user_id}),
            ))
        token = (api.AccessToken()
                 .with_identity(f"candidate-{uuid.uuid4()}")
                 .with_ttl(timedelta(minutes=30))
                 .with_grants(api.VideoGrants(room_join=True, room=room,
                                              can_publish=True, can_subscribe=True,
                                              can_publish_data=True))
                 .to_jwt())
    except Exception:
        STORE.delete_session(session_id, user_id)
        raise HTTPException(503, "Could not prepare RTC room")
    return {**created, "url": os.environ["LIVEKIT_URL"], "token": token,
            "turn_detection": turn_mode(request.language)}

class AnswerRequest(BaseModel):
    session_id: str
    text: str = Field(min_length=3, max_length=4000)

class SpeakRequest(BaseModel):
    text: str = Field(min_length=1, max_length=650)
    language: str = "en-IN"

class SemanticRequest(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
    reference: str = Field(min_length=3, max_length=4000)
    transcript: str = Field(min_length=3, max_length=4000)
    mode: str = "all"

@app.post("/api/semantic/evaluate")
def semantic_evaluate(request: SemanticRequest, user_id: str | None = Depends(current_owner)):
    if request.mode not in {"direct", "all"}:
        raise HTTPException(422, "mode must be direct or all")
    try:
        result = evaluate_paths(Case(request.question, request.reference, request.transcript),
                                LocalEvon(), include_translation=request.mode == "all")
    except (ProviderUnavailable, InvalidModelOutput) as exc:
        raise HTTPException(503, str(exc)) from exc
    return result


def get_session(session_id: str, owner_id: str | None = None) -> Session:
    # Ownership is enforced in SQL; different users receive the same 404 as a missing ID.
    record = STORE.get_session(session_id, owner_id)
    if record is None:
        raise HTTPException(404, "Unknown session, expired session, or inaccessible account data.")
    valid_fields = {f.name for f in fields(Session)}
    filtered_state = {k: v for k, v in record['state'].items() if k in valid_fields}
    session = Session(**filtered_state)
    session._raw_state = record['state']
    session._version = record['version']
    return session


def persist_session(session_id: str, session: Session, owner_id: str | None):
    try:
        STORE.update_session(session_id, owner_id, asdict(session), session._version)
    except ConflictError as exc:
        raise HTTPException(409, str(exc)) from exc


def current_question_spec(session: Session) -> dict | None:
    if session.question_index >= MAX_ANSWERS:
        return None
    if session.pending_question is not None:
        return session.pending_question
    return QUESTION_BANK[session.track][0]


def current_question(session: Session) -> str | None:
    q = current_question_spec(session)
    return q[session.language] if q else None


def provider() -> GnaniClient:
    return GnaniClient()


@app.get("/")
def home():
    """Send browser users to the canonical React frontend."""
    frontend_origin = os.getenv("IM_FRONTEND_ORIGIN", "http://127.0.0.1:8082").rstrip("/")
    return RedirectResponse(url=f"{frontend_origin}/", status_code=307)


@app.get("/api/status")
def status():
    gnani_on = provider().enabled
    return {"gnani_live": gnani_on,
            "stt_model": "prisma-v2.5", "tts_model": "timbre-v2.5",
            "evon_local_configured": bool(os.getenv("GNANI_EVON_BASE_URL", "").strip()),
            "gemini_question_refinement_configured": bool(os.getenv("GEMINI_API_KEY", "").strip()),
            "kv_cache_configured": bool(kv_cache_url()),
            "neural_enhancement_dependency_present": __import__("importlib.util", fromlist=["find_spec"]).find_spec("df") is not None,
            "tracks": TRACK_LABELS, "languages": SUPPORTED_LANGUAGES,
            "mode": "gnani_live" if gnani_on else "local_demo",
            "coach_version": "risk_aware_rubric_v3", "adaptive_followups": True, "provider_audio_consent_required": True,
            "auth_required": auth_required(), "storage": "sqlite_persistent",
            "verification": "key_configured_only_not_tested" if gnani_on else "key_missing"}


@app.get("/api/health")
def health():
    """Backward-compatible health route; a configured key is NOT proof of valid credentials."""
    is_configured = provider().enabled
    return {"status": "ok", "mode": "gnani_live" if is_configured else "mock",
            "provider_configured": is_configured,
            "stt_model": "prisma-v2.5", "tts_model": "timbre-v2.5"}


@app.post("/api/resume/extract")
async def extract_resume(file: UploadFile = File(...), user_id: str | None = Depends(current_owner)):
    """Extract text in memory; the original resume is never saved."""
    name = (file.filename or "").lower()
    if not name.endswith((".pdf", ".docx")):
        raise HTTPException(415, "Upload a PDF or DOCX resume.")
    data = await file.read(5_000_001)
    if len(data) > 5_000_000:
        raise HTTPException(413, "Resume exceeds the 5 MB limit.")
    try:
        if name.endswith(".pdf"):
            from pypdf import PdfReader
            reader = PdfReader(io.BytesIO(data))
            text = "\n".join(page.extract_text() or "" for page in reader.pages[:20])
        else:
            from docx import Document
            document = Document(io.BytesIO(data))
            text = "\n".join(p.text for p in document.paragraphs)
    except Exception as exc:
        raise HTTPException(422, "Could not read this resume file.") from exc
    text = text[:50_000].strip()
    if not text:
        raise HTTPException(422, "No selectable text found. Try a text-based PDF or paste highlights.")
    return {"text": text, "characters": len(text)}


@app.post("/api/session")
def start_session(request: StartRequest, user_id: str | None = Depends(current_owner)):
    if request.track not in QUESTION_BANK or request.language not in SUPPORTED_LANGUAGES:
        raise HTTPException(422, "Unsupported track or language.")
    session_id = str(uuid.uuid4())
    pending_q = None
    pending_kind = "core"
    pending_reason = ""
    personalized_seed = None
    if request.resume_text or request.github_repo:
        from personalization import INTRODUCE_YOURSELF_QUESTION, personalize_question_seed
        seed = personalize_question_seed(
            track=request.track,
            language=request.language,
            resume_text=request.resume_text,
            github_repo=request.github_repo,
        )
        if seed and request.allow_gemini:
            from gemini_questions import refine_personalized_seed
            seed = refine_personalized_seed(seed, "Technical candidate")
        if seed and "text" in seed:
            seed[request.language] = seed["text"]
        if seed:
            personalized_seed = seed
            pending_q = INTRODUCE_YOURSELF_QUESTION
            pending_kind = "introduction"
            pending_reason = "Candidate self-introduction before personalized follow-ups"

    session = Session(
        track=request.track,
        language=request.language,
        pending_question=pending_q,
        pending_kind=pending_kind,
        pending_reason=pending_reason,
        personalized_seed=personalized_seed,
    )
    STORE.create_session(session_id, asdict(session), user_id, SESSION_TTL_SECONDS)
    return {"session_id": session_id, "question": current_question(session),
            "question_number": 1, "total_questions": MAX_ANSWERS,
            "track": request.track, "language": request.language,
            "question_kind": pending_kind, "question_reason": pending_reason}


@app.post("/api/answer")
def answer(request: AnswerRequest, user_id: str | None = Depends(current_owner)):
    session = get_session(request.session_id, user_id)
    if session.question_index >= MAX_ANSWERS:
        raise HTTPException(409, "Interview already complete. Start a new session.")
    text = request.text.strip()
    if len(text) < 3:
        raise HTTPException(422, "Answer is too short.")
    q = current_question_spec(session)
    qtext = q[session.language]
    # The follow-up has its own expected concepts; do not score it against the
    # original prompt's rubric. Numerical scores are practice indicators only.
    fixed_index = 0 if session.question_index == 0 else 1 if session.question_index == 2 else None
    feedback = evaluate_for_app(text, q, session.language, session.track, fixed_index)
    session.answers.append({"question": qtext, "question_kind": session.pending_kind,
                            "question_reason": session.pending_reason,
                            "transcript": text, "feedback": feedback})
    session.question_index += 1
    done = session.question_index == MAX_ANSWERS
    if session.question_index == 1:
        if session.personalized_seed:
            session.pending_question = session.personalized_seed
            session.pending_kind = "personalized_project"
            session.pending_reason = "Technical question tailored to candidate GitHub project"
            feedback["follow_up"] = session.pending_question.get(session.language) or session.pending_question.get("text")
        else:
            question, reason, focus = select_followup(session.track, session.language, feedback)
            session.pending_question = question
            session.pending_kind = "adaptive"
            session.pending_reason = reason
            feedback["follow_up"] = question[session.language]
            feedback["follow_up_focus"] = focus
    elif session.question_index == 2:
        if session.personalized_seed and session.personalized_seed.get("achievement_question"):
            session.pending_question = session.personalized_seed["achievement_question"]
            session.pending_kind = "personalized_achievement"
            session.pending_reason = "Deep dive into candidate's demonstrated achievement from resume"
            feedback["follow_up"] = session.pending_question.get(session.language) or session.pending_question.get("text")
        else:
            session.pending_question = QUESTION_BANK[session.track][1]
            session.pending_kind = "core"
            session.pending_reason = "Returning to a separate topic for broader practice."
            feedback["follow_up"] = session.pending_question[session.language]
    else:
        session.pending_question = None
        session.pending_kind = "complete"
        session.pending_reason = ""
    conversational_prompt = None
    if not done:
        from adaptive import generate_dynamic_followup
        next_spec = current_question_spec(session)
        spoken_turn, ack = generate_dynamic_followup(
            transcript=text,
            feedback=feedback,
            next_question_spec=next_spec,
            language=session.language,
            question_index=session.question_index - 1,
            track=session.track,
        )
        spoken_turn, ack, cache_stats = KV_CACHE.bridge(
            owner_id=user_id, session_id=request.session_id,
            track=session.track, language=session.language, answers=session.answers,
            question=current_question(session) or "", fallback=(spoken_turn, ack),
        )
        conversational_prompt = spoken_turn
        feedback["conversational_acknowledgment"] = ack
        if cache_stats["status"] != "disabled":
            feedback["kv_cache"] = cache_stats
    else:
        KV_CACHE.release(user_id, request.session_id)

    persist_session(request.session_id, session, user_id)
    return {"transcript": text, "feedback": feedback, "completed": done,
            "answered": session.question_index, "total_questions": MAX_ANSWERS,
            "next_question": current_question(session),
            "conversational_prompt": conversational_prompt,
            "next_question_kind": session.pending_kind if not done else None,
            "next_question_reason": session.pending_reason if not done else None,
            "average_score": round(sum(a["feedback"]["score"] for a in session.answers) / len(session.answers))}


@app.get("/api/report/{session_id}")
def report(session_id: str, user_id: str | None = Depends(current_owner)):
    session = get_session(session_id, user_id)
    scores = [item["feedback"]["score"] for item in session.answers]
    dimension_max = {"relevance": 25, "technical_coverage": 35, "clarity": 20, "evidence": 20}
    dimension_averages = {
        key: round(sum(a.get("feedback", {}).get("dimensions", {}).get(key, 0) for a in session.answers) / len(session.answers), 1)
        for key in dimension_max
    } if session.answers else {}
    missing = {}
    for answer_item in session.answers:
        for concept in answer_item["feedback"].get("missing_concepts", []):
            missing[concept] = missing.get(concept, 0) + 1
    priorities = [concept for concept, _ in sorted(missing.items(), key=lambda p: (-p[1], p[0]))][:5]

    candidate_profile = {}
    seed = session.personalized_seed or getattr(session, "_raw_state", {}).get("personalized_seed")
    if seed:
        prof = seed.get("resume_profile") or {}
        github_prof = seed.get("github_profile") or {}
        candidate_profile = {
            "skills": prof.get("skills", []),
            "education": prof.get("education", []),
            "achievements": prof.get("achievements", []),
            "github_project": github_prof.get("name", "") or seed.get("anchor_tech", ""),
        }

    return {"title": "InterviewMirror AI practice report", "session_id": session_id,
            "created": session.created, "track": TRACK_LABELS.get(session.track, session.track),
            "language": SUPPORTED_LANGUAGES.get(session.language, session.language),
            "answered": len(session.answers),
            "total_questions": getattr(session, "_raw_state", {}).get("max_questions", getattr(session, "max_questions", MAX_ANSWERS)),
            "average_score": round(sum(scores) / len(scores)) if scores else None,
            "dimension_averages": dimension_averages, "dimension_max": dimension_max,
            "review_priorities": priorities,
            "candidate_profile": candidate_profile,
            "achievements_evaluated": candidate_profile.get("achievements", []),
            "github_repository_evaluated": candidate_profile.get("github_project", ""),
            "results": session.answers,
            "method": "risk_aware_rubric_v3",
            "note": "Uncalibrated transcript-only coaching. With the current STT/TTS key, feedback uses a heuristic rubric; no Evon semantic evaluation or validated hiring assessment is available."}


async def _verified_wav_upload(audio: UploadFile) -> tuple[bytes, dict]:
    """Validate format and size; never dispatch invalid audio to a paid provider."""
    if audio.content_type not in ALLOWED_AUDIO_MIME:
        raise HTTPException(415, "Submit a WAV file (16-bit mono, 16 kHz).")
    raw = await audio.read(MAX_AUDIO_BYTES + 1)
    await audio.close()
    if len(raw) > MAX_AUDIO_BYTES:
        raise HTTPException(413, "Recording too large. Record a shorter answer.")
    try:
        info = inspect_pcm16_wav(raw)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return raw, info


@app.post("/api/audio/check")
async def audio_check(audio: UploadFile = File(...), user_id: str | None = Depends(current_owner)):
    """Free offline microphone/encoder diagnostic; does not store or upload to Gnani."""
    _, info = await _verified_wav_upload(audio)
    return info


@app.post("/api/transcribe")
async def transcribe(audio: UploadFile = File(...), language: str = Form("en-IN"),
                     enhancement: str = Form("off"), consent: bool = Form(False), track: str = Form(""),
                     user_id: str | None = Depends(current_owner),
                     stt_model: str = Form("prisma-v2.5")):
    if stt_model not in {"prisma-v2.5", "prisma-v3.0"}:
        raise HTTPException(422, "Unsupported Prisma model.")
    v3_hints = language.split(",") if stt_model == "prisma-v3.0" else []
    valid_v3_hints = (1 <= len(v3_hints) <= 4 and all(hint in SUPPORTED_LANGUAGES for hint in v3_hints)
                      and len(set(v3_hints)) == len(v3_hints))
    if language not in SUPPORTED_LANGUAGES and not (stt_model == "prisma-v3.0"
                                                     and (language == "indic-auto" or valid_v3_hints)):
        raise HTTPException(422, "Unsupported language.")
    if track and track not in QUESTION_BANK:
        raise HTTPException(422, "Unsupported interview focus.")
    raw, info = await _verified_wav_upload(audio)
    if info["possibly_silent"]:
        raise HTTPException(422, "Recording appears silent. Check microphone input and retry before using Gnani credits.")
    if not consent:
        raise HTTPException(422, "Explicit consent is required before forwarding audio to Gnani.")
    try:
        processed, noise_info = await run_in_threadpool(enhance_pcm16_wav, raw, mode=enhancement)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    _reserve_provider_call()
    try:
        terms = [term for question in QUESTION_BANK.get(track, []) for term in question.get("keywords", [])]
        response = await run_in_threadpool(provider().transcribe, processed, language, terms,
                                           model_version=stt_model)
        # Do not expose recorded audio or secrets. Enhancement accuracy is unverified.
        return {**response, "audio_processing": noise_info}
    except GnaniError as exc:
        raise HTTPException(503, str(exc)) from exc


@app.post("/api/speak")
def speak(request: SpeakRequest, user_id: str | None = Depends(current_owner)):
    if request.language not in SUPPORTED_LANGUAGES:
        raise HTTPException(422, "Unsupported language.")
    _reserve_provider_call()
    try:
        data = provider().synthesize(request.text.strip(), request.language)
    except GnaniError as exc:
        raise HTTPException(503, str(exc)) from exc
    return Response(content=data, media_type="audio/wav", headers={"Cache-Control": "no-store"})


# Compatibility adapters for the known session-oriented Windows API routes.
# They use the very same Session objects, evaluator and Gnani client as the
# consolidated frontend. This is NOT a drop-in claim for the unavailable UI.
@app.post("/api/sessions")
def create_session_compat(request: StartRequest, user_id: str | None = Depends(current_owner)):
    data = start_session(request, user_id)
    return {**data, "current_question": data["question"], "answered": 0,
            "mode": "live" if provider().enabled else "mock"}


@app.get("/api/sessions/{session_id}")
def get_session_compat(session_id: str, user_id: str | None = Depends(current_owner)):
    session = get_session(session_id, user_id)
    return {
        "session_id": session_id, "track": session.track, "language": session.language,
        "current_question": current_question(session),
        "question_number": min(session.question_index + 1, MAX_ANSWERS),
        "answered": len(session.answers), "completed": session.question_index >= MAX_ANSWERS,
        "answers": session.answers,
    }


@app.get("/api/sessions/{session_id}/question-audio")
def question_audio_compat(session_id: str, user_id: str | None = Depends(current_owner)):
    session = get_session(session_id, user_id)
    question = current_question(session)
    if question is None:
        raise HTTPException(409, "Interview already completed.")
    return speak(SpeakRequest(text=question, language=session.language), user_id)


@app.post("/api/sessions/{session_id}/answers")
async def submit_answer_compat(
    session_id: str,
    audio: UploadFile | None = File(None),
    transcript: str | None = Form(None),
    mock_transcript: str | None = Form(None),
    enhancement: str = Form("off"),
    consent: bool = Form(False),
    user_id: str | None = Depends(current_owner),
):
    session = get_session(session_id, user_id)
    text = (transcript or mock_transcript or "").strip()
    source = "typed" if text else "gnani_prisma"
    stt_metadata = None
    if not text:
        if audio is None:
            raise HTTPException(422, "Provide a transcript or a 16 kHz mono WAV recording.")
        stt_metadata = await transcribe(audio, session.language, enhancement, consent,
                                        track="", user_id=user_id, stt_model="prisma-v2.5")
        text = stt_metadata["transcript"]
    # The UI's mock transcript field never masquerades as an STT response.
    result = answer(AnswerRequest(session_id=session_id, text=text), user_id)
    return {**result, "source": source, "stt": stt_metadata}


@app.get("/api/diagnostics")
def diagnostics(user_id: str | None = Depends(current_owner)):
    """Safe configuration snapshot; deliberately never echoes credentials."""
    configured = provider().enabled
    return {
        "backend": "ok", "gnani_key_configured": configured,
        "gnani_live_verified": False,
        "verification_note": "This endpoint does not call Gnani. Use verify_live.py for a real API test.",
        "voice_requests_enabled": configured, "audio_consent_required": True,
        "stt": {"model": "prisma-v2.5", "endpoint": "https://api.vachana.ai/stt/v3",
                "input": "WAV mono PCM16 8000 or 16000 Hz, <=30 seconds"},
        "tts": {"model": "timbre-v2.5", "endpoint": "https://api.vachana.ai/api/v1/tts/inference",
                "response": "binary WAV"},
        "interfaces": ["/api/session", "/api/answer", "/api/audio/check", "/api/transcribe", "/api/speak",
                       "/api/report/{session_id}", "/api/sessions", "/api/sessions/{session_id}/answers"],
    }


@app.delete("/api/session/{session_id}")
@app.delete("/api/sessions/{session_id}")
def delete_session(session_id: str, user_id: str | None = Depends(current_owner)):
    get_session(session_id, user_id)
    STORE.delete_session(session_id, user_id)
    KV_CACHE.release(user_id, session_id)
    return {"deleted": True, "session_id": session_id}


class CorrectionRequest(BaseModel):
    question_index: int = Field(ge=0, le=2)
    corrected_text: str = Field(min_length=3, max_length=4000)


@app.post("/api/sessions/{session_id}/correct")
def correct_session_answer(session_id: str, request: CorrectionRequest, user_id: str | None = Depends(current_owner)):
    session = get_session(session_id, user_id)
    if not (0 <= request.question_index < len(session.answers)):
        raise HTTPException(422, "Invalid question index.")
    ans = session.answers[request.question_index]
    corrected = request.corrected_text.strip()
    ans["edited_transcript"] = corrected
    ans["transcript"] = corrected
    fixed_index = 0 if request.question_index == 0 else 1 if request.question_index == 2 else None
    spec = QUESTION_BANK[session.track][0] if request.question_index == 0 else (
        QUESTION_BANK[session.track][1] if request.question_index == 2 else {"keywords": []}
    )
    if request.question_index == 1:
        spec[session.language] = ans["question"]
    new_feedback = evaluate_for_app(corrected, spec, session.language, session.track, fixed_index)
    ans["feedback"] = new_feedback
    persist_session(session_id, session, user_id)
    KV_CACHE.release(user_id, session_id)
    return {"corrected": True, "answer": ans, "session_id": session_id}


from metrics import SessionMetrics
_GLOBAL_METRICS = SessionMetrics()


@app.get("/api/metrics")
def get_metrics(user_id: str | None = Depends(current_owner)):
    base_summary = _GLOBAL_METRICS.summary()

    # Aggregate across persisted sessions in SQLite STORE
    try:
        with STORE.connect() as db:
            query = "SELECT state_json FROM interviews"
            params = []
            if user_id:
                query += " WHERE owner_id = ?"
                params.append(user_id)
            rows = db.execute(query, params).fetchall()

            stored_sessions = 0
            for (state_json,) in rows:
                try:
                    state_obj = json.loads(state_json)
                    m = state_obj.get("metrics")
                    if not isinstance(m, dict):
                        continue
                    stored_sessions += 1
                    base_summary["connection_successes"] += m.get("connection_successes", 0)
                    base_summary["connection_failures"] += m.get("connection_failures", 0)
                    base_summary["dropped_frames"] += m.get("dropped_frames", 0)
                    base_summary["vad_errors"] += m.get("vad_errors", 0)
                    base_summary["provider_stt_calls"] += m.get("provider_stt_calls", 0)
                    base_summary["provider_tts_calls"] += m.get("provider_tts_calls", 0)
                    base_summary["frames_sent"] += m.get("frames_sent", 0)
                    base_summary["transcripts_received"] += m.get("transcripts_received", 0)

                    counters = m.get("counters", {})
                    if "counters" in base_summary and isinstance(counters, dict):
                        for k, v in counters.items():
                            if isinstance(v, (int, float)):
                                base_summary["counters"][k] = base_summary["counters"].get(k, 0) + v
                except Exception:
                    continue
            base_summary["aggregated_sessions"] = stored_sessions
    except Exception as exc:
        logger.warning("Error aggregating metrics from store: %s", exc)

    return base_summary


from ws_router import ws_router
app.include_router(ws_router)
recruiting.install(app, lambda: STORE, current_owner, get_session)




