"""Delegated read-only mailbox adapters. Persist one provider page per checkpoint."""
import base64
from datetime import datetime, timezone
from html.parser import HTMLParser
import hashlib
import json
import os
import secrets
from urllib.parse import quote, urlencode, urlsplit
import httpx
from cryptography.fernet import Fernet
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from .teams import enabled_for,channel_page
from .auth import origin, principal
from .db import audit, connection, digest, now, uid
from .workspace import insert, suggest, classify

router=APIRouter(prefix="/api/integrations")
GMAIL="https://gmail.googleapis.com/gmail/v1/users/me"
GRAPH="https://graph.microsoft.com/v1.0"
PROVIDERS={
    "google":("https://accounts.google.com/o/oauth2/v2/auth","https://oauth2.googleapis.com/token","https://www.googleapis.com/auth/gmail.readonly"),
    "microsoft":("https://login.microsoftonline.com/organizations/oauth2/v2.0/authorize","https://login.microsoftonline.com/organizations/oauth2/v2.0/token","offline_access User.Read Mail.Read"),
}
PROVIDERS["teams"]=(PROVIDERS["microsoft"][0],PROVIDERS["microsoft"][1],"offline_access User.Read ChannelMessage.Read.All")

def endpoint(p,index):
    url=PROVIDERS[p][index]
    return url.replace("/organizations/","/"+quote(os.environ["TEAMS_TENANT"],safe="")+"/") if p=="teams" else url

def config(provider):
    if provider not in PROVIDERS:
        raise HTTPException(404)
    provider="microsoft" if provider=="teams" else provider
    return (os.getenv(provider.upper()+"_CLIENT_ID"),os.getenv(provider.upper()+"_CLIENT_SECRET"),os.getenv("TOKEN_KEY"))

def redirect_uri(p):
    return origin()+"/api/integrations/"+p+"/callback"

def seal(data,key):
    return Fernet(key).encrypt(json.dumps(data).encode())

@router.get("")
def integrations(user=Depends(principal)):
    with connection() as db:
        rows={r["provider"]:dict(r) for r in db.execute("SELECT provider,identity,scopes,last_sync,error FROM accounts WHERE owner=?",(user["id"],))}
    return [dict(provider=p,configured=all(config(p)) and (p!="teams" or bool(enabled_for(user))),account=rows.get(p)) for p in PROVIDERS]

@router.post("/{p}/connect")
def connect(p:str,request:Request,user=Depends(principal)):
    client,_,key=config(p)
    if not all(config(p)) or (p=="teams" and not enabled_for(user)):
        raise HTTPException(503,"Configure provider credentials and TOKEN_KEY on the server.")
    state,verifier=secrets.token_urlsafe(32),secrets.token_urlsafe(48)
    challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    with connection() as db:
        db.execute("INSERT INTO oauth_states VALUES(?,?,?,?,?,?)",(digest(state),user["id"],digest(request.cookies["sid"]),p,verifier,now()+600))
    params=dict(client_id=client,redirect_uri=redirect_uri(p),response_type="code",scope=PROVIDERS[p][2],code_challenge=challenge,code_challenge_method="S256",state=state)
    if p=="google":
        params.update(access_type="offline",prompt="consent")
    return {"url":endpoint(p,0)+"?"+urlencode(params)}

@router.get("/{p}/callback")
def callback(p:str,state:str,request:Request,code:str="",error:str="",user=Depends(principal)):
    client,secret,key=config(p)
    with connection() as db:
        claim=db.execute("DELETE FROM oauth_states WHERE digest=? AND owner=? AND session=? AND provider=? AND expires>? RETURNING verifier",(digest(state),user["id"],digest(request.cookies["sid"]),p,now())).fetchone()
    if not claim or error or not code:
        raise HTTPException(400,"Authorisation expired or was declined. Start again from Connections.")
    try:
        response=httpx.post(endpoint(p,1),data=dict(code=code,client_id=client,client_secret=secret,code_verifier=claim[0],redirect_uri=redirect_uri(p),grant_type="authorization_code"),timeout=15)
        response.raise_for_status()
        tokens=response.json()
        required={"google":"https://www.googleapis.com/auth/gmail.readonly","microsoft":"Mail.Read","teams":"ChannelMessage.Read.All"}[p]
        if required.casefold() not in {s.casefold() for s in tokens.get("scope","").split()}:
            raise ValueError("Requested mailbox or channel permission was not granted")
        headers={"Authorization":"Bearer "+tokens["access_token"]}
        identity=httpx.get(GMAIL+"/profile" if p=="google" else GRAPH+"/me?$select=userPrincipalName",headers=headers,timeout=15)
        identity.raise_for_status()
        email=identity.json()["emailAddress" if p=="google" else "userPrincipalName"]
        encrypted=seal({"refresh_token":tokens["refresh_token"]},key)
    except (httpx.HTTPError,KeyError,ValueError):
        raise HTTPException(502,"Unable to verify the provider account and offline access.")
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        prior=db.execute("SELECT id,identity FROM accounts WHERE owner=? AND provider=?",(user["id"],p)).fetchone()
        if prior and prior["identity"]!=email:
            raise HTTPException(409,"Disconnect the previous account before switching identities.")
        db.execute("""INSERT INTO accounts(id,owner,provider,identity,credential,scopes) VALUES(?,?,?,?,?,?)
        ON CONFLICT(owner,provider) DO UPDATE SET credential=excluded.credential,scopes=excluded.scopes,error='',next_run=0,failures=0,lease='',lease_until=0""",(digest(user["id"]+"|"+p+"|"+email.casefold()),user["id"],p,email,encrypted,tokens.get("scope","")))
        audit(db,user["id"],p+".connected",email)
    return RedirectResponse("/#Connections",status_code=303)

