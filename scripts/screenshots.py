"""
Paper figures: drives the running app in the installed Google Chrome and saves screenshots.
Run with the server on http://localhost:8000:  .venv/bin/python scripts/screenshots.py <out_dir>
Requires `pip install playwright` (uses the system Chrome, no browser download).
"""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "screenshots")
BASE = sys.argv[2] if len(sys.argv) > 2 else "http://localhost:8000"
OUT.mkdir(parents=True, exist_ok=True)


def page_for(browser, persona, width=1280, height=820):
    ctx = browser.new_context(viewport={"width": width, "height": height}, device_scale_factor=2)
    ctx.add_init_script(f"localStorage.setItem('hrassist-persona','{persona}');"
                        "localStorage.setItem('hrassist-theme','light');")
    return ctx.new_page()


def ask(page, text):
    page.fill("#input", text)
    page.keyboard.press("Enter")
    page.wait_for_function("document.querySelector('.msg.bot.last .answer') && !document.querySelector('.typing')",
                           timeout=60000)
    page.wait_for_timeout(500)


def chat_shot(browser, persona, question, name, open_sources=False):
    p = page_for(browser, persona)
    p.goto(BASE)
    p.wait_for_selector(".starter")
    ask(p, question)
    if open_sources and p.locator(".msg.bot.last .source-chip").count():
        p.click(".msg.bot.last .source-chip")  # opens the first cited source in the side panel
        p.wait_for_timeout(400)
    p.screenshot(path=OUT / name)


with sync_playwright() as pw:
    b = pw.chromium.launch(channel="chrome", headless=True)
    p = page_for(b, "E001")
    p.goto(BASE)
    p.wait_for_selector(".starter")
    p.screenshot(path=OUT / "fig2_home.png")
    chat_shot(b, "E001", "How many sick leave days do I get?", "fig3_leave_policy.png", open_sources=True)
    chat_shot(b, "A001", "What are the interview stages?", "fig4_recruitment.png", open_sources=True)
    chat_shot(b, "E002", "What should I bring on my first day?", "fig5_onboarding.png", open_sources=True)
    chat_shot(b, "E001", "What is the capital of France?", "fig6_out_of_scope.png")
    p = page_for(b, "A001")
    p.goto(BASE + "/#jobs")
    p.wait_for_selector(".job")
    p.screenshot(path=OUT / "fig7_jobs.png")
    chat_shot(b, "E001", "Why is my pay different this month?", "fig9_payslip.png")
    chat_shot(b, "E001", "I need annual leave from next Monday for 2 days", "fig10_leave_request.png")
    p = page_for(b, "H001", height=1100)
    p.goto(BASE + "/#console")
    p.wait_for_selector(".kpi")
    p.wait_for_timeout(600)
    p.screenshot(path=OUT / "fig8_hr_console.png")
    b.close()
print("saved to", OUT)
