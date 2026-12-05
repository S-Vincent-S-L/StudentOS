import json
import os
from pathlib import Path
import re
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from urllib.request import urlopen
from unittest.mock import patch
import httpx
from app.operations import backup
from app.db import connection,migrate
from app.config import validate

class Runtime(unittest.TestCase):
    def test_live_http_and_backup(self):
        with tempfile.TemporaryDirectory() as tmp, socket.socket() as sock:
            sock.bind(("127.0.0.1",0));port=sock.getsockname()[1];sock.close()
            origin=f"http://127.0.0.1:{port}"
            env=dict(os.environ,APP_ENV="test",APP_ORIGIN=origin,STUDENTOS_DB=tmp+"/db",MAIL_MODE="file",MAIL_DIR=tmp+"/mail",DATABASE_URL="",SMTP_HOST="")
            server=subprocess.Popen([sys.executable,"-m","uvicorn","app.main:app","--port",str(port),"--no-access-log","--log-level","error"],env=env)
            try:
                with httpx.Client(base_url=origin,headers={"Origin":origin},trust_env=False) as client:
                    for _ in range(80):
                        try:
                            if client.get("/health").is_success:
                                break
                        except httpx.ConnectError:
                            time.sleep(.1)
                    self.assertIn('src="/app.js"',client.get("/").text)
                    for asset in ("app.js","ui.js","style.css","openapi.json"):
                        self.assertEqual(client.get("/"+asset).status_code,200)
                    self.assertEqual(client.get("/api/auth/me").status_code,401)
                    auth={"email":"socket@example.test","password":"test-only-local-account"}
                    self.assertEqual(client.post("/api/auth/register",json=dict(auth,name="HTTP test")).status_code,202)
                    token=re.search(r"#verify=([\w-]+)",next(Path(tmp+"/mail").glob("*")).read_text())[1]
                    self.assertEqual(client.post("/api/auth/verify",json={"token":token}).status_code,200)
                    self.assertEqual(client.post("/api/auth/login",json=auth).status_code,200)
                    self.assertEqual(client.post("/api/tasks",json={"title":"Persistent record"}).status_code,201)
                    with patch.dict(os.environ,STUDENTOS_DB=env["STUDENTOS_DB"],DATABASE_URL=""):
                        path=Path(tmp)/"verified-copy.db"
                        backup(path)
                    with sqlite3.connect(path) as copy:
                        self.assertEqual(copy.execute("SELECT title FROM tasks").fetchone()[0],"Persistent record")
                    self.assertEqual(client.post("/api/auth/logout").status_code,200)
            finally:
                server.terminate();server.wait(timeout=10)
    def test_configuration(self):
        with patch.dict(os.environ,APP_ENV="production",APP_ORIGIN="http://localhost:8000"):
            with self.assertRaises(RuntimeError):
                validate()