@router.delete("/{p}")
def disconnect(p:str,user=Depends(principal)):
    config(p)
    with connection() as db:
        db.execute("DELETE FROM accounts WHERE owner=? AND provider=?",(user["id"],p))
        db.execute("DELETE FROM oauth_states WHERE owner=? AND provider=?",(user["id"],p))
    return {"message":"Disconnected. Previously imported items remain in your inbox."}

@router.post("/{p}/sync")
def queue(p:str,user=Depends(principal)):
    with connection() as db:
        if not db.execute("UPDATE accounts SET next_run=0 WHERE owner=? AND provider=? AND failures=0",(user["id"],p)).rowcount:
            raise HTTPException(409,"Connect the account or wait for the scheduled retry.")
    if not sync_one(user["id"],p):
        raise HTTPException(409,"A sync is already running. Refresh Connections shortly.")
    with connection() as db:
        row=db.execute("SELECT error FROM accounts WHERE owner=? AND provider=?",(user["id"],p)).fetchone()
    return {"message":row["error"] or "Sync completed."}

def get(url,token,params=None):
    r=httpx.get(url,headers={"Authorization":"Bearer "+token},params=params,timeout=15)
    r.raise_for_status()
    return r.json()

class _MailText(HTMLParser):
    def __init__(self):
        super().__init__();self.parts=[];self.ignored=0
    def handle_starttag(self,tag,attrs):
        if tag.lower() in ("script","style","head"):
            self.ignored+=1
    def handle_endtag(self,tag):
        if tag.lower() in ("script","style","head") and self.ignored:
            self.ignored-=1
    def handle_data(self,value):
        if not self.ignored and value.strip(): self.parts.append(value.strip())

def _html_text(value):
    parser=_MailText();parser.feed(value or "")
    return " ".join(parser.parts)

def _gmail_body(payload):
    """Decode only inline text body parts; never fetch or persist attachments."""
    plain=[];html=[]
    def walk(part):
        if part.get("filename"):
            return
        mime=part.get("mimeType","").lower()
        data=(part.get("body") or {}).get("data")
        if data and mime in ("text/plain","text/html"):
            try:
                raw=base64.urlsafe_b64decode(data+"="*((4-len(data)%4)%4)).decode("utf-8","replace")
                (plain if mime=="text/plain" else html).append(raw)
            except (ValueError,UnicodeError):
                pass
        for child in part.get("parts",[]):
            walk(child)
    walk(payload or {})
    text="\n".join(plain).strip() or _html_text("\n".join(html))
    return " ".join(text.split())[:48000]

