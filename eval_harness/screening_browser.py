"""Run in a separate process with Playwright, fake microphone input and synthetic STT/TTS."""

import os
import tempfile
import threading
import time
import uuid
from datetime import UTC, datetime, timedelta

import uvicorn
from playwright.sync_api import expect, sync_playwright


def run():
    with tempfile.TemporaryDirectory() as folder:
        os.environ.update(
            IM_DATABASE_PATH=folder + "/temp.db",
            IM_AUTH_REQUIRED="true",
            IM_JWT_SECRET=uuid.uuid4().hex,
            IM_SCREEN_SLOTS=",".join(
                (datetime.now(UTC) + timedelta(days=n)).strftime("%Y-%m-%dT10:00Z")
                for n in (1, 2)
            ),
            GNANI_API_KEY="fake",
            IM_KV_CACHE_URL="",
            IM_CRM_WEBHOOK="",
            IM_ENV="development",
            TWILIO_AUTH_TOKEN="",
            IM_CALL_ORIGIN="",
        )
        import main
        import ws_router
        from gnani_streaming import PrismaEvent
        from tests.test_ws_router import DummyPrismaStreaming, DummyTimbreStreaming

        class LocalSTT(DummyPrismaStreaming):
            async def send_audio(self, frame):
                self.audio_sent.append(frame)
                if len(self.audio_sent) == 5:
                    self._events_queue.put_nowait(
                        PrismaEvent(
                            event="transcript",
                            transcript="I tested SQL queries with React.",
                            is_final=True,
                        )
                    )

        ws_router.PrismaStreamingClient = LocalSTT
        ws_router.TimbreStreamingClient = DummyTimbreStreaming
        port = 18762
        server = uvicorn.Server(
            uvicorn.Config(main.app, host="127.0.0.1", port=port, log_level="warning")
        )
        t = threading.Thread(target=server.run, daemon=True)
        t.start()
        for i in range(100):
            if server.started:
                break
            time.sleep(0.04)
        assert server.started
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(
                    executable_path=os.getenv("IM_CHROMIUM"),
                    args=[
                        "--use-fake-device-for-media-stream",
                        "--use-fake-ui-for-media-stream",
                    ],
                )
                page = browser.new_page(viewport={"width": 390, "height": 850})
                page.set_default_timeout(6500)
                page.on("pageerror", lambda e: print(e))
                page.on("dialog", lambda dialog: dialog.accept())
                page.goto(f"http://127.0.0.1:{port}/api/screening/workbench")

                def login(mode):
                    page.fill("#email", "qa@example.org")
                    page.fill("#password", "qa-temporary-123")
                    page.click("button[value=" + mode + "]")
                    page.wait_for_selector("#desk")

                login("register")
                page.get_by_text("Try a new typed screening").click()
                page.click("#start")
                page.fill(
                    "#answer", "I used Python and FastAPI to build automated tests."
                )
                page.click("#submit")
                page.wait_for_selector("#start")
                page.fill("#availability", "After 6 PM IST")
                page.check("#consent")
                page.click("#save")
                expect(page.locator("#summary")).to_contain_text("FastAPI")
                page.click("#book")
                page.wait_for_selector("#calendar")
                with page.expect_download() as d:
                    page.click("#calendar")
                assert "BEGIN:VEVENT" in d.value.path().read_text()
                page.click("#book")
                expect(page.locator("#preview")).to_contain_text('"version": 3')
                page.screenshot(path=".data/screening-preview.png", full_page=True)
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                page.click("#exit")
                login("login")
                expect(page.locator("#follow")).to_contain_text("6 PM")
                page.get_by_text("Start a voice interview").click()
                page.check("#audioConsent")
                page.click("#speak")
                expect(page.locator("#heard")).to_contain_text("SQL", timeout=10000)
                page.wait_for_function(
                    "document.querySelector('#voiceState').textContent.includes('Listening') && document.querySelector('#voiceState').dataset.question === '2'"
                )
                page.click("#end")
                page.wait_for_selector("#speak")
                expect(page.locator("#sessions option")).to_have_count(2)
                page.click("#forget")
                expect(page.locator("#review")).to_be_hidden()
                print(
                    "PASS typed, booking, reschedule, ICS, mobile width, sign in, recall, simulated microphone STT, deletion",
                    len(LocalSTT.instances[0].audio_sent),
                )
                browser.close()
        finally:
            server.should_exit = True
            t.join(3)


if __name__ == "__main__":
    os.makedirs(".data", exist_ok=True)
    run()
