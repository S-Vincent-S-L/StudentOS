from .test_foundation import WorkspaceTest
from app.db import connection
from app.workspace import suggest

class Records(WorkspaceTest):
    def test_records(self):
        self.account("a@example.test")
        msg=self.client.post("/api/messages",json={"title":"Assignment","body":"Submit by Friday","source":"WhatsApp"}).json()
        payload={"title":"Submit essay","source_id":msg["id"],"due":"2026-12-10T12:00:00+05:30"}
        task=self.client.post("/api/tasks",json=payload).json()
        self.assertEqual(task["due"],"2026-12-10T06:30:00+00:00")
        self.assertEqual(self.client.put("/api/tasks/"+task["id"],json=dict(payload,status="completed")).status_code,200)
        self.assertEqual(self.client.get("/api/overview").json()["completed"],1)
        self.assertEqual(self.client.post("/api/calendar",json={"title":"Review","starts":task["due"],"ends":task["due"]}).status_code,422)
        self.assertEqual(self.client.post("/api/links",json={"title":"ERP","url":"javascript:foo"}).status_code,422)
        mail=self.client.get("/api/items/messages").json()[0]
        self.assertTrue(mail["action_required"])
        self.assertEqual(mail["suggested_category"],"Assignments")
        self.account("b@example.test")
        self.assertEqual(self.client.get("/api/items/tasks").json(),[])
        self.assertEqual(self.client.post("/api/tasks",json=payload).status_code,404)
        self.assertEqual(self.client.delete("/api/items/tasks/"+task["id"]).status_code,404)
        self.assertEqual(self.client.patch("/api/messages/"+msg["id"],json={"saved":True}).status_code,404)
        self.assertEqual(suggest("Submit on Friday")["date_suggestion"],"")
        self.assertEqual(suggest("Deadline: 2026-12-18")["date_suggestion"],"2026-12-18")
        self.assertEqual(suggest("Assignment deadline: 18 December 2026")["date_suggestion"],"2026-12-18")
        self.assertEqual(suggest("Please submit the form by 18/12/2026")["date_suggestion"],"2026-12-18")
        self.assertTrue(suggest("Assignment Submit by Friday")["action_required"])
        self.assertTrue(suggest("Students must submit the assignment by 18 December 2026")["action_required"])
        self.assertFalse(suggest("Internet access required to download games: data fees may apply.")["action_required"])
        self.assertFalse(suggest("Last chance to save up to 60% on Adobe Firefly plans. Cyber Monday savings end December 6.")["action_required"])
        self.assertFalse(suggest("Farmers and companies must register separately before they can use the GI logo.")["action_required"])
        self.assertFalse(suggest("Please do not reply to this email.")["action_required"])
    def test_publishing(self):
        a=self.account("a@example.test")
        data={"title":"Midterm","body":"Room 3","kind":"announcement","department":"MBA"}
        self.assertEqual(self.client.post("/api/publications",json=data).status_code,403)
        with connection() as db:
            db.execute("UPDATE memberships SET department='MBA', role='faculty' WHERE user_id=?",(a["id"],))
        pub=self.client.post("/api/publications",json=data).json()["id"]
        b=self.account("b@example.test")
        self.assertEqual(self.client.get("/api/publications").json(),[])
        with connection() as db:
            db.execute("UPDATE memberships SET institution_id=? WHERE user_id=?",(a["institution_id"],b["id"]))
        self.assertEqual(self.client.get("/api/publications").json(),[])
        with connection() as db:
            db.execute("UPDATE memberships SET department='MBA' WHERE user_id=?",(b["id"],))
        self.assertEqual(self.client.get("/api/publications").json()[0]["id"],pub)

    def test_college_domain_joins_shared_workspace(self):
        first=self.account("first@iimraipur.ac.in")
        second=self.account("second@iimraipur.ac.in")
        self.assertEqual(first["institution_id"],second["institution_id"])
        self.assertEqual(first["institution"],"IIM Raipur")
        self.assertEqual(first["role"],"student")
        self.assertFalse(first["personal"])

    def test_shared_code_joins_other_email_as_student(self):
        outsider=self.account("outsider@gmail.com",join_code="test-shared-code")
        campus=self.account("student@iimraipur.ac.in")
        self.assertEqual(outsider["institution_id"],campus["institution_id"])
        self.assertEqual(outsider["institution"],"IIM Raipur")
        self.assertEqual(outsider["role"],"student")
        self.assertFalse(outsider["personal"])
