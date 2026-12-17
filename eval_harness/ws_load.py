"""Offline concurrency smoke test. Real ASGI/WebSocket handler, simulated speech providers."""

import argparse
import json
import os
import statistics
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from unittest.mock import patch

from fastapi.testclient import TestClient


def run(n):
    import main
    import ws_router
    from storage import SQLiteStore
    from tests.test_ws_router import DummyTimbreStreaming

    gate = Barrier(n, timeout=20)

    async def transcript(ctx):
        while ctx.active:
            pcm = await ctx.audio_to_stt.get()
            if pcm is None:
                return
            marker = int.from_bytes(pcm[:2], "little")
            ctx.accumulated_segments.append(
                f"I built a Python API for project number {marker}."
            )
            await ws_router._finalize_turn(ctx)

    def session(index):
        with TestClient(main.app).websocket_connect("/ws/interview") as ws:
            ws.send_json(
                {
                    "type": "session_start",
                    "protocol_version": "1.0",
                    "language": ["en-IN", "hi-IN", "te-IN"][index % 3],
                    "track": "ai",
                    "consent_given": True,
                }
            )
            sid = ws.receive_json()["session_id"]
            gate.wait()
            start = time.perf_counter()

            def until(kind):
                for _ in range(100):
                    packet = ws.receive()
                    if packet.get("text"):
                        msg = json.loads(packet["text"])
                        if msg["type"] == "error":
                            raise RuntimeError(msg["code"])
                        if msg["type"] == "turn_state" and msg["raw_state"] == kind:
                            return
                    if packet["type"] == "websocket.close":
                        raise RuntimeError("closed before " + kind)
                raise RuntimeError("missing " + kind)

            for turn in range(3):
                until("listening")
                ws.send_bytes((index * 10 + turn).to_bytes(2, "little") * 512)
            until("completed")
            return sid, 1000 * (time.perf_counter() - start)

    with (
        tempfile.TemporaryDirectory() as folder,
        patch.dict(
            os.environ,
            {"IM_AUTH_REQUIRED": "false", "GNANI_API_KEY": "", "IM_KV_CACHE_URL": ""},
        ),
        patch.object(main, "STORE", SQLiteStore(Path(folder) / "test.db")),
        patch.object(ws_router, "_gnani_stt_events", transcript),
        patch.object(ws_router, "TimbreStreamingClient", DummyTimbreStreaming),
    ):
        with ThreadPoolExecutor(n) as pool:
            results = list(pool.map(session, range(n)))
        if len({sid for sid, _ in results}) != n:
            raise RuntimeError("Duplicate session")
        for index, (sid, _) in enumerate(results):
            answers = main.STORE.get_session(sid, None)["state"]["answers"]
            if len(answers) != 3 or any(
                f"number {index * 10 + i}." not in a["transcript"]
                for i, a in enumerate(answers)
            ):
                raise RuntimeError("Missing, duplicated or mixed answers")
        return {
            "transport": "ASGI TestClient, synthetic STT/TTS",
            "concurrent": n,
            "completed": len(results),
            "answers_verified": 3 * n,
            "median_three_turn_ms": round(statistics.median(t for _, t in results), 1),
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--sessions", type=int, choices=range(1, 33), default=8)
    args = parser.parse_args()
    print(json.dumps(run(args.sessions)))
