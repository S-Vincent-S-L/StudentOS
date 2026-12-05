from datetime import datetime,timezone
from zoneinfo import ZoneInfo
from dateutil.rrule import DAILY,WEEKLY,MONTHLY,rrule
from fastapi import APIRouter,Depends,Response
from .auth import principal
from .db import connection
router=APIRouter(prefix="/api/calendar")

def next_due(start,frequency,zone):
    local=datetime.fromisoformat(start).astimezone(ZoneInfo(zone))
    nxt=rrule({"daily":DAILY,"weekly":WEEKLY,"monthly":MONTHLY}[frequency],dtstart=local,count=2)[1]
    return nxt.astimezone(timezone.utc).isoformat(timespec="seconds")

def ical_text(value):
    return value.replace("\\","\\\\").replace("\r","").replace("\n","\\n").replace(";","\\;").replace(",","\\,")

def stamp(value):
    return datetime.fromisoformat(value).astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

def fold(line):
    current=""
    result=[]
    for char in line:
        if len((current+char).encode())>75:
            result.append(current);current=" "
        current+=char
    return result+[current]

@router.get("/export.ics")
def export(user=Depends(principal)):
    lines=["BEGIN:VCALENDAR","VERSION:2.0","PRODID:-//StudentOS//Workspace//EN","CALSCALE:GREGORIAN"]
    with connection() as db:
        for r in db.execute("SELECT * FROM calendar WHERE owner=?",(user["id"],)):
            lines+=["BEGIN:VEVENT","UID:"+r["id"]+"@studentos","DTSTAMP:"+datetime.fromtimestamp(r["created"],timezone.utc).strftime("%Y%m%dT%H%M%SZ"),"SUMMARY:"+ical_text(r["title"]),"DTSTART:"+stamp(r["starts"]),"DTEND:"+stamp(r["ends"]),"DESCRIPTION:"+ical_text(r["notes"])]
            if r["recurrence"]!="none":
                lines+=["RRULE:FREQ="+r["recurrence"].upper()]
            lines+=["END:VEVENT"]
    lines+=["END:VCALENDAR"]
    return Response("\r\n".join(part for line in lines for part in fold(line))+"\r\n",media_type="text/calendar",headers={"Content-Disposition":'attachment; filename="studentos.ics"'})
