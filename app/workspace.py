from datetime import datetime, timezone
import re
from typing import Literal
from urllib.parse import urlsplit
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import Field, field_validator, model_validator
from .auth import Input, principal
from .db import audit, connection, now, uid

router=APIRouter(prefix="/api")
Kind=Literal["tasks","calendar","messages","links"]
Recurrence=Literal["none","daily","weekly","monthly"]

def instant(value):
    if not value:
        return ""
    try:
        dt=datetime.fromisoformat(value.replace("Z","+00:00"))
        if dt.tzinfo is None:
            raise ValueError()
        return dt.astimezone(timezone.utc).isoformat(timespec="seconds")
    except ValueError:
        raise ValueError("Enter a date and time with its time zone.")

def safe_url(value):
    if value:
        url=urlsplit(value)
        if url.scheme!="https" or not url.hostname or url.username or url.password or any(ord(c)<33 for c in value) or "\\" in value:
            raise ValueError("Use an HTTPS link without credentials.")
    return value

class Titled(Input):
    title: str=Field(min_length=1,max_length=240)
    category: str=Field(default="Personal",max_length=80)
    @field_validator("title")
    @classmethod
    def title_required(cls,v):
        if not v.strip():
            raise ValueError("Title is required.")
        return v.strip()

class Task(Titled):
    notes:str=Field(default="",max_length=16000)
    priority:Literal["low","normal","high"]="normal"
    status:Literal["todo","in progress","completed","cancelled"]="todo"
    due:str=""
    reminder:str=""
    recurrence:Recurrence="none"
    source_id:str|None=None
    parent_id:str|None=None
    _dates=field_validator("due","reminder")(instant)

class Event(Titled):
    starts:str
    ends:str
    publication_id:str|None=None
    notes:str=Field(default="",max_length=16000)
    reminder:str=""
    recurrence:Recurrence="none"
    source_id:str|None=None
    _dates=field_validator("starts","ends","reminder")(instant)
    @model_validator(mode="after")
    def chronological(self):
        if not self.starts or self.ends<=self.starts:
            raise ValueError("End time must be after start time.")
        return self

class Message(Titled):
    body:str=Field(min_length=1,max_length=48000)
    source:Literal["Manual","WhatsApp"]="Manual"
    sender:str=Field(default="",max_length=250)
    url:str=Field(default="",max_length=2048)
    _url=field_validator("url")(safe_url)

class Flags(Input):
    category:str|None=Field(default=None,max_length=80)
    starred:bool|None=None
    unread:bool|None=None
    archived:bool|None=None
    pinned:bool|None=None
    saved:bool|None=None

class Link(Titled):
    url:str=Field(min_length=1,max_length=2048)
    pinned:bool=False
    position:int=Field(default=0,ge=0,le=100000)
    _url=field_validator("url")(safe_url)

class Publication(Titled):
    kind:Literal["announcement","event"]
    body:str=Field(min_length=1,max_length=24000)
    audience:Literal["all","student","faculty","club","admin"]="all"
    department:str=Field(default="",max_length=100)
    course:str=Field(default="",max_length=100)
    starts:str=""
    expires:str=""
    registration_deadline:str=""
    review:Literal["draft","submitted","published"]="published"
    url:str=Field(default="",max_length=2048)
    location:str=Field(default="",max_length=240)
    pinned:bool=False
    _dates=field_validator("starts","expires","registration_deadline")(instant)
    _url=field_validator("url")(safe_url)
    @model_validator(mode="after")
    def event_time(self):
        if self.kind=="event" and not self.starts:
            raise ValueError("Events require a start time.")
        return self

def existing(db,table,record,user):
    row=db.execute(f"SELECT * FROM {table} WHERE id=? AND owner=?",(record,user["id"])).fetchone()
    if not row:
        raise HTTPException(404,"Item unavailable.")
    return dict(row)

