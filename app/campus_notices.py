from datetime import timedelta
from .notices import notify

def campus_notices(db,current):
    start=current.isoformat()
    tomorrow=(current+timedelta(days=1)).isoformat()
    recent=int((current-timedelta(days=1)).timestamp())
    # Join only eligible recipients; reminder bodies reveal no private campus text.
    sql="""SELECT p.id,p.kind,p.starts,p.registration_deadline,p.created,m.user_id FROM publications p
           JOIN memberships m ON m.institution_id=p.institution
           WHERE p.review='published' AND (p.audience='all' OR p.audience=m.role)
           AND (p.department='' OR p.department=m.department) AND (p.course='' OR p.course=m.course)
           AND (p.expires='' OR p.expires>?) AND (p.created>=? OR p.starts BETWEEN ? AND ? OR p.registration_deadline BETWEEN ? AND ?)"""
    for r in db.execute(sql,(start,recent,start,tomorrow,start,tomorrow)):
        if r["kind"]=="announcement" and r["created"]>=recent:
            notify(db,r["user_id"],"New campus announcement",r["id"],"announcement","published")
        if r["kind"]=="event" and start<=r["starts"]<=tomorrow:
            notify(db,r["user_id"],"Campus event in the next 24 hours",r["id"],"event",r["starts"])
        if start<=r["registration_deadline"]<=tomorrow:
            notify(db,r["user_id"],"Campus registration closes within 24 hours",r["id"],"registration",r["registration_deadline"])
    for r in db.execute("SELECT id,owner FROM messages WHERE created>=? AND unread=1 AND archived=0 AND (starred=1 OR pinned=1 OR lower(title) LIKE ?)",(recent,"%urgent%")):
        notify(db,r["owner"],"Important unread message",r["id"],"important","unread")
