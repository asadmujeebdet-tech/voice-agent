"""Chromium end-to-end test. Only Google, Whisper and the OS vault are synthetic here."""

import os
import tempfile
import threading
import time
from datetime import timedelta
import wave, math, struct
from pathlib import Path

import uvicorn
from playwright.sync_api import expect, sync_playwright

sandbox = tempfile.TemporaryDirectory()
os.environ["LOCALAPPDATA"] = sandbox.name
from agent.auth import OAuth
from agent.core import ORIGIN, Settings
from agent.reports import Batch, Row, number
from agent.server import Service, create
from agent.speech import pcm
from tests.test_auth import Memory
from tests.test_google import account

s = Service(Settings(), OAuth(Memory()))
s.planner.status = lambda: "Offline"
s.stt.ready = lambda: True


def listen(data, language):
    assert len(pcm(data)) >= 3200
    return {"text": "AdMob revenue last 7 days", "language": "en"}


s.stt.transcribe = listen
server = uvicorn.Server(
    uvicorn.Config(
        create(s),
        host="127.0.0.1",
        port=8765,
        access_log=False,
        log_level="warning",
        ws="websockets-sansio",
    )
)
threading.Thread(target=server.run, daemon=True).start()
for _ in range(100):
    if server.started:
        break
    time.sleep(0.1)
assert server.started


def read(r, p, w):
    return Batch(
        "USD",
        [
            Row(str(w[0] + timedelta(days=i)), "x", "App", {"revenue": number(v)})
            for i, v in enumerate(
                [8, 12, 15, 7, 20, 12, 13] if r.owner == "a" * 64 else [21]
            )
            if w[0] + timedelta(days=i) <= w[1]
        ],
    )


s.registry.readers["admob"] = read


def discover(key):
    r = account("admob")
    r.owner = key
    r.name = "Publisher " + key[0]
    r.id = "pub-" + ("1" if key[0] == "a" else "2") * 16
    return [r], []


s.google.discover = discover
fixture = Path(sandbox.name) / "input.wav"
with wave.open(str(fixture), "wb") as wav:
    wav.setparams((1, 2, 16000, 0, "NONE", ""))
    tone = b"".join(
        struct.pack("<h", int(12000 * math.sin(i * 0.15))) for i in range(14400)
    )
    wav.writeframes(bytes(8000) + tone + bytes(128000))
with sync_playwright() as pw:
    b = pw.chromium.launch(
        executable_path=os.getenv("CHROMIUM_BIN"),
        args=[
            "--use-file-for-fake-audio-capture=" + str(fixture),
            "--use-fake-device-for-media-stream",
            "--use-fake-ui-for-media-stream",
        ],
    )
    p = b.new_page(viewport={"width": 1440, "height": 900})
    p.set_default_timeout(9000)
    errors = []
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.on("console", lambda m: print(m.text) if m.type == "error" else None)
    p.goto(ORIGIN + "/#" + s.launch)
    p.wait_for_selector(".connect")
    assert not p.locator(".prompts").count()
    p.get_by_text("Dictation", exact=True).click()
    p.locator(".mic").click()
    p.wait_for_selector(".record")
    p.wait_for_timeout(1250)
    p.locator(".mic").click()
    expect(p.locator(".composer input")).to_have_value("AdMob revenue last 7 days")
    p.set_viewport_size({"width": 390, "height": 844})
    p.wait_for_timeout(200)
    assert p.evaluate("document.documentElement.scrollWidth") <= 390
    p.set_viewport_size({"width": 1350, "height": 850})
    p.locator(".connect").click()
    for letter in "ab":
        s.auth.vault[letter * 64] = {"email": letter + "@example.invalid"}
    p.get_by_text("Refresh", exact=True).click()
    p.locator("article .row").first.wait_for()
    p.get_by_text("Voice Assistant", exact=True).first.click()

    def ask(text):
        p.locator(".composer input").fill(text)
        p.locator(".send").click()

    ask("Could you show me AdMob earnings for the last 7 days?")
    p.get_by_role("button", name="Publisher a", exact=False).click()
    expect(p.locator(".results")).to_contain_text("87 USD")
    expect(p.locator(".chart")).to_be_visible()
    ask("And yesterday?")
    expect(p.locator(".results")).to_contain_text("8 USD")
    p.get_by_label("Reporting account").select_option("__all__")
    ask("AdMob earnings yesterday")
    expect(p.locator(".results")).to_contain_text("29 USD")
    p.get_by_label("Reporting account").select_option(discover("b" * 64)[0][0].key)
    p.get_by_text("Hands-free", exact=True).click()
    p.locator(".mic").click()
    expect(p.locator(".results")).to_contain_text("21 USD", timeout=15000)
    expect(p.locator(".results")).to_contain_text("b@example.invalid")
    p.get_by_title("Stop listening").first.click()
    p.get_by_text("Session History", exact=True).first.click()
    p.locator(".row").first.click()
    expect(p.locator(".results")).to_contain_text("21 USD")
    assert not errors, errors
    print(
        "PASS: dictation, responsive layout, multiple identities, typed conversation, all accounts, authenticated microphone stream, scoped answer, history"
    )
    b.close()
server.should_exit = True