def insert(db,table,values):
    db.execute(f"INSERT INTO {table} ({','.join(values)}) VALUES ({','.join('?' for _ in values)})",tuple(values.values()))

def update(db,table,values,record):
    db.execute(f"UPDATE {table} SET "+",".join(k+"=?" for k in values)+" WHERE id=?",(*values.values(),record))

def store(table,body,user,record=None):
    data=body.model_dump()
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        if record:
            previous=existing(db,table,record,user)
        if data.get("source_id"):
            existing(db,"messages",data["source_id"],user)
        publication=data.get("publication_id")
        if publication:
            if not db.execute("SELECT 1 FROM publications p WHERE p.id=:record AND "+visible_sql(),dict(user,record=publication,today=datetime.now(timezone.utc).isoformat())).fetchone():
                raise HTTPException(404,"Publication unavailable.")
            duplicate=db.execute("SELECT id FROM calendar WHERE owner=? AND publication_id=?",(user["id"],publication)).fetchone()
            if duplicate and duplicate["id"]!=record:
                raise HTTPException(409,"This campus event is already in your calendar.")
        parent=data.get("parent_id")
        if parent:
            top=existing(db,"tasks",parent,user)
            if top["parent_id"] or parent==record or (record and db.execute("SELECT 1 FROM tasks WHERE parent_id=?",(record,)).fetchone()):
                raise HTTPException(422,"Choose a top-level task as the parent.")
        if record:
            update(db,table,data,record)
            if table=="tasks" and previous["status"]!="completed" and data["status"]=="completed" and data["recurrence"]!="none" and data["due"]:
                from .schedule import next_due
                next_date=next_due(data["due"],data["recurrence"],user["timezone"])
                reminder=""
                if data["reminder"]:
                    offset=datetime.fromisoformat(data["due"])-datetime.fromisoformat(data["reminder"])
                    reminder=(datetime.fromisoformat(next_date)-offset).isoformat()
                if not db.execute("SELECT id FROM tasks WHERE repeat_of=?",(record,)).fetchone():
                    insert(db,"tasks",dict(data,id=uid(),owner=user["id"],created=now(),due=next_date,reminder=reminder,status="todo",repeat_of=record))
        else:
            record=uid()
            insert(db,table,dict(id=record,owner=user["id"],created=now(),**data))
        if table=="messages":
            classify(db,record,data["title"]+" "+data["body"])
        audit(db,user["id"],table+".saved",record)
        return existing(db,table,record,user)

@router.get("/items/{kind}")
def items(kind:Kind,q:str=Query("",max_length=200),offset:int=Query(0,ge=0),limit:int=Query(100,ge=1,le=250),user=Depends(principal)):
    order={"links":"pinned DESC,position,title","messages":"pinned DESC,created DESC","calendar":"starts","tasks":"due='',due,created DESC"}[kind]
    with connection() as db:
        if kind=="messages":
            rows=db.execute(f"""SELECT m.*,coalesce(c.action_required,0) AS action_required,
                coalesce(c.deadline,'') AS suggested_deadline,coalesce(c.evidence,'') AS deadline_evidence,
                coalesce(c.subcategory,m.category) AS suggested_category,
                coalesce(c.message_type,'information') AS message_type,
                coalesce(c.task_title,'') AS suggested_task_title,
                coalesce(c.task_summary,'') AS suggested_task_summary,
                coalesce(c.task_confidence,'low') AS task_confidence
                FROM messages m LEFT JOIN classifications c ON c.message=m.id
                WHERE m.owner=? AND instr(lower(title),lower(?))>0 ORDER BY {order},m.id LIMIT ? OFFSET ?""",
                (user["id"],q,limit,offset))
            return [dict(i) for i in rows]
        return [dict(i) for i in db.execute(f"SELECT * FROM {kind} WHERE owner=? AND instr(lower(title),lower(?))>0 ORDER BY {order},id LIMIT ? OFFSET ?",(user["id"],q,limit,offset))]

