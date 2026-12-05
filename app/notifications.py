from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field
from .auth import Input,principal
from .db import connection
router=APIRouter(prefix="/api")

class Preferences(Input):
    reminders:bool=True
    email_enabled:bool=False
    quiet_start:int=Field(default=0,ge=0,le=23)
    quiet_end:int=Field(default=0,ge=0,le=23)

@router.get("/notifications")
def notifications(user=Depends(principal)):
    with connection() as db:
        return [dict(r) for r in db.execute("SELECT * FROM notifications WHERE owner=? ORDER BY created DESC LIMIT 200",(user["id"],))]
@router.post("/notifications/{id}/read")
def read(id:str,user=Depends(principal)):
    with connection() as db:
        if not db.execute("UPDATE notifications SET unread=0 WHERE id=? AND owner=?",(id,user["id"])).rowcount:
            raise HTTPException(404)
    return {"read":True}
@router.get("/preferences")
def preferences(user=Depends(principal)):
    with connection() as db:
        r=db.execute("SELECT email_enabled,reminders,quiet_start,quiet_end FROM preferences WHERE owner=?",(user["id"],)).fetchone()
    return dict(r) if r else Preferences().model_dump()
@router.put("/preferences")
def save(data:Preferences,user=Depends(principal)):
    with connection() as db:
        db.execute("INSERT INTO preferences VALUES(?,?,?,?,?) ON CONFLICT(owner) DO UPDATE SET reminders=excluded.reminders,quiet_start=excluded.quiet_start,quiet_end=excluded.quiet_end,email_enabled=excluded.email_enabled",(user["id"],data.reminders,data.quiet_start,data.quiet_end,data.email_enabled))
    return data
