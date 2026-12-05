import hashlib
import hmac
import os
import re
import secrets
import smtplib
from email.message import EmailMessage
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from .db import ROOT, audit, connection, digest, now, uid

router = APIRouter(prefix="/api/auth")
origin = lambda: os.getenv("APP_ORIGIN", "http://127.0.0.1:8000").rstrip("/")

class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)

class Credentials(Input):
    email: str = Field(max_length=254)
    password: str = Field(min_length=1, max_length=256)

class Register(Credentials):
    name: str = Field(min_length=1, max_length=90)
    invite: str = Field(default="", max_length=200)

class Email(Input):
    email: str = Field(max_length=254)

class Token(Input):
    token: str = Field(min_length=20, max_length=120)

class Reset(Token):
    password: str = Field(min_length=12, max_length=256)

class Profile(Input):
    name: str = Field(min_length=1, max_length=90)
    timezone: str = Field(max_length=80)
    theme: str = Field(pattern="^(auto|light|dark)$")

def derive(password, salt, parallelism=3):
    return hashlib.scrypt(password.encode(), salt=salt, n=2**15, r=8, p=parallelism, maxmem=64*1024*1024).hex()

def encode(password):
    salt = secrets.token_bytes(16)
    return "scrypt3." + salt.hex() + "." + derive(password, salt)

def matches(password, encoded):
    parts=encoded.split(".")
    salt,stored=parts[-2:]
    return hmac.compare_digest(derive(password,bytes.fromhex(salt),3 if len(parts)==3 else 1),stored)

def limited(bucket, maximum=12):
    with connection() as db:
        db.execute("""INSERT INTO attempts VALUES(?,?,1) ON CONFLICT(bucket) DO UPDATE SET
          count=CASE WHEN attempts.started < ? THEN 1 ELSE attempts.count+1 END,
          started=CASE WHEN attempts.started < ? THEN excluded.started ELSE attempts.started END""",
          (digest(bucket), now(), now()-900, now()-900))
        count = db.execute("SELECT count FROM attempts WHERE bucket=?", (digest(bucket),)).fetchone()[0]
    if count > maximum:
        raise HTTPException(429, "Please try again in 15 minutes.")

def principal(request: Request):
    with connection() as db:
        row = db.execute("""SELECT u.id,u.name,u.email,u.timezone,u.theme,m.role,m.department,m.club,m.course,
          i.id AS institution_id,i.name AS institution,i.personal FROM sessions s JOIN users u ON u.id=s.user_id
          JOIN memberships m ON m.user_id=u.id JOIN institutions i ON i.id=m.institution_id
          WHERE s.digest=? AND s.expires>? AND u.verified=1""", (digest(request.cookies.get("sid","")),now())).fetchone()
    if not row:
        raise HTTPException(401,"Sign in to continue.")
    return dict(row)

def deliver(email, link, purpose, body="Open this link within 30 minutes."):
    message = EmailMessage()
    message["To"], message["From"] = email, os.getenv("MAIL_FROM","studentos@localhost")
    message["Subject"] = "StudentOS • " + purpose
    message.set_content(body + "\n\n" + link)
    if os.getenv("SMTP_HOST"):
        try:
            with smtplib.SMTP(os.environ["SMTP_HOST"], int(os.getenv("SMTP_PORT","587")), timeout=10) as smtp:
                smtp.starttls()
                if os.getenv("SMTP_USER"):
                    smtp.login(os.environ["SMTP_USER"],os.environ["SMTP_PASSWORD"])
                smtp.send_message(message)
        except (OSError,smtplib.SMTPException) as exc:
            raise HTTPException(503,"Email delivery unavailable. Please retry.") from exc
    elif os.getenv("MAIL_MODE") == "file" and urlsplit(origin()).hostname in ("localhost","127.0.0.1"):
        folder = Path(os.getenv("MAIL_DIR",str(ROOT/"var/mail")))
        folder.mkdir(parents=True,exist_ok=True,mode=0o700)
        with open(folder / (uid()+".eml"),"xb",opener=lambda path,flags:os.open(path,flags,0o600)) as out:
            out.write(message.as_bytes())
    else:
        raise HTTPException(503,"Email delivery requires configuration.")

def challenge(db,user,email,purpose):
    token = secrets.token_urlsafe(32)
    db.execute("DELETE FROM challenges WHERE user_id=? AND purpose=?", (user,purpose))
    db.execute("INSERT INTO challenges VALUES(?,?,?,?)",(digest(token),user,purpose,now()+1800))
    deliver(email,origin()+"/#"+purpose+"="+token,purpose)

