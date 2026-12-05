"""Real browser smoke test. Runs an isolated API and database."""
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect

def run():
    with tempfile.TemporaryDirectory() as temp, socket.socket() as sock:
        sock.bind(("127.0.0.1",0));port=sock.getsockname()[1];sock.close()
        origin=f"http://127.0.0.1:{port}"
        env=dict(os.environ,APP_ENV="test",SMTP_HOST="",APP_ORIGIN=origin,MAIL_MODE="file",STUDENTOS_DB=temp+"/db",MAIL_DIR=temp+"/mail")
        env.pop("DATABASE_URL",None)
        server=subprocess.Popen([sys.executable,"-m","uvicorn","app.main:app","--port",str(port),"--no-access-log"],env=env)
        try:
            for _ in range(100):
                try:
                    urlopen(origin,timeout=1).close();break
                except OSError:
                    time.sleep(.1)
            with sync_playwright() as pw:
                browser=pw.chromium.launch(executable_path=os.getenv("BROWSER_EXECUTABLE"),args=["--no-sandbox"])
                p=browser.new_page(viewport={"width":1280,"height":900})
                errors=[];p.on("pageerror",lambda e:errors.append(str(e)))
                p.goto(origin)
                def button(name):
                    return p.get_by_role("button",name=name,exact=True)
                def goto(name):
                    p.goto(origin+"/#"+name)
                    expect(p.get_by_role("heading",name=name,exact=True).first).to_be_visible()
                button("Create account").click()
                p.get_by_label("Full name").fill("Anika")
                p.get_by_label("Email",exact=True).fill("anika@example.test")
                p.get_by_label("Password (12 characters minimum)").fill("browser-test-only")
                p.get_by_role("form").count()
                p.locator('button[type=submit]').click()
                expect(p.locator("#authnote")).to_contain_text("Check your email")
                token=re.search(r'#verify=([\w-]+)',next(Path(temp+"/mail").glob("*")).read_text())[1]
                p.goto(origin+"/#verify="+token)
                button("Verify email").click()
                p.get_by_label("Email",exact=True).fill("anika@example.test")
                p.get_by_label("Password",exact=True).fill("browser-test-only")
                button("Sign in").click()
                expect(p.get_by_role("heading",name="Overview")).to_be_visible()
                goto("Inbox");button("New message").click()
                p.locator("dialog select[name='source']").select_option("WhatsApp")
                p.get_by_label("Subject").fill("Finance assignment")
                p.get_by_label("Original message").fill("Submit the report. Deadline: 2026-12-20")
                p.locator("dialog").get_by_role("button",name="Save",exact=True).click()
                button("Open message").click();button("Create task").click()
                p.get_by_label("Due",exact=True).fill("2026-12-20T12:00")
                p.locator("dialog").get_by_role("button",name="Save",exact=True).click()
                goto("Tasks");button("Complete").click();expect(button("Reopen")).to_be_visible()
                goto("Calendar");button("New calendar event").click()
                p.get_by_label("Event title").fill("Strategy class")
                p.get_by_label("Starts").fill("2026-12-12T09:00");p.get_by_label("Ends").fill("2026-12-12T10:00")
                button("Save").click()
                expect(p.get_by_role("heading",name="Strategy class")).to_be_visible()
                goto("Quick links");button("New quick link").click()
                p.get_by_label("Link name").fill("Library");p.get_by_label("HTTPS URL").fill("https://example.org/")
                button("Save").click();expect(p.get_by_role("link",name="Open link")).to_have_attribute("href","https://example.org/")
                p.reload();expect(p.get_by_role("heading",name="Library",exact=True)).to_be_visible()
                goto("Connections");expect(p.get_by_text("Disconnected",exact=True)).to_have_count(3)
                for width in (768,390):
                    p.set_viewport_size({"width":width,"height":844})
                    goto("Overview")
                    assert p.evaluate("document.documentElement.scrollWidth <= innerWidth")
                button("Menu").click();p.get_by_role("link",name="Settings",exact=True).click()
                p.get_by_label("Full name").fill("Anika Rao");button("Save profile").click()
                expect(p.get_by_role("link",name="Anika Rao")).to_be_visible()
                button("Sign out").click();expect(button("Sign in")).to_be_visible()
                assert not errors,errors
                browser.close()
                print("Chromium passed: registration, verification, login, WhatsApp capture, source-linked task, completion, calendar, quick link persistence, disconnected integrations, profile, logout and viewport checks.")
        finally:
            server.terminate();server.wait(timeout=10)
if __name__=="__main__":
    run()
