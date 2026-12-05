import io
import os
import re
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit,parse_qs
from cryptography.fernet import Fernet
from PIL import Image
from tests import test_foundation
from app.db import connection,migrate
from app.worker import reminders
from app.providers import gmail_page,graph_page,sync_one,seal
from app.teams import channel_page
from app.admin import Invite,invitation

class Operations(test_foundation.WorkspaceTest):
    def test_reminder_and_recurrence(self):
        user=self.account("repeat@example.test")
        body=dict(title="Reading",due="2026-03-08T13:00:00Z",reminder="2026-03-07T13:00:00Z",recurrence="weekly")
        row=self.client.post("/api/tasks",json=body).json()
        with patch("app.worker.datetime",wraps=__import__("datetime").datetime) as clock:
            clock.now.return_value=__import__("datetime").datetime.fromisoformat("2026-03-08T12:00:00+00:00")
            reminders();reminders()
        notes=self.client.get("/api/notifications").json()
        self.assertEqual(len(notes),1)
        self.assertEqual(self.client.post("/api/notifications/"+notes[0]["id"]+"/read").status_code,200)
        for _ in range(2):
            self.assertEqual(self.client.put("/api/tasks/"+row["id"],json=dict(body,status="completed")).status_code,200)
        self.assertEqual(len(self.client.get("/api/items/tasks").json()),2)
        migrate()
        self.assertTrue(self.client.get("/api/auth/me").json()["id"]==user["id"])
    def test_reset(self):
        self.account("reset@example.test")
        self.client.post("/api/auth/email/reset",json={"email":"reset@example.test"})
        token=next(match[1] for p in Path(os.environ["MAIL_DIR"]).glob("*") if (match:=re.search(r"#reset=([\w-]+)",p.read_text())))
        self.assertEqual(self.client.post("/api/auth/reset",json=dict(token=token,password="changed-password-42")).status_code,200)
        self.assertEqual(self.client.get("/api/auth/me").status_code,401)
        self.assertEqual(self.client.post("/api/auth/login",json=dict(email="reset@example.test",password="test-only-password")).status_code,401)
    def test_attachments_and_links(self):
        a=self.account("doc@example.test")
        with connection() as db:
            db.execute("UPDATE memberships SET role='admin' WHERE user_id=?",(a["id"],))
        pub=self.client.post("/api/publications",json=dict(kind="announcement",title="Reading",body="Case study")).json()["id"]
        base="/api/publications/"+pub+"/attachments"
        self.assertEqual(self.client.post(base,content=b"not a pdf",headers={"x-filename":"case.pdf"}).status_code,422)
        file=self.client.post(base,content=b"%PDF-1.4\n%%EOF",headers={"x-filename":"reading.pdf"}).json()["id"]
        self.assertEqual(self.client.get(base+"/"+file).status_code,200)
        self.assertEqual(self.client.post("/api/campus-links",json=dict(title="Library",url="https://example.org")).status_code,200)
        self.account("stranger@example.test")
        self.assertEqual(self.client.get(base+"/"+file).status_code,404)
        self.assertEqual(self.client.get("/api/campus-links").json(),[])
    def test_profile_picture_and_export(self):
        self.account("calendar@example.test")
        img=io.BytesIO();Image.new("RGB",(12,10)).save(img,"PNG")
        self.assertEqual(self.client.put("/api/auth/avatar",content=img.getvalue()).status_code,200)
        self.assertEqual(self.client.get("/api/auth/avatar").headers["content-type"],"image/jpeg")
        body=dict(title="Lecture, one",starts="2026-12-06T12:00:00Z",ends="2026-12-06T13:00:00Z",recurrence="weekly")
        event=self.client.post("/api/calendar",json=body).json()
        self.assertIn("RRULE:FREQ=WEEKLY",self.client.get("/api/calendar/export.ics").text)
        self.assertEqual(self.client.delete("/api/items/calendar/"+event["id"]).status_code,200)
    def test_oauth_state_binding(self):
        self.account("oauth@example.test")
        self.assertEqual(self.client.post("/api/integrations/google/connect").status_code,503)
        with patch.dict(os.environ,GOOGLE_CLIENT_ID="unit",GOOGLE_CLIENT_SECRET="unit",TOKEN_KEY=Fernet.generate_key().decode()):
            result=self.client.post("/api/integrations/google/connect").json()
            params=parse_qs(urlsplit(result["url"]).query)
            self.assertEqual(params["code_challenge_method"],["S256"])
            state=params["state"][0]
            self.account("other@example.test")
            self.assertEqual(self.client.get("/api/integrations/google/callback",params={"state":state,"code":"unused"}).status_code,400)
    def test_sync_page_and_disconnect(self):
        user=self.account("mail@example.test")
        key=Fernet.generate_key().decode()
        record=dict(external_id="m",title="Exam",body="Details",sender="Office",url="",unread=1,created=1)
        with patch.dict(os.environ,TOKEN_KEY=key,MICROSOFT_CLIENT_ID="test",MICROSOFT_CLIENT_SECRET="test"):
            with connection() as db:
                db.execute("INSERT INTO accounts(id,owner,provider,identity,credential,scopes) VALUES(?,?,?,?,?,?)",("acct",user["id"],"microsoft",user["email"],seal({"refresh_token":"unit"},key),"Mail.Read"))
            with patch("app.providers.httpx.post") as refresh,patch("app.providers.graph_page",return_value=([record],{"url":"https://graph.microsoft.com/delta"},False)):
                refresh.return_value.json.return_value={"access_token":"test","refresh_token":"rotated"}
                self.assertTrue(sync_one())
                self.client.post("/api/integrations/microsoft/sync")
                self.assertTrue(sync_one())
            self.assertEqual(len(self.client.get("/api/items/messages").json()),1)
            self.assertEqual(self.client.delete("/api/integrations/microsoft").status_code,200)
            self.assertFalse(sync_one())
    def test_provider_pages(self):
        with patch("app.providers.get",side_effect=[{"historyId":"12"},{"messages":[{"id":"a"}],"nextPageToken":"b"},{"labelIds":["INBOX"],"payload":{"headers":[]},"snippet":"Hi","internalDate":"1000","threadId":"t"}]):
            rows,cursor,more=gmail_page({},"token","mail@example.test")
            self.assertTrue(more);self.assertEqual(cursor["baseline"],"12");self.assertEqual(rows[0]["external_id"],"a")
        with patch("app.providers.get",return_value={"value":[],"@odata.deltaLink":"https://graph.microsoft.com/next"}):
            self.assertFalse(graph_page({},"token")[2])
        with self.assertRaises(ValueError):
            graph_page({"url":"https://example.org/"},"token")
        with patch.dict(os.environ,TEAMS_TEAM="t",TEAMS_CHANNEL="c"):
            rows,cursor,more=channel_page({},"token",lambda u,t:{"value":[{"id":"m","createdDateTime":"2026-12-05T15:00:00Z","body":{"content":"<p>Workshop</p>"}}]})
            self.assertEqual(rows[0]["body"],"Workshop");self.assertFalse(more)
    def test_admin_invite(self):
        owner=self.account("owner@example.test")
        with connection() as db:
            db.execute("UPDATE memberships SET role='admin' WHERE user_id=?",(owner["id"],))
        invite=self.client.post("/api/admin/invitations",json=dict(email="staff@example.test",role="faculty",department="MBA",course="Finance")).json()["invite"]
        wrong=self.client.post("/api/auth/register",json=dict(name="User",email="wrong@example.test",password="account-password",invite=invite))
        self.assertEqual(wrong.status_code,422)
        good=self.client.post("/api/auth/register",json=dict(name="Staff",email="staff@example.test",password="account-password",invite=invite))
        self.assertEqual(good.status_code,202)
        self.assertIn("faculty",[m["role"] for m in self.client.get("/api/admin/members").json()])
    def test_privacy(self):
        self.account("privacy@example.test")
        self.client.post("/api/messages",json={"title":"Case","body":"Reading"})
        data=self.client.get("/api/privacy/export").json()
        self.assertEqual(len(data["messages"]),1)
        self.assertNotIn("password",data["profile"])
        self.assertEqual(self.client.post("/api/privacy/delete",json={"password":"wrong"}).status_code,403)
        self.assertEqual(self.client.post("/api/privacy/delete",json={"password":"test-only-password"}).status_code,200)
        self.assertEqual(self.client.get("/api/auth/me").status_code,401)
        with connection() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM messages").fetchone()[0],0)

    def test_review_and_search(self):
        a=self.account("club@example.test")
        with connection() as db:
            db.execute("UPDATE memberships SET role='club',club='Finance' WHERE user_id=?",(a["id"],))
        body=dict(kind="event",title="Case workshop",body="Finance cases",starts="2026-12-12T10:00:00Z",review="submitted")
        pub=self.client.post("/api/publications",json=body).json()["id"]
        self.assertEqual(self.client.put("/api/publications/"+pub,json=dict(body,review="published")).status_code,403)
        b=self.account("admin@example.test")
        with connection() as db:
            db.execute("UPDATE memberships SET role='admin',institution_id=? WHERE user_id=?",(a["institution_id"],b["id"]))
        self.assertEqual(self.client.put("/api/publications/"+pub,json=dict(body,review="published")).status_code,200)
        self.assertEqual(self.client.get("/api/search",params={"q":"workshop"}).json()["publications"][0]["id"],pub)
        event=dict(title="Case workshop",starts=body["starts"],ends="2026-12-12T11:00:00Z",publication_id=pub)
        self.assertEqual(self.client.post("/api/calendar",json=event).status_code,201)
        self.assertEqual(self.client.post("/api/calendar",json=event).status_code,409)
        self.account("outsider@example.test")
        self.assertFalse(self.client.get("/api/search",params={"q":"workshop"}).json()["publications"])
    def test_ai_fallback_and_email_worker(self):
        from app.notices import notify,email_one
        user=self.account("automation@example.test")
        msg=self.client.post("/api/messages",json=dict(title="Assignment",body="Submit the case.")).json()
        path="/api/messages/"+msg["id"]+"/assist"
        self.assertEqual(self.client.post(path).status_code,503)
        with patch.dict(os.environ,AI_API_KEY="unit",AI_MODEL="unit-model",AI_DAILY_LIMIT="1"),patch("app.ai.httpx.post") as provider:
            provider.return_value.json.return_value={"choices":[{"message":{"content":"{}"}}]}
            self.assertEqual(self.client.post(path).json()["mode"],"rules")
            self.assertEqual(self.client.post(path).status_code,429)
        self.client.put("/api/preferences",json={"email_enabled":True})
        with connection() as db:
            notify(db,user["id"],"Scheduled reminder","record","tasks","once")
        email_one();email_one()
        files=list(Path(os.environ["MAIL_DIR"]).glob("*"))
        self.assertEqual(len(files),2)
        self.assertTrue(any("Workspace reminder" in f.read_text() for f in files))
