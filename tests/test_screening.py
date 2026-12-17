from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient
from twilio.request_validator import RequestValidator

import main
import recruiting
import screening_phone
from auth_service import issue_token
from storage import SQLiteStore

BASE = "/api/screening"
CONSENT = {"consent": True, "version": 1}


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.setenv("IM_AUTH_REQUIRED", "true")
    monkeypatch.setenv("IM_JWT_SECRET", "x" * 48)
    monkeypatch.setenv("IM_CALL_ORIGIN", "https://test.invalid")
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "test-key")
    monkeypatch.setenv("TWILIO_ACCOUNT_SID", "ACtest")
    monkeypatch.setenv("TWILIO_FROM", "+12025550100")
    monkeypatch.setenv("IM_CALL_ALLOWLIST", "+12025550101")
    monkeypatch.delenv("IM_CRM_WEBHOOK", raising=False)
    dates = [
        (datetime.now(UTC) + timedelta(days=i)).strftime("%Y-%m-%dT09:00Z")
        for i in (1, 2)
    ]
    monkeypatch.setenv("IM_SCREEN_SLOTS", ",".join(dates))
    store = SQLiteStore(tmp_path / "test.db")
    monkeypatch.setattr(main, "STORE", store)

    def account(name):
        owner = store.create_user(name + "@example.org", "unused")
        client = TestClient(
            main.app, headers={"Authorization": "Bearer " + issue_token(owner)}
        )
        sid = client.post("/api/session", json={"track": "ai"}).json()["session_id"]
        assert client.post(
            "/api/answer",
            json={
                "session_id": sid,
                "text": "I tested Python and FastAPI for project ExamplePrivate.",
            },
        ).is_success
        return client, {"consent": True, "availability": "Evenings", "session_id": sid}

    return account("one"), account("two"), dates


def test_permissions_recall_and_erasure(setup, monkeypatch):
    (a, body), (b, _), _ = setup
    assert TestClient(main.app).get(BASE).status_code == 401
    assert a.post(BASE, json={**body, "consent": False}).status_code == 422
    assert b.post(BASE, json=body).status_code == 404
    result = a.post(BASE, json=body).json()
    assert result["mentions"] == ["Python", "FastAPI"]
    assert "ExamplePrivate" not in str(result)
    assert b.get(BASE).status_code == 404
    sid = a.post("/api/session", json={}).json()["session_id"]
    assert sid != body["session_id"]
    monkeypatch.setattr(main, "STORE", SQLiteStore(main.STORE.path))
    assert "Evenings" in a.get(BASE).json()["follow_up"]
    assert a.post(BASE, json=body).status_code == 409
    assert (
        a.post(BASE, json={**body, "version": 1, "availability": "Morning"}).json()[
            "availability"
        ]
        == "Morning"
    )
    assert a.delete(BASE).is_success
    assert a.get(BASE).status_code == 404


def test_cascade_and_expiry(setup):
    (a, body), (b, other), _ = setup
    a.post(BASE, json=body)
    b.post(BASE, json=other)
    assert a.delete("/api/auth/me").is_success
    with main.STORE.connect() as db:
        assert db.execute("select count(*) from screening").fetchone()[0] == 1
        db.execute("update screening set expires=0")
    assert b.get(BASE).status_code == 404


def test_concurrent_booking_and_reschedule(setup):
    (a, body), (b, other), dates = setup
    a.post(BASE, json=body)
    b.post(BASE, json=other)

    def submit(c):
        return c.post(BASE + "/book", json={**CONSENT, "slot": dates[0]}).status_code

    with ThreadPoolExecutor(2) as pool:
        statuses = list(pool.map(submit, [a, b]))
    assert sorted(statuses) == [200, 409]
    winner = [a, b][statuses.index(200)]
    assert submit(winner) == 409
    old = winner.get(BASE + "/calendar.ics").text
    assert winner.post(
        BASE + "/book", json={**CONSENT, "version": 2, "slot": dates[1]}
    ).is_success
    new = winner.get(BASE + "/calendar.ics").text
    assert old.split("UID:")[1].splitlines()[0] == new.split("UID:")[1].splitlines()[0]
    assert "SEQUENCE:3" in new and "DTEND" in new
    assert dates[0] in winner.get(BASE).json()["available_slots"]


def test_crm_preview_retries_and_errors(setup, monkeypatch):
    (c, body), _, _ = setup
    record = c.post(BASE, json=body).json()
    assert c.post(BASE + "/crm", json=CONSENT).status_code == 503
    monkeypatch.setenv("IM_CRM_WEBHOOK", "https://crm.invalid/in")
    monkeypatch.setenv("IM_CRM_TOKEN", "placeholder")
    seen = []

    def fake(url, **kwargs):
        assert kwargs["json"] == record
        seen.append(kwargs["headers"]["Idempotency-Key"])
        return httpx.Response(
            503 if len(seen) == 1 else 200, request=httpx.Request("POST", url)
        )

    monkeypatch.setattr(recruiting.httpx, "post", fake)
    assert (
        c.post(BASE + "/crm", json={"consent": False, "version": 1}).status_code == 422
    )
    assert c.post(BASE + "/crm", json=CONSENT).status_code == 502
    assert c.post(BASE + "/crm", json=CONSENT).is_success
    assert len(seen) == 2 and seen[0] == seen[1]


@pytest.mark.parametrize("decline", [True, False])
def test_signed_call(setup, decline):
    (c, body), _, dates = setup
    record = c.post(BASE, json=body).json()
    with patch("twilio.rest.Client") as client:
        start = client.return_value.calls.create
        for number, consent in [("+12025550101", False), ("+12025550102", True)]:
            with pytest.raises(ValueError):
                screening_phone.dial(main.STORE, record["id"], number, consent)
        start.assert_not_called()
        screening_phone.dial(main.STORE, record["id"], "+12025550101", True)
        with pytest.raises(ValueError):
            screening_phone.dial(main.STORE, record["id"], "+12025550101", True)
        url = start.call_args.kwargs["url"][:-1]

    def send(step, **values):
        data = {"CallSid": "CA123", **values}
        target = url + str(step)
        signature = RequestValidator("test-key").compute_signature(target, data)
        return c.post(target, data=data, headers={"X-Twilio-Signature": signature})

    assert c.post(url + "0").status_code == 403
    assert "consent" in send(0).text
    assert send(0).status_code == 409
    assert send(1, CallSid="wrong", Digits="1").status_code == 409
    if decline:
        assert "Goodbye" in send(1, Digits="2").text
        assert send(2, SpeechResult="React").status_code == 409
        return
    assert "skills" in send(1, Digits="1").text
    assert "available" in send(2, SpeechResult="React and SQL").text
    assert "UTC" in send(3, SpeechResult="Tomorrow morning").text
    assert "booked" in send(4, Digits="1").text
    saved = c.get(BASE).json()
    assert {"React", "SQL"} <= set(saved["mentions"])
    assert saved["slot"] == dates[0] and saved["availability"] == "Tomorrow morning"
    assert send(4, Digits="1").status_code == 409


def test_near_expiry_and_unpublished_slot(setup):
    (c, body), _, dates = setup
    c.post(BASE, json=body)
    with main.STORE.connect() as db:
        db.execute("UPDATE screening SET expires = strftime('%s','now') + 120")
    assert c.get(BASE).json()["available_slots"] == []
    assert c.post(BASE + "/book", json={**CONSENT, "slot": dates[0]}).status_code == 409


def test_multisession_transport():
    from eval_harness.ws_load import run

    assert run(4)["answers_verified"] == 12