@router.post("/register",status_code=202)
def register(data:Register, request:Request):
    limited("register:"+request.client.host,20)
    email = data.email.strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+",email) or len(data.password)<12 or not data.name.strip():
        raise HTTPException(422,"Enter your name, a valid email and a password of at least 12 characters.")
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM users WHERE email=?",(email,)).fetchone():
            return {"message":"Existing accounts can sign in or request another verification link."}
        user = uid()
        if data.invite:
            invite=db.execute("DELETE FROM invitations WHERE digest=? AND email=? AND expires>? RETURNING *",(digest(data.invite),email,now())).fetchone()
            if not invite:
                raise HTTPException(422,"Invalid or expired invitation.")
            inst,role,dept,club,course = [invite[k] for k in ("institution_id","role","department","club","course")]
        else:
            inst,role,dept,club,course=uid(),"student","","",""
            db.execute("INSERT INTO institutions(id,name,personal) VALUES(?,?,1)",(inst,"Personal workspace"))
        db.execute("INSERT INTO users(id,email,password,name) VALUES(?,?,?,?)",(user,email,encode(data.password),data.name.strip()))
        db.execute("INSERT INTO memberships VALUES(?,?,?,?,?,?)",(user,inst,role,dept,club,course))
        challenge(db,user,email,"verify")
    return {"message":"Check your email to verify your account."}

@router.post("/login")
def login(data:Credentials,request:Request,response:Response):
    limited("login:"+request.client.host,40)
    email=data.email.strip().lower()
    limited("identity:"+email)
    with connection() as db:
        row=db.execute("SELECT * FROM users WHERE email=?",(email,)).fetchone()
        encoded=row["password"] if row else "scrypt3."+"00"*16+"."+"0"*128
        if not matches(data.password,encoded) or not row:
            raise HTTPException(401,"Email or password is incorrect.")
        if not row["verified"]:
            raise HTTPException(403,"Verify your email before signing in.")
        token=secrets.token_urlsafe(32)
        db.execute("INSERT INTO sessions VALUES(?,?,?)",(digest(token),row["id"],now()+604800))
        response.set_cookie("sid",token,httponly=True,secure=origin().startswith("https://"),samesite="lax",max_age=604800)
    return {"message":"Signed in."}

@router.post("/logout")
def logout(request:Request,response:Response):
    with connection() as db:
        db.execute("DELETE FROM sessions WHERE digest=?",(digest(request.cookies.get("sid","")),))
    response.delete_cookie("sid")
    return {"message":"Signed out."}

def consume(db,token,purpose):
    row=db.execute("DELETE FROM challenges WHERE digest=? AND purpose=? AND expires>? RETURNING user_id",(digest(token),purpose,now())).fetchone()
    if not row:
        raise HTTPException(400,"This link has expired or has already been used.")
    return row[0]

@router.post("/verify")
def verify(data:Token):
    with connection() as db:
        db.execute("UPDATE users SET verified=1 WHERE id=?",(consume(db,data.token,"verify"),))
    return {"message":"Email verified. You can sign in."}

@router.post("/reset")
def reset(data:Reset):
    with connection() as db:
        user=consume(db,data.token,"reset")
        db.execute("UPDATE users SET password=?,verified=1 WHERE id=?",(encode(data.password),user))
        db.execute("DELETE FROM sessions WHERE user_id=?",(user,))
    return {"message":"Password changed. Sign in again."}

@router.post("/email/{purpose}")
def send_link(purpose:str,data:Email,request:Request):
    if purpose not in ("verify","reset"):
        raise HTTPException(404)
    limited("mail:"+request.client.host)
    with connection() as db:
        row=db.execute("SELECT * FROM users WHERE email=?",(data.email.strip().lower(),)).fetchone()
        if row and (purpose=="reset" or not row["verified"]):
            challenge(db,row["id"],row["email"],purpose)
    return {"message":"If eligible, your account will receive an email."}

@router.get("/me")
def me(user=Depends(principal)):
    return user

@router.patch("/me")
def profile(data:Profile,user=Depends(principal)):
    try:
        ZoneInfo(data.timezone)
    except (ValueError,ZoneInfoNotFoundError):
        raise HTTPException(422,"Choose a valid IANA time zone.")
    if not data.name.strip():
        raise HTTPException(422,"Name is required.")
    with connection() as db:
        db.execute("UPDATE users SET name=?, timezone=?, theme=? WHERE id=?",(data.name.strip(),data.timezone,data.theme,user["id"]))
        audit(db,user["id"],"profile.updated",user["id"])
    return {"message":"Profile saved."}
