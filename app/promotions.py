import base64
import os
import re
from datetime import datetime
from urllib.parse import urlencode, urlsplit

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import Field, field_validator

from .auth import Input, deliver, limited, principal
from .db import connection

router = APIRouter(prefix="/api/promotions", tags=["promotions"])


class PromotionRequest(Input):
    title: str = Field(min_length=3, max_length=120)
    details: str = Field(min_length=10, max_length=3000)
    starts: str = Field(min_length=1, max_length=80)
    location: str = Field(default="", max_length=180)
    url: str = Field(default="", max_length=2048)

    @field_validator("title", "details", "starts", "location", "url")
    @classmethod
    def trim_text(cls, value):
        value = value.strip()
        if "\x00" in value:
            raise ValueError("Remove unsupported characters.")
        return value

    @field_validator("starts")
    @classmethod
    def valid_start(cls, value):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                raise ValueError
        except ValueError as exc:
            raise ValueError("Choose a date and time for the event.") from exc
        return parsed.isoformat(timespec="minutes")

    @field_validator("url")
    @classmethod
    def safe_link(cls, value):
        if value:
            parsed = urlsplit(value)
            if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or any(ord(c) < 33 for c in value) or "\\" in value:
                raise ValueError("Use a valid HTTPS information link.")
        return value


def payment_details():
    upi_id = os.getenv("PROMOTION_UPI_ID", "").strip()
    if not re.fullmatch(r"[A-Za-z0-9._-]{2,128}@[A-Za-z0-9.-]{2,64}", upi_id):
        return {"configured": False}
    payee = os.getenv("PROMOTION_PAYEE", "").strip()[:80]
    params = {"pa": upi_id, "cu": "INR"}
    if payee:
        params["pn"] = payee
    return {"configured": True, "upi_id": upi_id, "payee": payee, "uri": "upi://pay?" + urlencode(params)}


@router.get("/payment")
def promotion_payment(user=Depends(principal)):
    details = payment_details()
    return {key: details[key] for key in ("configured", "upi_id", "payee") if key in details}


@router.get("/qr.svg")
def promotion_qr(user=Depends(principal)):
    details = payment_details()
    if not details["configured"]:
        raise HTTPException(404, "The institution’s UPI payment details are not configured yet.")
    import segno
    qr = segno.make(details["uri"], error="M")
    svg = qr.svg_data_uri(scale=6, border=3, dark="#16392f", light="#ffffff")
    document = base64.b64decode(svg.split(",", 1)[1]).decode("utf-8")
    document = re.sub(r"^<\?xml[^>]*>\s*", "", document)
    return Response(document, media_type="image/svg+xml", headers={"Cache-Control": "private, no-store"})


@router.post("/requests", status_code=202)
def submit_promotion(data: PromotionRequest, user=Depends(principal)):
    limited("promotion:" + user["id"], 5)
    with connection() as db:
        admins = db.execute(
            """SELECT u.email FROM memberships m JOIN users u ON u.id=m.user_id
               WHERE m.institution_id=? AND m.role='admin' AND u.verified=1 ORDER BY u.email""",
            (user["institution_id"],),
        ).fetchall()
    if not admins:
        raise HTTPException(503, "No verified institution administrator is available to receive applications.")
    body = (
        "A student applied to promote an event. Please reply to discuss the promotion and agree on the price.\n\n"
        f"Institution: {user['institution']}\n"
        f"Applicant: {user['name']} <{user['email']}>\n"
        f"Event: {data.title}\n"
        f"Date and time: {data.starts}\n"
        f"Location: {data.location or 'Not provided'}\n"
        f"Information link: {data.url or 'Not provided'}\n\n"
        f"Details:\n{data.details}\n\n"
        "After the price is agreed by email, the applicant can pay that amount using the UPI QR on the Announcements page. "
        "StudentOS does not process or verify payments."
    )
    sent = 0
    for admin in admins:
        try:
            deliver(admin["email"], "", "Event promotion application", body)
            sent += 1
        except HTTPException:
            continue
    if not sent:
        raise HTTPException(503, "The application email could not be delivered. Please try again later.")
    message = "Your application was emailed to the institution administrators. They will contact you to agree on the price by email."
    if sent < len(admins):
        message += " Some administrator email notifications could not be delivered."
    return {"message": message}
