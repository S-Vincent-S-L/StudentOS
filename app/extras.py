import io
from fastapi import APIRouter,Depends,HTTPException,Request,Response
from PIL import Image,UnidentifiedImageError
from .auth import principal
from .db import connection,uid
from .admin import administrator
from .workspace import Link
router=APIRouter(prefix="/api")

@router.put("/auth/avatar")
async def avatar(request:Request,user=Depends(principal)):
    raw=await request.body()
    try:
        with Image.open(io.BytesIO(raw),formats=["JPEG","PNG"]) as im:
            if max(im.size)>2048:
                raise ValueError()
            im.thumbnail((256,256))
            out=io.BytesIO()
            im.convert("RGB").save(out,"JPEG",quality=85)
    except (OSError,ValueError,Image.DecompressionBombError):
        raise HTTPException(422,"Choose a JPEG or PNG up to 2048 pixels and 128 KiB.")
    with connection() as db:
        db.execute("INSERT INTO avatars VALUES(?,?) ON CONFLICT(owner) DO UPDATE SET content=excluded.content",(user["id"],out.getvalue()))
    return {"saved":True}

@router.get("/auth/avatar")
def get_avatar(user=Depends(principal)):
    with connection() as db:
        r=db.execute("SELECT content FROM avatars WHERE owner=?",(user["id"],)).fetchone()
    return Response(bytes(r[0]),media_type="image/jpeg") if r else Response(status_code=204)

@router.get("/campus-links")
def campus_links(user=Depends(principal)):
    with connection() as db:
        return [dict(r) for r in db.execute("SELECT id,title,url,category FROM campus_links WHERE institution=? ORDER BY title",(user["institution_id"],))]

@router.post("/campus-links")
def campus_add(data:Link,user=Depends(administrator)):
    ident=uid()
    with connection() as db:
        db.execute("INSERT INTO campus_links VALUES(?,?,?,?,?)",(ident,user["institution_id"],data.title,data.url,data.category))
    return {"id":ident}
@router.delete("/campus-links/{record}")
def campus_delete(record:str,user=Depends(administrator)):
    with connection() as db:
        if not db.execute("DELETE FROM campus_links WHERE id=? AND institution=?",(record,user["institution_id"])).rowcount:
            raise HTTPException(404)
    return {"deleted":True}

@router.get("/insights")
def insights(user=Depends(principal)):
    with connection() as db:
        by_category=[dict(r) for r in db.execute("SELECT category,count(*) AS total FROM messages WHERE owner=? GROUP BY category ORDER BY total DESC",(user["id"],))]
        by_source=[dict(r) for r in db.execute("SELECT source,count(*) AS total FROM messages WHERE owner=? GROUP BY source ORDER BY total DESC",(user["id"],))]
        by_status=[dict(r) for r in db.execute("SELECT status,count(*) AS total FROM tasks WHERE owner=? GROUP BY status ORDER BY total DESC",(user["id"],))]
    return {"categories":by_category,"sources":by_source,"statuses":by_status}
