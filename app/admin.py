import argparse
import secrets
from typing import Literal
from fastapi import APIRouter,Depends,HTTPException
from pydantic import Field
from .db import connection,migrate,uid,digest,now,audit
from .auth import Input,principal

router=APIRouter(prefix="/api/admin")
Role=Literal["student","faculty","club","admin"]
class Invite(Input):
    email:str=Field(min_length=3,max_length=254)
    role:Role="student"
    department:str=Field(default="",max_length=100)
    club:str=Field(default="",max_length=100)
    course:str=Field(default="",max_length=100)

def administrator(user=Depends(principal)):
    if user["role"]!="admin":
        raise HTTPException(403,"Institution administrator access required.")
    return user

def invitation(db,inst,data):
    if "@" not in data.email or (data.role=="club" and not data.club.strip()):
        raise HTTPException(422,"A valid email and a club for representatives are required.")

    token=secrets.token_urlsafe(28)
    db.execute("INSERT INTO invitations VALUES(?,?,?,?,?,?,?,?)",(digest(token),inst,data.email.strip().lower(),data.role,data.department,data.club,now()+604800,data.course))
    return {"invite":token}

@router.post("/invitations")
def invite(data:Invite,user=Depends(administrator)):
    with connection() as db:
        audit(db,user["id"],"member.invited",data.email)
        return invitation(db,user["institution_id"],data)
@router.get("/members")
def members(user=Depends(administrator)):
    with connection() as db:
        return [dict(r) for r in db.execute("SELECT u.id,u.name,u.email,m.role,m.department,m.club,m.course FROM users u JOIN memberships m ON u.id=m.user_id WHERE m.institution_id=? ORDER BY u.name",(user["institution_id"],))]

class Access(Input):
    role:Role
    department:str=Field(default="",max_length=100)
    club:str=Field(default="",max_length=100)
    course:str=Field(default="",max_length=100)

@router.put("/members/{member}")
def edit(member:str,data:Access,user=Depends(administrator)):
    if member==user["id"] or (data.role=="club" and not data.club.strip()):
        raise HTTPException(422,"Choose another member and specify their club when applicable.")
    with connection() as db:
        if not db.execute("UPDATE memberships SET role=?,department=?,club=?,course=? WHERE user_id=? AND institution_id=?",(data.role,data.department,data.club,data.course,member,user["institution_id"])).rowcount:
            raise HTTPException(404)
        db.execute("DELETE FROM sessions WHERE user_id=?",(member,))
        audit(db,user["id"],"membership.updated",member)
    return {"updated":True}

if __name__=="__main__":
    parser=argparse.ArgumentParser(description="Bootstrap an institution and one email-bound administrator invitation.")
    parser.add_argument("institution");parser.add_argument("email")
    args=parser.parse_args();migrate()
    with connection() as db:
        inst=uid()
        db.execute("INSERT INTO institutions(id,name) VALUES(?,?)",(inst,args.institution))
        result=invitation(db,inst,Invite(email=args.email,role="admin"))
    print("One-time invitation (valid seven days):",result["invite"])

@router.post("/accept-invite")
def accept_invite(data:dict,user=Depends(principal)):
    token=data.get("invite")
    if not isinstance(token,str) or len(token)>150:
        raise HTTPException(422,"Enter an invitation code.")
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        old=db.execute("SELECT personal FROM institutions WHERE id=?",(user["institution_id"],)).fetchone()
        if not old["personal"] or user["role"]!="student":
            raise HTTPException(409,"An institution membership already exists.")
        invite=db.execute("DELETE FROM invitations WHERE digest=? AND email=? AND expires>? RETURNING *",(digest(token),user["email"],now())).fetchone()
        if not invite:
            raise HTTPException(422,"Invitation unavailable.")
        db.execute("UPDATE memberships SET institution_id=?,role=?,department=?,club=?,course=? WHERE user_id=?",(invite["institution_id"],invite["role"],invite["department"],invite["club"],invite["course"],user["id"]))
        audit(db,user["id"],"institution.joined",invite["institution_id"])
    return {"joined":True}
