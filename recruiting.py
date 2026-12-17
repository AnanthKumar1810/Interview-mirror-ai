"""Opt-in screening records. No raw answers, phone numbers or audio in this table."""

import json
import os
import re
import sqlite3
import time
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from fastapi import Depends, HTTPException, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field, StrictBool

SKILLS = (
    "Python",
    "FastAPI",
    "SQL",
    "Java",
    "JavaScript",
    "React",
    "Docker",
    "PyTorch",
    "Git",
    "WebRTC",
    "TypeScript",
    "AWS",
    "C++",
    "Excel",
)
TTL = 30 * 86400


def mentions(text):
    # These are mentions only. Negation and proficiency need human review.
    return [
        skill
        for skill in SKILLS
        if re.search(rf"(?<!\w){re.escape(skill)}(?!\w)", text, re.IGNORECASE)
    ]


def slots(expires):
    """Operator publishes whole UTC half-hour starts, all for one interviewer."""
    result = []
    for item in os.getenv("IM_SCREEN_SLOTS", "").split(","):
        if item.strip():
            try:
                dt = datetime.strptime(item.strip(), "%Y-%m-%dT%H:%MZ").replace(
                    tzinfo=UTC
                )
            except ValueError as exc:
                raise HTTPException(503, "Invalid UTC slot configuration") from exc
            if dt.minute not in (0, 30):
                raise HTTPException(503, "Expected half-hour slots")
            if time.time() < dt.timestamp() + 1800 < expires:
                result.append(dt.strftime("%Y-%m-%dT%H:%MZ"))
    return sorted(set(result))


def expire(db):
    db.execute("DELETE FROM screening WHERE expires<=?", (time.time(),))


def read(db, owner):
    row = db.execute(
        "SELECT * FROM screening WHERE owner=? AND expires>?", (owner, time.time())
    ).fetchone()
    if not row:
        raise HTTPException(404, "No current screening")
    return dict(row)


def public(row):
    skills = json.loads(row["skills"])
    return {
        "id": row["id"],
        "version": row["version"],
        "mentions": skills,
        "availability": row["availability"],
        "slot": row["slot"],
        "expires": row["expires"],
        "summary": f"Skills mentioned: {', '.join(skills) or 'none detected'}. "
        f"Availability: {row['availability'] or 'pending'}. "
        f"Interview: {row['slot'] or 'unconfirmed'}.",
        "follow_up": f"Is your previous availability still correct ({row['availability']})?"
        if row["availability"]
        else "When are you available?",
    }


def update(db, row, **changes):
    allowed = {
        "availability",
        "skills",
        "slot",
        "call_key",
        "call_sid",
        "call_step",
        "call_until",
        "offered",
    }
    if not set(changes) <= allowed:
        raise ValueError("Invalid screening field")
    fields = ", ".join(f"{key}=?" for key in changes)
    try:
        result = db.execute(
            f"UPDATE screening SET {fields}, version=version+1 WHERE id=? AND version=?",
            (*changes.values(), row["id"], row["version"]),
        )
    except sqlite3.IntegrityError as exc:
        raise HTTPException(409, "Slot already taken") from exc
    if not result.rowcount:
        raise HTTPException(409, "Reload the screening before retrying")
    return read(db, row["owner"])


def book(db, row, slot):
    if slot not in slots(row["expires"]):
        raise HTTPException(409, "Select a published future slot")
    return update(db, row, slot=slot, call_key=None, call_step=0)


class Consent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    consent: StrictBool


class Capture(Consent):
    session_id: str = Field(min_length=1, max_length=100)
    availability: str = Field(min_length=1, max_length=120)
    version: int = Field(default=0, ge=0)


class Confirm(Consent):
    version: int = Field(ge=1)


class Booking(Confirm):
    slot: str


def sync(record):
    url = os.getenv("IM_CRM_WEBHOOK", "")
    token = os.getenv("IM_CRM_TOKEN", "")
    if urlsplit(url).scheme != "https" or not urlsplit(url).hostname or not token:
        raise HTTPException(503, "CRM export disabled")
    key = f"{record['id']}-{record['version']}"
    try:
        response = httpx.post(
            url,
            json=record,
            headers={"Authorization": f"Bearer {token}", "Idempotency-Key": key},
            timeout=5,
            follow_redirects=False,
        )
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise HTTPException(
            502, "CRM did not confirm delivery. Retry the same version."
        ) from exc
    return {"delivered": True, "key": key}


