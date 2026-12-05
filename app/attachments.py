from datetime import datetime,timezone
from urllib.parse import quote
from fastapi import APIRouter,Depends,HTTPException,Request,Response
from .auth import principal
from .db import connection,uid,now
from .workspace import visible_sql

router=APIRouter(prefix="/api/publications")

def can_read(db,record,user):
    if not db.execute("SELECT 1 FROM publications p WHERE p.id=:record AND "+visible_sql(),dict(user,record=record,today=datetime.now(timezone.utc).isoformat())).fetchone():
        raise HTTPException(404,"Publication unavailable.")

@router.post("/{record}/attachments",status_code=201)
async def upload(record:str,request:Request,user=Depends(principal)):
    name=request.headers.get("x-filename","").strip()
    if len(name)>120 or not name.lower().endswith(".pdf") or any(ord(c)<32 or c in '/\\' for c in name):
        raise HTTPException(422,"Use a PDF filename.")
    payload=await request.body()
    if not payload.startswith(b"%PDF-") or b"%%EOF" not in payload[-2048:]:
        raise HTTPException(422,"Invalid PDF file.")
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        can_read(db,record,user)
        author=db.execute("SELECT owner FROM publications WHERE id=?",(record,)).fetchone()[0]
        if user["role"] not in ("faculty","club","admin") or (user["role"]!="admin" and user["id"]!=author):
            raise HTTPException(403)
        if db.execute("SELECT count(*) FROM attachments WHERE publication=?",(record,)).fetchone()[0]>=5:
            raise HTTPException(422,"Maximum five attachments per publication.")
        ident=uid()
        db.execute("INSERT INTO attachments VALUES(?,?,?,?,?,?)",(ident,record,user["id"],name,payload,now()))
    return {"id":ident}

@router.get("/{record}/attachments")
def files(record:str,user=Depends(principal)):
    with connection() as db:
        can_read(db,record,user)
        return [dict(r) for r in db.execute("SELECT id,filename FROM attachments WHERE publication=?",(record,))]

@router.get("/{record}/attachments/{file}")
def download(record:str,file:str,user=Depends(principal)):
    with connection() as db:
        can_read(db,record,user)
        r=db.execute("SELECT filename,content FROM attachments WHERE publication=? AND id=?",(record,file)).fetchone()
        if not r:
            raise HTTPException(404)
    return Response(bytes(r["content"]),media_type="application/octet-stream",headers={"Content-Disposition":"attachment; filename*=UTF-8''"+quote(r["filename"],safe="")})
