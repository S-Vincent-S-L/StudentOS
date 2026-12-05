from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from .auth import origin, router as auth
from .db import ROOT, migrate

@asynccontextmanager
async def lifespan(app):
    from .config import validate
    validate()
    migrate()
    yield

app=FastAPI(title="StudentOS",version="0.1.0",lifespan=lifespan,docs_url=None,redoc_url=None)
@app.middleware("http")
async def boundary(request:Request,call_next):
    if request.method not in ("GET","HEAD","OPTIONS") and request.headers.get("origin")!=origin():
        return JSONResponse({"detail":"Request origin denied."},status_code=403)
    size=request.headers.get("content-length","0")
    limit=5242880 if request.url.path.endswith("/attachments") else 131072
    if request.method in ("POST","PATCH","PUT") and ("transfer-encoding" in request.headers or not size.isdigit() or int(size)>limit):
        return JSONResponse({"detail":"Request too large."},status_code=413)
    response=await call_next(request)
    response.headers.update({"X-Content-Type-Options":"nosniff","Referrer-Policy":"no-referrer","Cache-Control":"no-store","Content-Security-Policy":"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"})
    return response

from fastapi.exceptions import RequestValidationError
@app.exception_handler(RequestValidationError)
async def invalid_input(request,exc):
    return JSONResponse({"detail":[{"loc":list(x["loc"]),"msg":x["msg"]} for x in exc.errors()]},status_code=422)

@app.get("/health")
def health():
    from .db import connection
    with connection() as db:
        db.execute("SELECT 1").fetchone()
    return {"status":"ok"}

app.include_router(auth)
from .workspace import router as workspace
app.include_router(workspace)
from .providers import router as providers
from .notifications import router as notifications
app.include_router(providers)
app.include_router(notifications)
from .admin import router as admin
app.include_router(admin)
from .attachments import router as attachments
app.include_router(attachments)
from .ai import router as ai
app.include_router(ai)
from .schedule import router as schedule
app.include_router(schedule)
from .extras import router as extras
app.include_router(extras)
from .privacy import router as privacy
app.include_router(privacy)
from .promotions import router as promotions
app.include_router(promotions)
app.mount("/",StaticFiles(directory=ROOT/"web",html=True))
