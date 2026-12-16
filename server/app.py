"""FinTrace server: REST for the dashboard + /ws voice call.

    python -m server            # http://127.0.0.1:8000

Keys in .env: GEMINI_API_KEY, ELEVENLABS_API_KEY, DEMO_PASSWORD, SESSION_SECRET.
API contract: API.md.
"""

from __future__ import annotations

import asyncio
import json
import logging
import sys
from contextlib import asynccontextmanager
from copy import copy

from fastapi import FastAPI, File, Form, Request, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from voice_ai import BrowserTransport, VoiceSession
from voice_ai.audio.vad_engines import get_silero_session
from voice_ai.defaults import PROJECT_ROOT, MissingKeyError, load_keys
from server import auth
from server.config import DEMO_USER
from server.tools import SYSTEM_PROMPT, Dost, greeting, outgoing_greeting

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
for noisy in ("httpx", "websockets", "openai"):
    logging.getLogger(noisy).setLevel(logging.WARNING)
logger = logging.getLogger("server")

DIST = PROJECT_ROOT / "frontend" / "dist"


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        load_keys()
    except MissingKeyError as exc:
        logger.error(str(exc))
        sys.exit(1)
    get_silero_session()
    if auth.DEMO_PASSWORD:
        for uid, _ in PERSONAS:
            await asyncio.to_thread(Dost.for_user, uid)
    yield


app = FastAPI(title="FinTrace", lifespan=lifespan)


def _session(request) -> auth.Session | None:
    return auth.verify(request.cookies.get(auth.COOKIE))


def _dost(session: auth.Session) -> Dost:
    return Dost.for_user(session.user_id, demo=session.demo)


def _deny():
    return JSONResponse({"error": "not signed in"}, status_code=401)


def _profile(user: dict, *, demo: bool) -> dict:
    return {"id": user["id"], "name": user["name"], "guest": True} if demo else user


def _session_response(request: Request, user: dict, *, demo: bool = False) -> JSONResponse:
    resp = JSONResponse({"user": _profile(user, demo=demo)})
    resp.set_cookie(auth.COOKIE, auth.sign(auth.Session(user["id"], demo=demo)), httponly=True, samesite="lax",
                    secure=request.url.scheme == "https", max_age=auth.MAX_AGE)
    return resp


@app.post("/api/guest")
async def guest_login(request: Request):
    user = auth.user_by_id(DEMO_USER)
    if not user:
        return JSONResponse({"error": "The demo persona is unavailable."}, status_code=503)
    await asyncio.to_thread(Dost.for_user, DEMO_USER, demo=True)
    return _session_response(request, user, demo=True)


@app.post("/api/login")
async def login(request: Request):
    body = await request.json()
    user = auth.check(body.get("email", ""), body.get("password", ""))
    if not user:
        return JSONResponse({"error": "Wrong email or password"}, status_code=401)
    await asyncio.to_thread(Dost.for_user, user["id"])
    return _session_response(request, user)


@app.post("/api/logout")
async def logout():
    resp = JSONResponse({})
    resp.delete_cookie(auth.COOKIE)
    return resp


@app.get("/api/me")
async def me(request: Request):
    session = _session(request)
    user = auth.user_by_id(session.user_id) if session else None
    return {"user": _profile(user, demo=session.demo)} if user else _deny()


# Demo personas: real users from the dataset, each showing a different case.
PERSONAS = [
    ("1749913629362473", "Overdue bills, 7 cards"),
    ("1747824302191779", "Stressed, overdue EMIs"),
    ("1748108541385190", "Many subscriptions"),
    ("1750426955233987", "Healthy saver"),
    ("1750577443897920", "SIP investor, Jio double charge"),
    ("1750389254784005", "Near-zero balance"),
    ("1750471929369018", "Many credit checks"),
]


@app.get("/api/demo-users")
async def demo_users(request: Request):
    session = _session(request)
    if not session:
        return _deny()
    out = []
    for uid, tag in PERSONAS:
        u = auth.user_by_id(uid)
        if u:
            out.append({**_profile(u, demo=session.demo), "tag": tag})
    return {"users": out}


@app.post("/api/switch-user")
async def switch_user(request: Request):
    session = _session(request)
    if not session:
        return _deny()
    uid = (await request.json()).get("user_id", "")
    allowed = {p[0] for p in PERSONAS}
    if session.demo:
        allowed.add(DEMO_USER)
    user = auth.user_by_id(uid) if isinstance(uid, str) and uid in allowed else None
    if not user:
        return JSONResponse({"error": "not a demo persona"}, status_code=400)
    await asyncio.to_thread(Dost.for_user, uid, demo=session.demo)
    return _session_response(request, user, demo=session.demo)


@app.get("/api/dashboard")
async def dashboard(request: Request):
    session = _session(request)
    if not session:
        return _deny()
    d = await asyncio.to_thread(_dost, session)
    return {"as_of": d.L.as_of.isoformat(), "health": d.health(), "insights": d.insights()[:3],
            "dues": d.upcoming_dues(), "balances": d.balances(), "reminders": d.reminders()}


@app.get("/api/insights")
async def all_insights(request: Request):
    session = _session(request)
    return {"insights": _dost(session).insights()} if session else _deny()


@app.get("/api/forecast")
async def forecast_route(request: Request):
    session = _session(request)
    if not session:
        return _deny()
    from server import patterns
    return patterns.forecast(_dost(session).L)


@app.get("/api/cashflow")
async def cashflow_route(request: Request):
    session = _session(request)
    if not session:
        return _deny()
    from server import patterns
    return patterns.cashflow(_dost(session).L)


