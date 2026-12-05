"""
Records a full product demo of the running app as a 1920x1080 MP4, using real model answers.

    .venv/bin/python scripts/reset_demo.py          # start from the seeded demo data
    .venv/bin/python scripts/record_demo.py [out_dir]

Frames come from Chrome's screencast (sharp text, unlike a low-bitrate browser recording) and are
joined with their real timings by ffmpeg. A visible cursor and a caption per scene are drawn on the page
for the video only. Writes demo.mp4 and demo_scenes.md (scene start times, for narration).
"""
import base64
import shutil
import subprocess
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

URL = "http://localhost:8000/"
OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "demo_video").resolve()
FRAMES = OUT / "frames"
W, H = 1920, 1080

OVERLAY = """
(() => {
  const css = document.createElement('style');
  css.textContent = `
    #demo-cursor{position:fixed;z-index:99999;width:22px;height:22px;pointer-events:none;left:-40px;top:-40px;
      transition:transform .12s ease;filter:drop-shadow(0 2px 3px rgba(0,0,0,.45))}
    #demo-cursor.down{transform:scale(.82)}
    #demo-caption{position:fixed;z-index:99998;left:calc(50% + 122px);top:18px;transform:translateX(-50%);pointer-events:none;
      background:rgba(15,15,17,.92);color:#fff;border:1px solid rgba(255,255,255,.14);border-radius:999px;
      padding:12px 24px;font:600 19px/1.3 system-ui,sans-serif;letter-spacing:.01em;opacity:0;transition:opacity .35s;
      box-shadow:0 10px 30px rgba(0,0,0,.35);white-space:nowrap}
    #demo-caption b{color:#f0a73a;font-weight:700;margin-right:10px}
    #demo-caption.on{opacity:1}`;
  const c = document.createElement('div'); c.id = 'demo-cursor';
  c.innerHTML = '<svg viewBox="0 0 24 24" width="22" height="22"><path d="M4 2l15 9-6.5 1.5L9 20z" fill="#fff" stroke="#111" stroke-width="1.4" stroke-linejoin="round"/></svg>';
  const cap = document.createElement('div'); cap.id = 'demo-caption';
  const add = () => { document.head.appendChild(css); document.body.appendChild(c); document.body.appendChild(cap); };
  if (document.body) add(); else document.addEventListener('DOMContentLoaded', add);
  addEventListener('mousemove', e => { c.style.left = e.clientX + 'px'; c.style.top = e.clientY + 'px'; }, true);
  addEventListener('mousedown', () => c.classList.add('down'), true);
  addEventListener('mouseup', () => c.classList.remove('down'), true);
  window.__caption = (n, t) => { cap.innerHTML = n ? `<b>${n}</b>${t}` : t; cap.classList.toggle('on', !!t); };
})();
"""


class Recorder:
    def __init__(self, page, context):
        self.page, self.frames, self.t0 = page, [], None
        self.cdp = context.new_cdp_session(page)
        self.cdp.on("Page.screencastFrame", self._frame)
        self.cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 92, "maxWidth": W, "maxHeight": H})

    def _frame(self, params):
        ts = params["metadata"]["timestamp"]
        self.t0 = self.t0 or ts
        path = FRAMES / f"{len(self.frames):06d}.jpg"
        path.write_bytes(base64.b64decode(params["data"]))
        self.frames.append((path, ts))
        self.cdp.send("Page.screencastFrameAck", {"sessionId": params["sessionId"]})

    def stop(self):
        self.cdp.send("Page.stopScreencast")