@router.post("/tasks",status_code=201)
def add_task(data:Task,user=Depends(principal)):
    return store("tasks",data,user)
@router.put("/tasks/{record}")
def edit_task(record:str,data:Task,user=Depends(principal)):
    return store("tasks",data,user,record)
@router.post("/calendar",status_code=201)
def add_event(data:Event,user=Depends(principal)):
    return store("calendar",data,user)
@router.put("/calendar/{record}")
def edit_event(record:str,data:Event,user=Depends(principal)):
    return store("calendar",data,user,record)
@router.post("/links",status_code=201)
def add_link(data:Link,user=Depends(principal)):
    return store("links",data,user)
@router.put("/links/{record}")
def edit_link(record:str,data:Link,user=Depends(principal)):
    return store("links",data,user,record)
@router.post("/messages",status_code=201)
def capture(data:Message,user=Depends(principal)):
    if data.category=="Personal":
        data=data.model_copy(update={"category":suggest(data.title+" "+data.body)["category"]})
    return store("messages",data,user)
@router.patch("/messages/{record}")
def label(record:str,data:Flags,user=Depends(principal)):
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        existing(db,"messages",record,user)
        changes=data.model_dump(exclude_none=True)
        if changes:
            update(db,"messages",changes,record)
            if "category" in changes:
                db.execute("UPDATE classifications SET primary_category=?,subcategory=?,corrected=1 WHERE message=?",(changes["category"],changes["category"],record))
            audit(db,user["id"],"message.organized",record)
        return existing(db,"messages",record,user)

@router.delete("/items/{kind}/{record}")
def remove(kind:Kind,record:str,user=Depends(principal)):
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        existing(db,kind,record,user)
        db.execute(f"DELETE FROM {kind} WHERE id=? AND owner=?",(record,user["id"]))
        audit(db,user["id"],kind+".deleted",record)
    return {"deleted":True}

