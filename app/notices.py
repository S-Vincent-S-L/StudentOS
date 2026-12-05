from datetime import datetime,timezone
from zoneinfo import ZoneInfo
from .auth import deliver,origin
from .db import connection,now,uid

def notify(db,owner,title,item,kind,occurrence):
    row=db.execute("SELECT u.timezone,coalesce(p.reminders,1) AS enabled,coalesce(p.quiet_start,0) AS start,coalesce(p.quiet_end,0) AS stop,coalesce(p.email_enabled,0) AS email FROM users u LEFT JOIN preferences p ON p.owner=u.id WHERE u.id=?",(owner,)).fetchone()
    if not row or not row["enabled"]:
        return
    hour=datetime.now(timezone.utc).astimezone(ZoneInfo(row["timezone"])).hour
    start,end=row["start"],row["stop"]
    if start<=hour<end or (start>end and (hour>=start or hour<end)):
        return
    ident=uid()
    new=db.execute("""INSERT INTO notifications(id,owner,title,item,kind,occurrence,created) VALUES(?,?,?,?,?,?,?)
        ON CONFLICT(owner,item,kind,occurrence) DO NOTHING""",(ident,owner,title,item,kind,occurrence,now())).rowcount
    if new and row["email"]:
        db.execute("INSERT INTO mail_jobs(notification) VALUES(?)",(ident,))

def email_one():
    claim=uid()
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        row=db.execute("""SELECT j.*,u.email FROM mail_jobs j JOIN notifications n ON n.id=j.notification JOIN users u ON u.id=n.owner JOIN preferences p ON p.owner=n.owner
        WHERE p.email_enabled=1 AND j.delivered IS NULL AND j.next_run<=? AND j.lease_until<=? ORDER BY j.next_run LIMIT 1""",(now(),now())).fetchone()
        if not row:
            return
        db.execute("UPDATE mail_jobs SET lease=?,lease_until=? WHERE notification=?",(claim,now()+120,row["notification"]))
    try:
        deliver(row["email"],origin()+"/#Notifications","Workspace reminder",body="A reminder is available in your StudentOS workspace.")
    except Exception:
        with connection() as db:
            db.execute("UPDATE mail_jobs SET attempts=attempts+1,next_run=?,lease_until=0 WHERE notification=? AND lease=?",(now()+min(3600,30*2**min(7,row["attempts"])),row["notification"],claim))
        return
    with connection() as db:
        db.execute("UPDATE mail_jobs SET delivered=?,lease_until=0 WHERE notification=? AND lease=?",(now(),row["notification"],claim))
