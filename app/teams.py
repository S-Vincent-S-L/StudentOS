import os
from html.parser import HTMLParser
from urllib.parse import quote,urlsplit
from datetime import datetime

class TextOnly(HTMLParser):
    def __init__(self):
        super().__init__();self.parts=[]
    def handle_data(self,data):
        self.parts.append(data)

def enabled_for(user):
    return all(os.getenv(k) for k in ("TEAMS_TENANT","TEAMS_TEAM","TEAMS_CHANNEL","TEAMS_INSTITUTION")) and user["institution_id"]==os.getenv("TEAMS_INSTITUTION")

def channel_page(cursor,token,get):
    base="https://graph.microsoft.com/v1.0/teams/"+quote(os.environ["TEAMS_TEAM"],safe="")+"/channels/"+quote(os.environ["TEAMS_CHANNEL"],safe="")+"/messages?$top=25"
    url=cursor.get("url",base)
    if urlsplit(url).netloc!="graph.microsoft.com" or urlsplit(url).scheme!="https":
        raise ValueError("Invalid channel checkpoint.")
    response=get(url,token)
    seen=cursor.get("last","")
    high=cursor.get("high","")
    entries=[]
    for m in response["value"]:
        timestamp=m.get("lastModifiedDateTime") or m["createdDateTime"]
        if timestamp<=seen or m.get("deletedDateTime"):
            continue
        high=max(high,timestamp)
        parser=TextOnly();parser.feed((m.get("body") or {}).get("content",""))
        body=" ".join(parser.parts).strip()
        sender=((m.get("from") or {}).get("user") or {}).get("displayName","")
        link=m.get("webUrl","")
        entries.append(dict(external_id=m["id"],title=m.get("subject") or body[:130] or "Channel update",body=body[:48000],sender=sender,url=link if link.startswith("https://") else "",unread=1,created=int(datetime.fromisoformat(m["createdDateTime"].replace("Z","+00:00")).timestamp())))
    next_page=response.get("@odata.nextLink")
    # Import all pages initially. Later poll the first page and continue while it contains changes.
    if next_page and (not seen or entries):
        return entries,{"url":next_page,"last":seen,"high":high},True
    return entries,{"last":max(seen,high)},False