def suggest(text):
    """Conservative, local-only mail triage. Input may be a full body, never persisted."""
    text=re.sub(r"\s+"," ",text or "").strip()
    category="Personal"
    categories=[("Assignments",r"assignment|coursework|homework|submission|project|case study"),
        ("Examinations",r"exam|midterm|quiz|test|assessment"),
        ("Placement and Career",r"internship|placement|recruit(?:ment)?|job application|career fair|interview"),
        ("Events",r"workshop|seminar|conference|webinar|event|orientation|guest lecture"),
        ("Administrative",r"fee|administration|registrar|scholarship|form|document|verification")]
    for name,pattern in categories:
        if re.search(pattern,text,re.I):
            category=name
            break
    month=r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?"
    date_token=r"(\d{4}-\d{1,2}-\d{1,2}|\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{1,2}(?:st|nd|rd|th)?\s+"+month+r"\s+\d{4}|"+month+r"\s+\d{1,2}(?:st|nd|rd|th)?[,]?\s+\d{4})"
    action_words=r"submit|register|complete|finish|reply|respond|confirm|upload|fill\s+(?:in|out)|pay|sign|apply|return|send|bring|schedule"
    # Exclude negative notices such as "please do not reply" before matching directives.
    non_action=re.compile(r"\b(?:please\s+)?(?:do\s+not|don't|never)\s+(?:reply|respond|send|click|pay|download|open)\b",re.I)
    # Promotional mail often contains imperatives ("save", "download", "register")
    # that are not personal or academic work. Suppress those before looking for tasks.
    newsletter=bool(re.search(r"unsubscribe|email preferences|weekly digest|newsletter|message from our sponsor|sponsored content",text,re.I))
    promotion=bool(re.search(r"\b(?:save up to\s+\d+%|discount|promo code|shop now|buy now|cyber monday|black friday|limited[- ]time offer|special offer)\b",text,re.I))
    request=bool(re.search(r"\b(?:please|kindly|you must|you need to|you are required to|students? must|students? are required to|action required|deadline|due date|no later than|by the end of|students? are requested to)\b",text,re.I))
    month_match=re.search(r"\b(?:due(?:\s+date)?|deadline|no\s+later\s+than|(?:submit|register|complete|apply|upload|return)\b[^.\n]{0,60}?\b(?:by|before))\b[^.\n]{0,50}?"+date_token,text,re.I)
    day=""
    if month_match:
        try:
            from dateutil.parser import parse
            day=parse(month_match[1],dayfirst=True,fuzzy=False).date().isoformat()
        except (ValueError,OverflowError):
            pass
    sentences=re.split(r"(?<=[.!?])\s+|\s*[•▪]\s*",text)
    direct_patterns=(
        re.compile(r"\b(?:please|kindly)\s+(?:(?:you|students?)\s+)?(?:"+action_words+r")\b",re.I),
        re.compile(r"\b(?:you|students?)\s+(?:must|need to|are required to|are requested to|have to)\s+(?:"+action_words+r")\b",re.I),
        re.compile(r"\b(?:remember to|do not forget to|make sure to)\s+(?:"+action_words+r")\b",re.I),
        re.compile(r"\baction required:?\s+(?:"+action_words+r")\b",re.I),
    )
    positive_directive=any(any(p.search(s) for p in direct_patterns) and not non_action.search(s) for s in sentences)
    dated_action=bool(day and re.search(r"\b(?:submit|register|complete|apply|upload|return|respond|confirm|pay|sign|schedule)\b",month_match[0],re.I)) if month_match else False
    academic_deadline=bool(day and category in ("Assignments","Examinations"))
    academic_instruction=bool(category in ("Assignments","Examinations") and re.search(r"\b(?:submit|complete|upload|apply|return|respond|confirm)\b[^.!?]{0,60}\b(?:by|before)\b",text,re.I))
    action=(positive_directive or dated_action or academic_deadline or academic_instruction) and not newsletter and not promotion
    urgent=bool(re.search(r"urgent|mandatory|final notice|action required|immediate action",text,re.I))
    sentences=[s.strip(" -\t") for s in sentences if s.strip()]
    action_sentence=next((s for s in sentences if any(p.search(s) for p in direct_patterns) and not non_action.search(s) and not re.search(r"unsubscribe|email preferences",s,re.I)),"") if action else ""
    if action and not action_sentence and month_match:
        action_sentence=next((s for s in sentences if re.search(r"\b(?:submit|register|complete|apply|upload|return|respond|confirm|pay|sign|schedule)\b",s,re.I) and date_token and re.search(date_token,s,re.I)),"")
    if len(action_sentence)>420:
        action_sentence=action_sentence[:417].rsplit(" ",1)[0]+"…"
    # Keep the suggestion grounded in the sender's own words; never invent an action.
    task_title=action_sentence or ""
    if task_title:
        task_title=re.sub(r"^(?:hi|hello|dear)[^,]{0,50},\s*","",task_title,flags=re.I).strip()
        if len(task_title)>237:
            task_title=task_title[:234].rsplit(" ",1)[0]+"…"
    kind="task" if action else ("newsletter" if newsletter else ("event" if category=="Events" else "information"))
    confidence="high" if action and (request or day) else ("medium" if action else "low")
    date_evidence=month_match[0] if day and month_match else ""
    return {"primary_category":"Academic" if category in ("Assignments","Examinations") else category,
        "priority":"high" if urgent else "normal","urgency":"urgent" if urgent else ("deadline" if day else "unspecified"),
        "confidence":"local rules" if category!="Personal" else "uncertain","category":category,
        "date_suggestion":day,"basis":date_evidence,"action_required":action,
        "message_type":kind,"task_title":task_title,"task_summary":action_sentence,
        "task_confidence":confidence}

