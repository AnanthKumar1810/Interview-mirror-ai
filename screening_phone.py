"""Operator-only outbound calls. Signed, short-lived, ordered Twilio callbacks."""

import argparse
import json
import os
import re
import secrets
import time
from datetime import datetime
from urllib.parse import urlsplit

from fastapi import HTTPException, Request, Response
from starlette.concurrency import run_in_threadpool

from recruiting import book, expire, mentions, slots, update


def base_url():
    base = os.getenv("IM_CALL_ORIGIN", "").rstrip("/")
    parts = urlsplit(base)
    if (
        parts.scheme != "https"
        or not parts.hostname
        or parts.path
        or parts.query
        or parts.fragment
    ):
        raise HTTPException(503, "Configure a public HTTPS origin")
    return base + "/api/screening/voice/"


def dial(store, screen_id, number, consent=False):
    if (
        not consent
        or number not in os.getenv("IM_CALL_ALLOWLIST", "").split(",")
        or not re.fullmatch(r"\+[1-9]\d{7,14}", number)
    ):
        raise ValueError(
            "Require explicit prior consent and an allowlisted E.164 number"
        )
    from twilio.rest import Client

    client = Client(os.environ["TWILIO_ACCOUNT_SID"], os.environ["TWILIO_AUTH_TOKEN"])
    source = os.environ["TWILIO_FROM"]
    key = secrets.token_hex(24)
    url = base_url() + key + "/0"
    with store.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        expire(db)
        row = db.execute("SELECT * FROM screening WHERE id=?", (screen_id,)).fetchone()
        if not row or (row["call_until"] or 0) > time.time():
            raise ValueError("Missing screening or call cooldown active")
        update(
            db,
            dict(row),
            call_key=key,
            call_until=int(time.time()) + 600,
            call_step=0,
            call_sid=None,
        )
    # An indeterminate timeout must not immediately trigger a second paid call.
    return client.calls.create(
        to=number, from_=source, url=url, method="POST", time_limit=300
    ).sid


def respond(store, key, step, form):
    from twilio.twiml.voice_response import VoiceResponse

    voice = VoiceResponse()
    with store.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        now = time.time()
        row = db.execute(
            "SELECT * FROM screening WHERE call_key=? AND call_until>? AND expires>?",
            (key, now, now),
        ).fetchone()
        sid = form.get("CallSid")
        if (
            not row
            or not sid
            or (row["call_sid"] and row["call_sid"] != sid)
            or step != row["call_step"]
        ):
            raise HTTPException(409, "Expired or stale call step")
        row = dict(row)

        def finish(message):
            update(db, row, call_key=None)
            voice.say(message)
            voice.hangup()
            return str(voice)

        speech = " ".join(form.get("SpeechResult", "").split())[:120]
        digit = form.get("Digits")
        if step == 0:
            prompt = (
                "This is InterviewMirror's automated screening call. Press 1 to consent "
                "to speech processing and saving skills and availability, or hang up to decline."
            )
        elif step == 1:
            if digit != "1":
                return finish("Goodbye.")
            prompt = "Which technical skills would you like to highlight?"
        elif step in (2, 3):
            if not speech or speech.lower().strip(".!") in {
                "cancel",
                "stop",
                "goodbye",
            }:
                return finish("Screening stopped.")
            if step == 2:
                skills = sorted(set(json.loads(row["skills"])) | set(mentions(speech)))
                row = update(db, row, skills=json.dumps(skills))
                prompt = "When are you available for an interview? Say unchanged to keep your previous preference."
            else:
                if speech.lower().rstrip(".") != "unchanged":
                    row = update(db, row, availability=speech)
                taken = {
                    r[0]
                    for r in db.execute(
                        "SELECT slot FROM screening WHERE slot IS NOT NULL"
                    )
                }
                choices = [s for s in slots(row["expires"]) if s not in taken][:3]
                if not choices:
                    return finish("Thank you. No new slots are available.")
                row = update(db, row, offered=json.dumps(choices))
                prompt = "Choose a new interview time in UTC. This replaces any previous booking. "
                for n, slot in enumerate(choices, 1):
                    when = datetime.strptime(slot, "%Y-%m-%dT%H:%MZ")
                    prompt += f"Press {n} for {when:%B %d at %H:%M}. "
                prompt += "Or hang up to keep your current schedule."
        elif step == 4:
            choices = json.loads(row["offered"])
            if digit not in [str(i + 1) for i in range(len(choices))]:
                return finish("Schedule unchanged.")
            try:
                book(db, row, choices[int(digit) - 1])
            except HTTPException as exc:
                if exc.status_code != 409:
                    raise
                return finish("That slot is unavailable. Schedule unchanged.")
            voice.say("Interview booked. Thank you.")
            voice.hangup()
            return str(voice)
        else:
            raise HTTPException(409, "Unexpected step")
        gather = voice.gather(
            action=base_url() + key + f"/{step + 1}",
            method="POST",
            timeout=6,
            **(
                {"input": "dtmf", "num_digits": 1}
                if step in (0, 3)
                else {"input": "speech", "language": "en-IN", "speech_timeout": 2}
            ),
        )
        gather.say(prompt)
        voice.hangup()
        update(db, row, call_sid=sid, call_step=step + 1)
        return str(voice)


def install_callback(app, store):
    @app.post("/api/screening/voice/{key}/{step}")
    async def voice(key: str, step: int, request: Request):
        token = os.getenv("TWILIO_AUTH_TOKEN")
        if not token or not os.getenv("IM_CALL_ORIGIN"):
            raise HTTPException(404, "Calling disabled")
        from twilio.request_validator import RequestValidator

        form = await request.form()
        url = base_url() + key + f"/{step}"
        if not RequestValidator(token).validate(
            url, form, request.headers.get("X-Twilio-Signature", "")
        ):
            raise HTTPException(403, "Invalid callback signature")
        result = await run_in_threadpool(respond, store(), key, step, form)
        return Response(result, media_type="application/xml")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Place one paid, consented screening call"
    )
    parser.add_argument("screen_id")
    parser.add_argument("--confirm-prior-consent", action="store_true")
    args = parser.parse_args()
    from main import STORE

    print(
        dial(
            STORE, args.screen_id, os.environ["IM_CALL_TO"], args.confirm_prior_consent
        )
    )
