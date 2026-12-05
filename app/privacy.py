import hmac
from fastapi import APIRouter,Depends,HTTPException,Response
from pydantic import Field
from .auth import Input,matches,principal
from .db import connection,now,digest,audit
router=APIRouter(prefix="/api/privacy")

class Confirm(Input):
    password:str=Field(min_length=1,max_length=256)

@router.get("/export")
def export(user=Depends(principal)):
    result={"profile":user}
    with connection() as db:
        for table in ("messages","calendar","tasks","links","interactions","publications","notifications","preferences"):
            result[table]=[dict(r) for r in db.execute(f"SELECT * FROM {table} WHERE owner=?",(user["id"],))]
    return result

@router.post("/delete")
def delete(data:Confirm,response:Response,user=Depends(principal)):
    ident=user["id"]
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        stored=db.execute("SELECT password FROM users WHERE id=?",(ident,)).fetchone()[0]
        if not matches(data.password,stored):
            raise HTTPException(403,"Confirm your password.")
        if user["role"]=="admin":
            peers=db.execute("SELECT role FROM memberships WHERE institution_id=? AND user_id!=?",(user["institution_id"],ident)).fetchall()
            if peers and all(p["role"]!="admin" for p in peers):
                raise HTTPException(409,"Assign another administrator first.")
        for table in ("accounts","oauth_states","avatars","ai_usage","preferences","notifications","interactions","attachments","publications","links","calendar","tasks","messages"):
            db.execute(f"DELETE FROM {table} WHERE owner=?",(ident,))
        for table in ("sessions","challenges","memberships"):
            db.execute(f"DELETE FROM {table} WHERE user_id=?",(ident,))
        db.execute("DELETE FROM audit WHERE actor=?",(ident,))
        db.execute("DELETE FROM invitations WHERE email=?",(user["email"],))
        db.execute("DELETE FROM users WHERE id=?",(ident,))
    response.delete_cookie("sid")
    return {"deleted":True}