def classify(db,record,text):
    info=suggest(text)
    db.execute("""INSERT INTO classifications(message,primary_category,subcategory,priority,urgency,deadline,evidence,action_required,confidence,message_type,task_title,task_summary,task_confidence)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(message) DO UPDATE SET primary_category=excluded.primary_category,subcategory=excluded.subcategory,priority=excluded.priority,urgency=excluded.urgency,deadline=excluded.deadline,evidence=excluded.evidence,action_required=excluded.action_required,confidence=excluded.confidence,message_type=excluded.message_type,task_title=excluded.task_title,task_summary=excluded.task_summary,task_confidence=excluded.task_confidence WHERE classifications.corrected=0""",
        (record,info["primary_category"],info["category"],info["priority"],info["urgency"],info["date_suggestion"],info["basis"],int(info["action_required"]),info["confidence"],info["message_type"],info["task_title"],info["task_summary"],info["task_confidence"]))

@router.get("/messages/{record}/suggestion")
def suggestion(record:str,user=Depends(principal)):
    with connection() as db:
        msg=existing(db,"messages",record,user)
        classification=db.execute("SELECT * FROM classifications WHERE message=?",(record,)).fetchone()
    saved=dict(classification) if classification else {}
    info=suggest(msg["title"]+" "+msg["body"])
    # Imported mail was classified from its complete text in memory; return that
    # saved result rather than downgrading it to the shorter inbox preview.
    if saved:
        info.update(message_type=saved.get("message_type",info["message_type"]),task_title=saved.get("task_title",info["task_title"]),
            task_summary=saved.get("task_summary",info["task_summary"]),task_confidence=saved.get("task_confidence",info["task_confidence"]),
            action_required=bool(saved.get("action_required",info["action_required"])),date_suggestion=saved.get("deadline",info["date_suggestion"]),
            basis=saved.get("evidence",info["basis"]),category=saved.get("subcategory",info["category"]))
    return dict(info,classification=saved or None)

def visible_sql():
    return """p.institution=:institution_id AND (p.owner=:id OR :role='admin' OR
       (p.review='published' AND (p.audience='all' OR p.audience=:role) AND (p.department='' OR p.department=:department)
       AND (p.course='' OR p.course=:course) AND (p.expires='' OR p.expires>:today)))"""

def publish(data,user,record=None):
    if user["role"] not in ("faculty","club","admin") or (user["role"]=="club" and not user["club"]):
        raise HTTPException(403,"Publishing requires an authorised campus role.")
    if user["role"]=="club" and data.review=="published":
        raise HTTPException(403,"Submit club publications for administrator approval.")
    if user["role"]!="admin" and data.course and data.course!=user["course"]:
        raise HTTPException(403,"Course unavailable.")
    if user["role"]!="admin" and data.department and data.department!=user["department"]:
        raise HTTPException(403,"Department unavailable.")
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        if record:
            row=db.execute("SELECT * FROM publications WHERE id=? AND institution=?",(record,user["institution_id"])).fetchone()
            if not row or (row["owner"]!=user["id"] and user["role"]!="admin"):
                raise HTTPException(404,"Publication unavailable.")
            update(db,"publications",data.model_dump(),record)
        else:
            record=uid()
            insert(db,"publications",dict(id=record,owner=user["id"],institution=user["institution_id"],club=user["club"] if user["role"]=="club" else "",created=now(),**data.model_dump()))
        audit(db,user["id"],"publication.saved",record)
    return {"id":record}

@router.get("/publications")
def feed(user=Depends(principal)):
    with connection() as db:
        return [dict(r) for r in db.execute("""SELECT p.*, u.name AS author,coalesce(i.saved,0) AS saved,coalesce(i.acknowledged,0) AS acknowledged
        FROM publications p JOIN users u ON u.id=p.owner LEFT JOIN interactions i ON i.publication=p.id AND i.owner=:id WHERE """+visible_sql()+" ORDER BY p.pinned DESC,p.created DESC",dict(user,today=datetime.now(timezone.utc).isoformat()))]