def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    FRAMES.mkdir(parents=True)
    scenes = []
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        ctx = browser.new_context(viewport={"width": W, "height": H})
        ctx.add_init_script("localStorage.setItem('hrassist-persona','E001');localStorage.setItem('hrassist-theme','dark');"
                            "localStorage.removeItem('hrassist-collapsed');sessionStorage.clear();")
        ctx.add_init_script(OVERLAY)
        page = ctx.new_page()
        page.goto(URL)
        page.wait_for_timeout(1500)
        page.wait_for_function("typeof window.__caption === 'function' && document.getElementById('demo-caption')")
        rec = Recorder(page, ctx)
        start = time.time()
        pos = {"x": W / 2, "y": H / 2}

        def pause(s):
            page.wait_for_timeout(int(s * 1000))

        def caption(n, text, note=""):
            page.evaluate("([n,t]) => window.__caption(n,t)", [n, text])
            if text:
                scenes.append((time.time() - start, n, text, note))

        def move_to(locator):
            box = locator.bounding_box()
            x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
            page.mouse.move(x, y, steps=22)
            pos.update(x=x, y=y)
            pause(0.25)

        def click(locator):
            locator.scroll_into_view_if_needed()
            move_to(locator)
            page.mouse.down(); pause(0.08); page.mouse.up()   # a real click where the cursor is

        def ask(text, read=4.0):
            n = page.locator(".msg.bot").count()
            click(page.locator("#input"))
            page.keyboard.type(text, delay=45)
            pause(0.5)
            page.keyboard.press("Enter")
            page.wait_for_function(f"document.querySelectorAll('.msg.bot').length > {n} && !document.querySelector('.typing')",
                                   timeout=180000)
            pause(0.6)
            page.evaluate("document.querySelector('#chat-scroll').scrollTo({top: 1e9, behavior: 'smooth'})")
            pause(read)

        def switch(name):
            click(page.locator("#persona-btn"))
            pause(1.0)
            click(page.locator("#persona-list button", has_text=name))
            pause(1.8)

        def goto_page(label):
            click(page.locator("#persona-btn"))
            pause(0.9)
            click(page.locator("#nav button", has_text=label))
            pause(1.8)

        # ---------------------------------------------------------------- 1. intro
        page.mouse.move(W / 2, H / 2)
        caption("HRAssist", "An HR chatbot that answers from company policy, and hands the rest to HR")
        pause(4.5)
        caption("", "")
        pause(0.6)

        # ---------------------------------------------------------------- 2. workplace policy + source
        caption("1", "Workplace policies: answered from the policy, with citations")
        ask("Can I work from home?", read=3.5)
        caption("1", "Every source can be opened, and every number is checked against it")
        chip = page.locator(".msg.bot.last .source-chip").first
        click(chip)
        pause(4.0)
        click(page.locator("#panel-close"))
        pause(1.0)

        # ---------------------------------------------------------------- 3. leave + follow-up
        caption("2", "Leave procedures, including follow-up questions")
        ask("My wife is having a baby, how many days off do I get?", read=3.5)
        ask("Can I extend it?", read=4.0)

        # ---------------------------------------------------------------- 4. personal: balance + request
        caption("3", "Personal requests are answered from the employee's own records")
        ask("How many leaves do I have left?", read=4.0)
        caption("3", "Leave requests are checked against the leave policy before they are sent")
        ask("I want to take annual leave from 10 December to 11 December", read=2.0)
        send = page.locator(".msg.bot.last button", has_text="Send request")
        if send.count():
            click(send.first)
            pause(3.5)

        # ---------------------------------------------------------------- 5. pay
        caption("4", "Pay questions: the payslip explains what changed")
        ask("Why is my salary different this month?", read=5.0)

        # ---------------------------------------------------------------- 6. out of scope
        caption("5", "Not in the policies? It does not guess. It offers a tracked HR case")
        ask("Do we get stock options?", read=4.0)

        # ---------------------------------------------------------------- 7. Roman Urdu
        caption("6", "Roman Urdu works too")
        ask("Mujhe kitni chuttiyan milti hain?", read=4.5)

        # ---------------------------------------------------------------- 8. history
        caption("7", "Earlier chats stay in the sidebar")
        more = page.locator("#history-more")
        if more.is_visible():
            click(more)
            pause(1.2)
        click(page.locator(".history-item").nth(4))
        pause(4.0)

        # ---------------------------------------------------------------- 9. applicant
        caption("8", "Job applications and recruitment, as an applicant")
        switch("Muhammad Kaif")
        ask("What jobs are open right now?", read=4.5)
        ask("How many interview rounds are there?", read=4.0)
        ask("What is the status of my application?", read=3.5)

        # ---------------------------------------------------------------- 10. new hire
        caption("9", "Onboarding, as a new hire")
        switch("Muhammad Fahad")
        ask("Show my onboarding checklist", read=4.0)
        ask("Will I get a laptop?", read=4.0)

        # ---------------------------------------------------------------- 11. HR console
        caption("10", "For HR: what employees ask, what the bot could not answer, and what needs a person")
        switch("Abdul Basit")
        goto_page("HR console")
        pause(2.0)
        click(page.locator(".segmented button", has_text="6 months"))
        pause(3.0)
        page.mouse.wheel(0, 700)
        pause(3.5)
        page.mouse.wheel(0, -700)
        pause(1.0)

        # ---------------------------------------------------------------- 12. close
        goto_page("Chat")
        caption("HRAssist", "Grounded answers · personal self-service · human hand-off · HR insights")
        pause(4.5)
        rec.stop()
        page.wait_for_timeout(500)
        browser.close()

    # assemble: each frame is shown until the next one arrived
    frames = rec.frames
    lines = []
    for i, (path, ts) in enumerate(frames):
        dur = (frames[i + 1][1] - ts) if i + 1 < len(frames) else 2.0
        lines.append(f"file '{path.name}'\nduration {max(dur, 0.001):.4f}")
    lines.append(f"file '{frames[-1][0].name}'")
    (FRAMES / "list.txt").write_text("\n".join(lines) + "\n")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(FRAMES / "list.txt"),
                    "-vf", f"scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2,fps=30",
                    "-c:v", "libx264", "-preset", "slow", "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                    str(OUT / "demo.mp4")], check=True)
    md = ["# HRAssist demo video: scenes", "", "| Time | Scene | On-screen caption | What to say |", "|---|---|---|---|"]
    for t, n, text, _ in scenes:
        md.append(f"| {int(t // 60)}:{int(t % 60):02d} | {n} | {text} | |")
    (OUT / "demo_scenes.md").write_text("\n".join(md) + "\n")
    shutil.rmtree(FRAMES)
    print(f"wrote {OUT / 'demo.mp4'} ({len(frames)} frames, {time.time() - start:.0f} s session)")


if __name__ == "__main__":
    main()