@app.get("/api/income-months")
async def income_months_route(request: Request):
    session = _session(request)
    if not session:
        return _deny()
    from server import patterns
    return {"months": patterns.income_by_month(_dost(session).L)}


@app.get("/api/coach")
async def coach_route(request: Request):
    session = _session(request)
    if not session:
        return _deny()
    from server import recommend
    d = _dost(session)
    return recommend.score_coach(d.L, d.P)


@app.get("/api/disputes")
async def disputes_route(request: Request):
    session = _session(request)
    if not session:
        return _deny()
    from server import recommend
    d = _dost(session)
    return {"disputes": [recommend.dispute_draft(d.L, x) for x in d.P["duplicates"][:5]]}


@app.get("/api/documents")
async def documents_list(request: Request):
    session = _session(request)
    if not session:
        return _deny()
    if session.demo:
        return {"documents": []}
    from server import documents
    docs = documents.list_docs(session.user_id)
    return {"documents": [{k: v for k, v in d.items() if k != "facts"} | {"facts": [{"label": f["label"], "value": f["value"]} for f in d["facts"]]} for d in docs]}


@app.post("/api/documents")
async def documents_upload(request: Request, file: UploadFile = File(...), password: str = Form("")):
    session = _session(request)
    if not session:
        return _deny()
    if session.demo:
        return JSONResponse({"error": "Sign in with an account to upload documents."}, status_code=403)
    from server import documents
    d = _dost(session)
    data = await file.read()
    try:
        result = await asyncio.to_thread(documents.ingest, d, data, file.filename or "document", password or None)
    except documents.DocError as exc:
        return JSONResponse({"error": exc.code, "message": exc.message}, status_code=422)
    if d.notify:
        await d.notify({"type": "doc_ingested", "doc": result["doc"], "changes": result["changes"]})
    if d.speak:
        kind = documents.DOC_LABEL.get(result["doc"]["doc_type"], "document")
        cr = getattr(d.L, "credit_report", None)
        line = f"मैंने आपकी {kind} पढ़ ली।"
        if cr and result["doc"]["doc_type"] == "cibil_report":
            line += f" आपका {cr['bureau']} स्कोर {cr['score']:.0f} है, आपकी अपलोड की गई रिपोर्ट के मुताबिक।"
        line += f" आपकी मनी हेल्थ अब {result['health_after']} है, पहले {result['health_before']} थी।"
        asyncio.create_task(d.speak(line))
    return result


@app.get("/api/sources")
async def sources(request: Request, ids: str = ""):
    session = _session(request)
    if not session:
        return _deny()
    return {"sources": _dost(session).sources([i for i in ids.split(",") if i])}


@app.get("/api/graph")
async def graph(request: Request):
    session = _session(request)
    if not session:
        return _deny()
    ids = request.query_params.get("focus", "")
    g = _dost(session).graph
    return g.focus([i for i in ids.split(",") if i]) if ids else g.overview()


@app.get("/api/reminders")
async def reminders(request: Request):
    session = _session(request)
    return {"reminders": _dost(session).reminders()} if session else _deny()


@app.post("/api/check-deadlines")
async def check_deadlines(request: Request):
    session = _session(request)
    if not session:
        return _deny()
    sim = request.query_params.get("simulate_balance")
    return _dost(session).deadline_check(float(sim) if sim else None)


@app.websocket("/ws")
async def call(websocket: WebSocket) -> None:
    viewer = _session(websocket)
    await websocket.accept()
    if not viewer:
        await websocket.send_text(json.dumps({"type": "error", "message": "not signed in"}))
        await websocket.close()
        return
    d = _dost(viewer)

    if viewer.demo:
        d = copy(d)  # Keep the guest call's notification callbacks private to its socket.

    async def notify(payload):
        await websocket.send_text(json.dumps(payload, default=str))
    d.notify = notify

    first = greeting(d)
    if websocket.query_params.get("mode") == "outgoing":
        sim = websocket.query_params.get("simulate_balance")
        check = d.deadline_check(float(sim) if sim else None)
        if check.get("fire"):
            first = outgoing_greeting(d, check)
            await notify({"type": "evidence", "source_ids": check["due"]["source_ids"] + check["balance"]["source_ids"],
                          "text_key": "deadline"})
    prompt = SYSTEM_PROMPT.format(as_of=d.L.as_of.isoformat(), name=d.L.name)
    if viewer.demo:
        prompt += "\nThis is a guest demo. Describe the financial records as a static test dataset. Guests cannot save reminders."
    session = VoiceSession(BrowserTransport(websocket), system_prompt=prompt, greeting=first, tools=d.tools())
    await session.start()
    d.speak = session.say
    await notify({"type": "insights", "insights": d.insights()[:3]})
    try:
        while True:
            message = await websocket.receive()
            if message.get("type") == "websocket.disconnect":
                break
            if message.get("bytes"):
                await session.feed_pcm(message["bytes"])
            elif message.get("text"):
                try:
                    data = json.loads(message["text"])
                except json.JSONDecodeError:
                    continue
                if data.get("type") == "user_text":
                    await session.submit_text(data.get("text", ""))
                elif data.get("type") == "interrupt":
                    await session.interrupt()
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        d.notify = None
        d.speak = None
        await session.close(reason="browser_closed")


if (DIST / "index.html").is_file():
    app.mount("/", StaticFiles(directory=DIST, html=True), name="app")
else:
    @app.get("/")
    async def index() -> PlainTextResponse:
        return PlainTextResponse(
            "Build the React frontend with `npm ci` and `npm run build` in `frontend/`, then restart the server.",
            status_code=503,
        )