@router.post("/publications",status_code=201)
def create_publication(data:Publication,user=Depends(principal)):
    return publish(data,user)
@router.put("/publications/{record}")
def edit_publication(record:str,data:Publication,user=Depends(principal)):
    return publish(data,user,record)

class Interaction(Input):
    saved:bool=False
    acknowledged:bool=False
@router.put("/publications/{record}/interaction")
def interact(record:str,data:Interaction,user=Depends(principal)):
    with connection() as db:
        if not db.execute("SELECT 1 FROM publications p WHERE p.id=:record AND "+visible_sql(),dict(user,record=record,today=datetime.now(timezone.utc).isoformat())).fetchone():
            raise HTTPException(404,"Publication unavailable.")
        db.execute("INSERT INTO interactions VALUES(?,?,?,?) ON CONFLICT(publication,owner) DO UPDATE SET saved=excluded.saved, acknowledged=excluded.acknowledged",(record,user["id"],data.saved,data.acknowledged))
    return {"saved":data.saved,"acknowledged":data.acknowledged}

@router.get("/overview")
def overview(user=Depends(principal)):
    with connection() as db:
        owner=(user["id"],)
        return {k:db.execute(sql,(*owner,datetime.now(timezone.utc).isoformat()) if k=="overdue" else owner).fetchone()[0] for k,sql in {
            "open":"SELECT count(*) FROM tasks WHERE owner=? AND status IN ('todo','in progress')",
            "completed":"SELECT count(*) FROM tasks WHERE owner=? AND status='completed'",
            "unread":"SELECT count(*) FROM messages WHERE owner=? AND unread=1 AND archived=0",
            "overdue":"SELECT count(*) FROM tasks WHERE owner=? AND due!='' AND due<? AND status IN ('todo','in progress')"
        }.items()}

@router.get("/search")
def search(q:str=Query(min_length=1,max_length=200),user=Depends(principal)):
    query=q.strip()
    if not query:
        return {}
    result={}
    with connection() as db:
        for table,columns in {"messages":("title","body","category","source","sender"),"tasks":("title","notes","category"),"calendar":("title","notes","category"),"links":("title","url","category")}.items():
            where=" OR ".join(f"lower({col}) LIKE lower(?) ESCAPE '!'" for col in columns)
            needle="%"+query.replace("!","!!").replace("%","!%").replace("_","!_")+"%"
            result[table]=[dict(r) for r in db.execute(f"SELECT * FROM {table} WHERE owner=? AND ({where}) ORDER BY created DESC LIMIT 50",(user["id"],*(needle for _ in columns)))]
        matches=db.execute("SELECT p.*,u.name AS author,coalesce(i.saved,0) AS saved,coalesce(i.acknowledged,0) AS acknowledged FROM publications p JOIN users u ON u.id=p.owner LEFT JOIN interactions i ON i.owner=:id AND i.publication=p.id WHERE "+visible_sql()+" AND (lower(p.title) LIKE lower(:needle) ESCAPE '!' OR lower(p.body) LIKE lower(:needle) ESCAPE '!') ORDER BY p.created DESC LIMIT 50",dict(user,needle=needle,today=datetime.now(timezone.utc).isoformat()))
        result["publications"]=[dict(r) for r in matches]
    return result

@router.delete("/publications/{record}")
def delete_publication(record:str,user=Depends(principal)):
    if user["role"] not in ("admin","faculty","club"):
        raise HTTPException(403)
    with connection() as db:
        result=db.execute("DELETE FROM publications WHERE id=? AND institution=? AND (owner=? OR ?='admin')",(record,user["institution_id"],user["id"],user["role"]))
        if not result.rowcount:
            raise HTTPException(404)
        audit(db,user["id"],"publication.deleted",record)
    return {"deleted":True}
