import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from app.main import app
from app.db import connection

class WorkspaceTest(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        db_url=""
        if os.getenv("TEST_POSTGRES_URL"):
            import psycopg
            from psycopg import sql
            from psycopg.conninfo import make_conninfo
            from uuid import uuid4
            schema="studentos_test_"+uuid4().hex
            url=os.environ["TEST_POSTGRES_URL"]
            with psycopg.connect(url) as db:
                db.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
            def cleanup_schema():
                with psycopg.connect(url) as db:
                    db.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))
            self.addCleanup(cleanup_schema)
            db_url=make_conninfo(url,options="-c search_path="+schema)
        env=patch.dict(os.environ,DATABASE_URL=db_url,APP_ENV="test",SMTP_HOST="",GOOGLE_CLIENT_ID="",MICROSOFT_CLIENT_ID="",AI_API_KEY="",STUDENTOS_DB=self.folder.name+"/db",MAIL_MODE="file",MAIL_DIR=self.folder.name+"/mail",APP_ORIGIN="http://127.0.0.1:8000",INSTITUTION_DOMAIN="iimraipur.ac.in",INSTITUTION_NAME="IIM Raipur",INSTITUTION_JOIN_CODE="test-shared-code")
        env.start()
        self.addCleanup(env.stop)
        self.client=TestClient(app,headers={"Origin":os.environ["APP_ORIGIN"]})
        self.client.__enter__()
        self.addCleanup(self.client.__exit__,None,None,None)
    def account(self,email,join_code=""):
        data={"email":email,"password":"test-only-password","name":"Test user"}
        if join_code:data["join_code"]=join_code
        self.assertEqual(self.client.post("/api/auth/register",json=data).status_code,202)
        newest=max(Path(os.environ["MAIL_DIR"]).glob("*"),key=lambda p:p.stat().st_mtime_ns)
        token=re.search(r'#verify=([\w-]+)',newest.read_text())[1]
        self.assertEqual(self.client.post("/api/auth/verify",json={"token":token}).status_code,200)
        self.assertEqual(self.client.post("/api/auth/verify",json={"token":token}).status_code,400)
        self.assertEqual(self.client.post("/api/auth/login",json={k:data[k] for k in ("email","password")}).status_code,200)
        return self.client.get("/api/auth/me").json()

class Identity(WorkspaceTest):
    def test_identity(self):
        a=self.account("student@example.test")
        self.assertEqual(a["role"],"student")
        self.assertEqual(self.client.patch("/api/auth/me",json={"role":"admin","name":"Alice","timezone":"UTC","theme":"auto"}).status_code,422)
        self.assertEqual(self.client.patch("/api/auth/me",json={"name":"Alice","timezone":"Asia/Kolkata","theme":"auto"}).status_code,200)
        self.assertEqual(self.client.post("/api/auth/logout",headers={"origin":"https://elsewhere.invalid"}).status_code,403)
        self.client.post("/api/auth/logout")
        self.assertEqual(self.client.get("/api/auth/me").status_code,401)
        b=self.account("faculty@example.test")
        self.assertNotEqual(a["institution_id"],b["institution_id"])
        self.assertNotEqual(a["id"],b["id"])
