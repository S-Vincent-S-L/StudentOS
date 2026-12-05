import argparse
import time
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from dateutil.rrule import DAILY, WEEKLY, MONTHLY, rrule
from .db import connection, migrate, now, uid
from .providers import sync_one
from .notices import notify,email_one
from .campus_notices import campus_notices

def latest(start, recurrence, current, zone):
    first=datetime.fromisoformat(start).astimezone(zone)
    if first>current:
        return None
    if recurrence=="none":
        return first
    return rrule({"daily":DAILY,"weekly":WEEKLY,"monthly":MONTHLY}[recurrence],dtstart=first).before(current,inc=True)

def reminders():
    current=datetime.now(timezone.utc)
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        for table,condition in (("tasks","AND r.status IN ('todo','in progress')"),("calendar","")):
            rows=db.execute(f"""SELECT r.*,u.timezone,coalesce(p.quiet_start,0) AS qs,coalesce(p.quiet_end,0) AS qe
            FROM {table} r JOIN users u ON u.id=r.owner LEFT JOIN preferences p ON p.owner=r.owner
            WHERE r.reminder!='' AND coalesce(p.reminders,1)=1 {condition}""")
            for r in rows:
                zone=ZoneInfo(r["timezone"])
                hour=current.astimezone(zone).hour
                start,end=r["qs"],r["qe"]
                if (start<=hour<end) or (start>end and (hour>=start or hour<end)):
                    continue
                due=latest(r["reminder"],r["recurrence"],current,zone)
                if due:
                    notify(db,r["owner"],r["title"],r["id"],table,due.isoformat())
        for r in db.execute("SELECT * FROM tasks WHERE status IN ('todo','in progress') AND due!='' AND due<=?",(current.isoformat(),)):
            notify(db,r["owner"],"Overdue: "+r["title"],r["id"],"overdue",r["due"])
        for r in db.execute("SELECT * FROM accounts WHERE error!=''"):
            notify(db,r["owner"],r["provider"].title()+" sync needs attention",r["id"],"integration",str(r["last_sync"]))
        campus_notices(db,current)
        db.execute("DELETE FROM sessions WHERE expires<?",(now(),))
        db.execute("DELETE FROM challenges WHERE expires<?",(now(),))
        db.execute("DELETE FROM oauth_states WHERE expires<?",(now(),))
        db.execute("DELETE FROM attempts WHERE started<?",(now()-900,))
if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--once",action="store_true")
    args=parser.parse_args()
    migrate()
    while True:
        reminders()
        email_one()
        worked=sync_one()
        if args.once:
            break
        time.sleep(2 if worked else 20)