def gmail_page(cursor,token,email):
    baseline=cursor.get("baseline")
    history=cursor.get("history")
    if not history and not baseline:
        baseline=get(GMAIL+"/profile",token)["historyId"]
    params={"maxResults":25}
    if cursor.get("page"):
        params["pageToken"]=cursor["page"]
    if history:
        data=get(GMAIL+"/history",token,dict(params,startHistoryId=history,historyTypes="messageAdded"))
        ids={entry["message"]["id"] for change in data.get("history",[]) for entry in change.get("messagesAdded",[])}
    else:
        data=get(GMAIL+"/messages",token,dict(params,labelIds="INBOX"))
        ids={m["id"] for m in data.get("messages",[])}
    entries=[]
    for mid in ids:
        try:
            msg=get(GMAIL+"/messages/"+quote(mid,safe=""),token,{"format":"full"})
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code==404:
                continue
            raise
        if "INBOX" not in msg.get("labelIds",[]):
            continue
        headers={h["name"].lower():h["value"] for h in msg["payload"].get("headers",[])}
        title=headers.get("subject") or "(No subject)"
        preview=msg.get("snippet","")
        full=_gmail_body(msg.get("payload",{}))
        entries.append(dict(external_id=mid,title=title,body=preview,classification_text=title+"\n"+full,sender=headers.get("from",""),url="https://mail.google.com/mail/?authuser="+quote(email,safe="")+"#inbox/"+quote(msg["threadId"],safe=""),unread=int("UNREAD" in msg.get("labelIds",[])),created=int(msg["internalDate"])//1000))
    if data.get("nextPageToken"):
        return entries,dict(history=history,baseline=baseline,page=data["nextPageToken"]),True
    return entries,{"history":data.get("historyId") if history else baseline},False

def graph_page(cursor,token):
    url=cursor.get("url",GRAPH+"/me/mailFolders/inbox/messages/delta?$select=id,subject,from,body,bodyPreview,webLink,isRead,receivedDateTime")
    if urlsplit(url).netloc!="graph.microsoft.com" or urlsplit(url).scheme!="https":
        raise ValueError("Invalid provider checkpoint.")
    data=get(url,token)
    entries=[]
    for m in data["value"]:
        if "@removed" in m or "receivedDateTime" not in m:
            continue
        link=m.get("webLink","")
        title=m.get("subject") or "(No subject)"
        content=(m.get("body") or {}).get("content","")
        content=_html_text(content) if (m.get("body") or {}).get("contentType","").lower()=="html" else content
        entries.append(dict(external_id=m["id"],title=title,body=m.get("bodyPreview",""),classification_text=(title+"\n"+" ".join(content.split()))[:48000],sender=(m.get("from") or {}).get("emailAddress",{}).get("address",""),url=link if link.startswith("https://") else "",unread=int(not m.get("isRead",False)),created=int(datetime.fromisoformat(m["receivedDateTime"].replace("Z","+00:00")).timestamp())))
    return entries,{"url":data.get("@odata.nextLink") or data["@odata.deltaLink"]},"@odata.nextLink" in data

def sync_one(owner=None,provider=None):
    lease=uid()
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        if owner is not None and provider is not None:
            a=db.execute("SELECT * FROM accounts WHERE owner=? AND provider=? AND next_run<=? AND lease_until<=? ORDER BY next_run LIMIT 1",(owner,provider,now(),now())).fetchone()
        else:
            a=db.execute("SELECT * FROM accounts WHERE next_run<=? AND lease_until<=? ORDER BY next_run LIMIT 1",(now(),now())).fetchone()
        if not a:
            return False
        db.execute("UPDATE accounts SET lease=?,lease_until=? WHERE id=?",(lease,now()+600,a["id"]))
    p=a["provider"]
    try:
        client,secret,key=config(p)
        refresh=json.loads(Fernet(key).decrypt(a["credential"]))["refresh_token"]
        r=httpx.post(endpoint(p,1),data=dict(client_id=client,client_secret=secret,refresh_token=refresh,grant_type="refresh_token"),timeout=15)
        r.raise_for_status()
        tokens=r.json()
        if tokens.get("refresh_token"):
            with connection() as db:
                db.execute("UPDATE accounts SET credential=? WHERE id=? AND lease=?",(seal({"refresh_token":tokens["refresh_token"]},key),a["id"],lease))
        cursor=json.loads(a["cursor"])
        token=tokens["access_token"]
        if p=="google":
            entries,new,more=gmail_page(cursor,token,a["identity"])
        elif p=="teams":
            with connection() as db:
                membership=db.execute("SELECT institution_id FROM memberships WHERE user_id=?",(a["owner"],)).fetchone()
            if not membership or not enabled_for(membership):
                raise ValueError("Channel unavailable.")
            entries,new,more=channel_page(cursor,token,get)
        else:
            entries,new,more=graph_page(cursor,token)
        with connection() as db:
            db.execute("BEGIN IMMEDIATE")
            if not db.execute("SELECT 1 FROM accounts WHERE id=? AND lease=?",(a["id"],lease)).fetchone():
                return True
            for entry in entries:
                classification_text=entry.pop("classification_text",entry["title"]+" "+entry["body"])
                old=db.execute("SELECT id FROM messages WHERE account_id=? AND external_id=?",(a["id"],entry["external_id"])).fetchone()
                if old:
                    db.execute("UPDATE messages SET title=?,body=?,sender=?,url=? WHERE id=?",(entry["title"],entry["body"],entry["sender"],entry["url"],old[0]))
                else:
                    ident=uid()
                    insert(db,"messages",dict(id=ident,owner=a["owner"],source={"google":"Gmail","microsoft":"Outlook","teams":"Microsoft Teams"}[p],account_id=a["id"],category=suggest(classification_text)["category"],**entry))
                classify(db,old["id"] if old else ident,classification_text)
                if not old:
                    audit(db,a["owner"],"message.imported",ident)
            db.execute("UPDATE accounts SET cursor=?,last_sync=?,error='',failures=0,next_run=?,lease_until=0,lease='' WHERE id=?",(json.dumps(new),a["last_sync"] if more else now(),now()+(0 if more else 300),a["id"]))
    except Exception as exc:
        # Store a bounded public error code. Provider responses can contain mailbox data.
        status=exc.response.status_code if isinstance(exc,httpx.HTTPStatusError) else 0
        wait=min(3600,30*2**min(a["failures"],7))
        if status==429:
            retry=exc.response.headers.get("Retry-After","")
            wait=max(wait,min(int(retry),86400)) if retry.isdigit() and len(retry)<12 else wait
        with connection() as db:
            db.execute("UPDATE accounts SET error=?,failures=failures+1,next_run=?,lease='',lease_until=0,cursor=? WHERE id=? AND lease=?",(f"Sync failed ({status or 'configuration/network'}). Check connection.",now()+wait,"{}" if status in (404,410) else a["cursor"],a["id"],lease))
    return True