def install(app, store, current_owner, get_session):
    @app.get("/api/screening/workbench", include_in_schema=False)
    def workbench():
        return FileResponse(Path(__file__).parent / "static" / "screening.html")

    @app.get("/realtime-client.js", include_in_schema=False)
    def voice_client():
        return FileResponse(
            Path(__file__).parent / "frontend" / "public" / "realtime-client.js",
            media_type="text/javascript",
        )

    @app.get("/audio-worklet.js", include_in_schema=False)
    def worklet():
        return FileResponse(
            Path(__file__).parent / "frontend" / "public" / "audio-worklet.js",
            media_type="text/javascript",
        )

    identity = Depends(current_owner)

    def owner(user=identity):
        if not user:
            raise HTTPException(401, "Screening requires an authenticated account")
        return user

    account = Depends(owner)

    def check(body):
        if not body.consent:
            raise HTTPException(422, "Explicit consent required")

    def existing(db, user, body):
        check(body)
        db.execute("BEGIN IMMEDIATE")
        expire(db)
        row = read(db, user)
        if row["version"] != body.version:
            raise HTTPException(409, "Refresh the preview")
        return row

    @app.post("/api/screening")
    def capture(body: Capture, user=account):
        check(body)
        session = get_session(body.session_id, user)
        if not session.answers or not body.availability.strip():
            raise HTTPException(422, "An answer and availability are required")
        text = " ".join(
            a.get("edited_transcript") or a.get("transcript", "")
            for a in session.answers
        )
        skills = json.dumps(mentions(text))
        with store().connect() as db:
            db.execute("BEGIN IMMEDIATE")
            expire(db)
            if body.version:
                row = read(db, user)
                if row["version"] != body.version:
                    raise HTTPException(409, "Refresh the preview")
                row = update(
                    db,
                    row,
                    skills=skills,
                    availability=body.availability.strip(),
                    call_key=None,
                )
            else:
                try:
                    db.execute(
                        """INSERT INTO screening(id,owner,skills,availability,expires)
                        VALUES(?,?,?,?,?)""",
                        (
                            uuid.uuid4().hex,
                            user,
                            skills,
                            body.availability.strip(),
                            int(time.time()) + TTL,
                        ),
                    )
                except sqlite3.IntegrityError as exc:
                    raise HTTPException(409, "Review existing memory first") from exc
                row = read(db, user)
        return public(row)

    @app.get("/api/screening")
    def recall(user=account):
        with store().connect() as db:
            expire(db)
            row = read(db, user)
            taken = {
                r[0]
                for r in db.execute("SELECT slot FROM screening WHERE slot IS NOT NULL")
            }
            return {
                **public(row),
                "available_slots": [s for s in slots(row["expires"]) if s not in taken],
            }

    @app.delete("/api/screening")
    def forget(user=account):
        with store().connect() as db:
            db.execute("DELETE FROM screening WHERE owner=?", (user,))
        return {"deleted": True}

    @app.post("/api/screening/book")
    def schedule(body: Booking, user=account):
        with store().connect() as db:
            row = existing(db, user, body)
            return public(book(db, row, body.slot))

    @app.get("/api/screening/calendar.ics")
    def calendar(user=account):
        with store().connect() as db:
            row = read(db, user)
        if not row["slot"]:
            raise HTTPException(409, "No confirmed slot")
        start = datetime.strptime(row["slot"], "%Y-%m-%dT%H:%MZ")
        fmt = "%Y%m%dT%H%M%SZ"
        lines = [
            "BEGIN:VCALENDAR",
            "VERSION:2.0",
            "PRODID:-//InterviewMirror//Screening//EN",
            "BEGIN:VEVENT",
            f"UID:{row['id']}@interviewmirror.local",
            f"SEQUENCE:{row['version']}",
            "DTSTAMP:" + datetime.now(UTC).strftime(fmt),
            "DTSTART:" + start.strftime(fmt),
            "DTEND:" + (start + timedelta(minutes=30)).strftime(fmt),
            "SUMMARY:InterviewMirror interview",
            "END:VEVENT",
            "END:VCALENDAR",
            "",
        ]
        return Response("\r\n".join(lines), media_type="text/calendar")

    @app.post("/api/screening/crm")
    def export(body: Confirm, user=account):
        with store().connect() as db:
            record = public(existing(db, user, body))
        return sync(record)

    from screening_phone import install_callback

    install_callback(app, store)
