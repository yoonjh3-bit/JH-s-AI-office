"""Meeting Studio draft QA: synthetic data only, no production writes."""
import functools
import http.server
import io
import threading
import wave
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[2]
handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT))
server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
threading.Thread(target=server.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{server.server_port}/meeting/draft-v14.html"

def wav_bytes():
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"\x00\x00" * 16000)
    return b.getvalue()

def check(label, fn):
    fn()
    print("PASS:", label, flush=True)

try:
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"])
        context = browser.new_context(viewport={"width":390,"height":844}, permissions=["microphone"], accept_downloads=True)
        # Disallow requests to external origins during the synthetic meeting tests.
        external = []
        def route(r):
            if r.request.url.startswith(f"http://127.0.0.1:{server.server_port}/") or r.request.url.startswith("blob:"):
                r.continue_()
            else:
                external.append(r.request.url)
                r.abort()
        context.route("**/*", route)
        page = context.new_page()
        page.set_default_timeout(12000)
        page.on("dialog", lambda d: d.accept())
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url)
        check("draft page loaded", lambda: expect(page.locator("header")).to_contain_text("DRAFT"))
        page.locator("#name").fill("QA synthetic meeting")
        page.locator("#transcript").fill("김팀장: 광고를 진행하지 않기로 결정.\n윤지혜: 예산은 추가 검토 후 확정.\n박매니저: 금요일까지 자료 제출.\n윤지혜: 담당자: 김팀장, 12월 23일까지 자료 작성.")
        page.get_by_role("button", name="자동 정리", exact=True).click()
        check("negative decision classified", lambda: expect(page.locator("#decisions")).to_have_value("김팀장: 광고를 진행하지 않기로 결정."))
        check("pending decision classified", lambda: expect(page.locator("#risks")).to_have_value("윤지혜: 예산은 추가 검토 후 확정."))
        check("speaker not inferred as owner", lambda: expect(page.locator("#rows .task").nth(0).locator("input").nth(2)).to_have_value(""))
        check("explicit owner extracted", lambda: expect(page.locator("#rows .task").nth(1).locator("input").nth(2)).to_have_value("김팀장"))
        data = wav_bytes()
        page.locator("#importAudio").set_input_files({"name":"synthetic.wav","mimeType":"audio/wav","buffer":data})
        page.wait_for_function("document.querySelector('#audio').readyState >= 1")
        check("imported synthetic WAV playable", lambda: expect(page.locator("#msg")).to_contain_text("불러오기 완료"))
        page.get_by_role("button", name="음성·회의록 통합 저장", exact=True).click()
        check("archive save committed", lambda: expect(page.locator("#msg")).to_contain_text("통합 저장 완료"))
        page.reload()
        page.locator("#archiveList").get_by_role("button", name="QA synthetic meeting", exact=False).click()
        check("archive restored after reload", lambda: expect(page.locator("#name")).to_have_value("QA synthetic meeting"))
        page.wait_for_function("document.querySelector('#audio').readyState >= 1")
        check("restored audio metadata", lambda: expect(page.locator("#msg")).to_contain_text("복원 완료"))
        with page.expect_download() as d:
            page.get_by_role("button", name="음성 저장", exact=True).click()
        assert Path(d.value.path()).read_bytes() == data, "restored WAV differs"
        print("PASS: restored audio bytes identical", flush=True)
        page.locator("#consent").check()
        page.locator("#speechOpt").uncheck()
        page.locator("#start").click()
        check("fake microphone recording", lambda: expect(page.locator("#state")).to_have_text("녹음 중"))
        page.wait_for_timeout(1200)
        page.locator("#pause").click()
        check("pause", lambda: expect(page.locator("#state")).to_have_text("일시정지"))
        page.locator("#pause").click()
        check("resume", lambda: expect(page.locator("#state")).to_have_text("녹음 중"))
        page.wait_for_timeout(1200)
        page.locator("#stop").click()
        check("stop", lambda: expect(page.locator("#state")).to_have_text("녹음 완료"))
        page.wait_for_function("document.querySelector('#audio').readyState >= 1")
        with page.expect_download() as d:
            page.get_by_role("button", name="음성 저장", exact=True).click()
        assert Path(d.value.path()).stat().st_size > 0
        print("PASS: fake microphone recording downloaded", flush=True)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "mobile horizontal overflow"
        assert not errors, errors
        assert not external, external
        print("PASS: 390px viewport, no uncaught errors, no external requests", flush=True)
        context.close()
        browser.close()
finally:
    server.shutdown()
