"""FastAPI web host for the PC mainline.

Run:
    python pc_host/web/server.py --host 127.0.0.1 --port 8000
    python pc_host/web/server.py --host 0.0.0.0 --port 8000 --no-mqtt

The web layer reuses the same protocol validator, SQLite store, alert engine and
source-event log as the Tkinter host.  It never runs a model.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import io
import json
import os
import secrets
import sys
import threading
import time
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pc_host.app.alerts import AlertEngine  # noqa: E402
from pc_host.app.host import (  # noqa: E402
    HostFrame,
    HostIngestor,
    HostStore,
    configure_source_events,
    get_source_status,
    set_source_status,
)
from pc_host.app.report import build_report  # noqa: E402
from pc_host.app.source_events import SourceEventLog  # noqa: E402

WEB_DIR = Path(__file__).resolve().parent
STATIC_DIR = WEB_DIR / "static"

SESSION_COOKIE = "pc_host_session"
SESSION_TTL_S = 8 * 3600
DEFAULT_USERS = {
    "user": {
        "password": os.environ.get("PC_HOST_USER_PASSWORD", "user123"),
        "name": "现场用户",
        "role": "user",
    },
    "dev": {
        "password": os.environ.get("PC_HOST_DEV_PASSWORD", "dev123"),
        "name": "开发者",
        "role": "developer",
    },
}


def _session_user(request: Request) -> dict | None:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return None
    sessions = getattr(request.app.state, "sessions", {})
    item = sessions.get(token)
    if not item:
        return None
    if item["expires"] < time.time():
        sessions.pop(token, None)
        return None
    return item


def _user_payload(item: dict | None) -> dict:
    if item is None:
        return {"authenticated": False}
    return {
        "authenticated": True,
        "username": item["username"],
        "name": item["name"],
        "role": item["role"],
    }


DEFAULT_CONFIG: dict = {
    "alerts": {
        "no_detection_n": 3,
        "low_confidence_n": 3,
        "low_score": 0.25,
        "stale_after_s": 15,
        "cooldown_s": 30,
    },
    "auto_export_minutes": 0,
}


def load_config(path: Path) -> dict:
    """Load web settings; malformed/missing file falls back to defaults."""
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return cfg
    if not isinstance(raw, dict):
        return cfg
    alerts = raw.get("alerts")
    if isinstance(alerts, dict):
        for key in cfg["alerts"]:
            if key in alerts:
                cfg["alerts"][key] = alerts[key]
    try:
        cfg["auto_export_minutes"] = max(0, int(raw.get("auto_export_minutes", 0)))
    except (TypeError, ValueError):
        pass
    return cfg


def save_config(path: Path, cfg: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _validated_config(payload: dict) -> dict:
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="config must be a JSON object")
    cfg = load_config(Path("__never__"))
    alerts = payload.get("alerts", {})
    if not isinstance(alerts, dict):
        raise HTTPException(status_code=400, detail="alerts must be an object")
    try:
        for key in ("no_detection_n", "low_confidence_n"):
            if key in alerts:
                cfg["alerts"][key] = max(1, min(1000, int(alerts[key])))
        if "low_score" in alerts:
            cfg["alerts"]["low_score"] = min(1.0, max(0.0, float(alerts["low_score"])))
        if "stale_after_s" in alerts:
            cfg["alerts"]["stale_after_s"] = max(1.0, min(3600.0, float(alerts["stale_after_s"])))
        if "cooldown_s" in alerts:
            cfg["alerts"]["cooldown_s"] = max(0.0, min(3600.0, float(alerts["cooldown_s"])))
        cfg["auto_export_minutes"] = max(
            0, min(1440, int(payload.get("auto_export_minutes", cfg["auto_export_minutes"])))
        )
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=f"invalid config: {exc}") from exc
    return cfg


def frame_payload(frame: HostFrame) -> dict:
    msg = frame.message or {}
    model = (msg.get("model") or {}).get("name")
    capture = msg.get("capture") or {}
    return {
        "received_at": frame.received_at,
        "message_id": frame.message_id,
        "valid": frame.valid,
        "status": frame.status,
        "labels": frame.labels,
        "max_score": frame.max_score,
        "inference_ms": frame.inference_ms,
        "total_ms": frame.total_ms,
        "capture_latency_ms": frame.capture_latency_ms,
        "trigger_id": capture.get("trigger_id"),
        "model": model,
        "codes": frame.codes,
        "alerts": frame.alerts,
    }


class ConnectionManager:
    def __init__(self) -> None:
        self.clients: set[WebSocket] = set()
        self.loop: asyncio.AbstractEventLoop | None = None

    def set_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self.loop = loop

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self.clients.add(ws)

    def disconnect(self, ws: WebSocket) -> None:
        self.clients.discard(ws)

    async def broadcast(self, payload: dict) -> None:
        for ws in list(self.clients):
            try:
                await ws.send_json(payload)
            except Exception:
                self.disconnect(ws)

    def broadcast_threadsafe(self, payload: dict) -> None:
        if self.loop is None or not self.clients:
            return
        asyncio.run_coroutine_threadsafe(self.broadcast(payload), self.loop)


def _start_mqtt(app: FastAPI, broker: str, port: int, topic: str) -> None:
    try:
        import paho.mqtt.client as mqtt
    except ImportError:
        set_source_status("mqtt", "ERROR", "paho-mqtt not installed")
        return

    manager: ConnectionManager = app.state.manager
    ingestor: HostIngestor = app.state.ingestor
    store: HostStore = app.state.store

    def on_connect(client, userdata, flags, rc, properties=None):
        set_source_status("mqtt", "CONNECTED", f"{broker}:{port} rc={rc}")
        manager.broadcast_threadsafe({"type": "source", "source": get_source_status()})
        client.subscribe(topic, qos=1)

    def on_disconnect(client, userdata, flags, rc, properties=None):
        set_source_status("mqtt", "DISCONNECTED", f"{broker}:{port} rc={rc}")
        manager.broadcast_threadsafe({"type": "source", "source": get_source_status()})

    def on_message(client, userdata, mqtt_msg):
        frame = ingestor.feed(mqtt_msg.payload)
        manager.broadcast_threadsafe({"type": "frame", "frame": frame_payload(frame)})
        manager.broadcast_threadsafe({"type": "summary", "summary": store.summary()})
        for alert in frame.alerts:
            manager.broadcast_threadsafe({"type": "alert", "alert": alert})

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.reconnect_delay_set(min_delay=1, max_delay=30)
    client.on_connect = on_connect
    client.on_disconnect = on_disconnect
    client.on_message = on_message
    app.state.mqtt_client = client
    set_source_status("mqtt", "CONNECTING", f"{broker}:{port}")
    try:
        client.connect_async(broker, port, 30)
        client.loop_start()
    except Exception as exc:  # keep web UI alive; paho will retry only if loop started
        set_source_status("mqtt", "ERROR", f"{type(exc).__name__}: {exc}")


def create_app(
    *,
    db: str = "pc_host/storage/host.db",
    jsonl: str = "pc_host/storage/host.jsonl",
    alerts: str = "pc_host/storage/alerts.jsonl",
    source_events: str = "pc_host/storage/source_events.jsonl",
    start_mqtt: bool = False,
    broker: str = "127.0.0.1",
    port: int = 1883,
    topic: str = "industrial/k230/+/detection",
    config_path: str = "pc_host/storage/web_config.json",
    auth_required: bool = False,
    users: dict | None = None,
) -> FastAPI:
    config_file = Path(config_path)
    accounts = json.loads(json.dumps(users or DEFAULT_USERS))
    cfg = load_config(config_file)
    store = HostStore(db, jsonl)
    alert_engine = AlertEngine(alerts, **cfg["alerts"])
    events = SourceEventLog(source_events)
    configure_source_events(source_events)
    ingestor = HostIngestor(store, alert_engine)
    manager = ConnectionManager()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        manager.set_loop(asyncio.get_running_loop())
        stop_event = threading.Event()
        app.state.stop_event = stop_event

        def auto_export_loop() -> None:
            last = 0.0
            while not stop_event.wait(5.0):
                minutes = int(app.state.config.get("auto_export_minutes", 0) or 0)
                if minutes <= 0:
                    last = 0.0
                    continue
                now = time.monotonic()
                if last and now - last < minutes * 60:
                    continue
                last = now
                try:
                    out_dir = Path("pc_host/storage/exports")
                    out_dir.mkdir(parents=True, exist_ok=True)
                    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                    store.export_csv(out_dir / f"auto_frames_{stamp}.csv")
                    (out_dir / f"auto_report_{stamp}.md").write_text(
                        build_report(store, alert_engine, events), encoding="utf-8"
                    )
                except Exception:
                    # auto-export must never kill the web server
                    pass

        threading.Thread(target=auto_export_loop, name="web-auto-export", daemon=True).start()
        if start_mqtt:
            _start_mqtt(app, broker, port, topic)
        try:
            yield
        finally:
            stop_event.set()
            client = getattr(app.state, "mqtt_client", None)
            if client is not None:
                try:
                    client.loop_stop()
                    client.disconnect()
                except Exception:
                    pass
            store.close()

    app = FastAPI(title="Industrial Vision PC Host", lifespan=lifespan)
    app.state.store = store
    app.state.alert_engine = alert_engine
    app.state.events = events
    app.state.ingestor = ingestor
    app.state.manager = manager
    app.state.config = cfg
    app.state.config_path = config_file
    app.state.auth_required = bool(auth_required)
    app.state.accounts = accounts
    app.state.sessions = {}

    @app.middleware("http")
    async def auth_middleware(request: Request, call_next):
        if not app.state.auth_required:
            return await call_next(request)
        path = request.url.path
        public = {
            "/login", "/api/login", "/api/health", "/api/me",
            "/static/login.css", "/static/login.html",
        }
        if path in public or path.startswith("/static/login"):
            return await call_next(request)
        item = _session_user(request)
        if item is None:
            if path.startswith("/api/"):
                return JSONResponse({"detail": "未登录"}, status_code=401)
            return RedirectResponse("/login", status_code=302)
        user_api = {"/api/me", "/api/logout", "/api/health", "/api/user/overview"}
        if item.get("role") == "user" and path.startswith("/api/") and path not in user_api:
            return JSONResponse({"detail": "当前模式无权访问该接口"}, status_code=403)
        return await call_next(request)

    @app.get("/login", response_class=HTMLResponse)
    def login_page() -> FileResponse:
        return FileResponse(STATIC_DIR / "login.html")

    @app.post("/api/login")
    def login(payload: dict) -> JSONResponse:
        username = str(payload.get("username", "")).strip()
        password = str(payload.get("password", ""))
        account = accounts.get(username)
        if account is None or not secrets.compare_digest(password, str(account["password"])):
            return JSONResponse({"detail": "账号或密码错误"}, status_code=401)
        token = secrets.token_urlsafe(32)
        app.state.sessions[token] = {
            "username": username,
            "name": account.get("name", username),
            "role": account.get("role", "user"),
            "expires": time.time() + SESSION_TTL_S,
        }
        res = JSONResponse({"ok": True, "role": account.get("role", "user")})
        res.set_cookie(
            SESSION_COOKIE, token, max_age=SESSION_TTL_S,
            httponly=True, samesite="lax",
        )
        return res

    @app.post("/api/logout")
    def logout(request: Request) -> JSONResponse:
        token = request.cookies.get(SESSION_COOKIE)
        if token:
            app.state.sessions.pop(token, None)
        res = JSONResponse({"ok": True})
        res.delete_cookie(SESSION_COOKIE)
        return res

    @app.get("/api/me")
    def me(request: Request) -> dict:
        if not app.state.auth_required:
            return {"authenticated": True, "username": "dev", "name": "开发者",
                    "role": "developer", "auth_required": False}
        item = _session_user(request)
        payload = _user_payload(item)
        payload["auth_required"] = True
        return payload

    @app.get("/api/health")
    def health() -> dict:
        s = store.summary()
        return {
            "ok": True,
            "time": datetime.now().astimezone().isoformat(timespec="seconds"),
            "db": str(store.db_path),
            "source": get_source_status(),
            "total": s["total"],
            "valid": s["valid"],
            "invalid": s["invalid"],
        }

    @app.get("/api/config")
    def get_config() -> dict:
        return app.state.config

    @app.put("/api/config")
    def put_config(payload: dict) -> dict:
        cfg = _validated_config(payload)
        save_config(config_file, cfg)
        app.state.config = cfg
        alert_engine.configure(**cfg["alerts"])
        return cfg

    @app.get("/api/frames")
    def frames(
        limit: int = Query(200, ge=1, le=2000),
        offset: int = Query(0, ge=0),
        status: str | None = None,
        label: str | None = None,
        model: str | None = None,
        min_score: float | None = None,
        since: str | None = None,
        q: str | None = None,
    ) -> dict:
        summary = store.summary(min_score=min_score, since=since, status=status,
                                label=label, model=model, q=q)
        return {
            "items": store.recent(limit=limit, offset=offset, min_score=min_score,
                                  since=since, status=status, label=label,
                                  model=model, q=q),
            "summary": summary,
            "total": summary["total"],
            "offset": offset,
            "limit": limit,
        }

    @app.get("/api/frames/{message_id:path}")
    def frame_detail(message_id: str) -> dict:
        item = store.get(message_id)
        if item is None:
            raise HTTPException(status_code=404, detail="frame not found")
        return {"item": item}

    @app.get("/api/stats/hourly")
    def stats_hourly(hours: int = Query(24, ge=1, le=336)) -> dict:
        return {"hours": hours, "items": store.hourly(hours)}

    @app.get("/api/performance")
    def performance(hours: int = Query(24, ge=1, le=336)) -> dict:
        return store.performance(hours)

    @app.get("/api/stats/hourly.csv")
    def stats_hourly_csv(hours: int = Query(24, ge=1, le=336)) -> Response:
        items = store.hourly(hours)
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["hour", "total", "valid", "ok"])
        for item in items:
            writer.writerow([item["hour"], item["total"], item["valid"], item["ok"]])
        return Response(
            buf.getvalue(),
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="hourly_{hours}h.csv"'
            },
        )

    @app.get("/api/summary")
    def summary(
        status: str | None = None,
        label: str | None = None,
        model: str | None = None,
        min_score: float | None = None,
        since: str | None = None,
        q: str | None = None,
    ) -> dict:
        return store.summary(min_score=min_score, since=since,
                             status=status, label=label, model=model, q=q)

    @app.get("/api/alerts")
    def alerts(limit: int = Query(200, ge=1, le=2000)) -> dict:
        return {"items": alert_engine.recent(limit=limit)}

    @app.get("/api/events")
    def events_api(limit: int = Query(200, ge=1, le=2000)) -> dict:
        return {"items": events.recent(limit=limit)}

    @app.get("/api/report", response_class=Response)
    def report() -> Response:
        return Response(build_report(store, alert_engine, events), media_type="text/markdown")

    @app.get("/api/export.csv")
    def export_csv(
        status: str | None = None,
        label: str | None = None,
        model: str | None = None,
        min_score: float | None = None,
        since: str | None = None,
        q: str | None = None,
    ) -> Response:
        rows = store.recent(limit=1_000_000, min_score=min_score, since=since,
                            status=status, label=label, model=model, q=q)
        buf = io.StringIO()
        if rows:
            writer = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)
        return Response(
            buf.getvalue(),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": "attachment; filename=host_frames.csv"},
        )

    @app.get("/api/user/overview")
    def user_overview() -> dict:
        """Sanitised, operator-facing overview (no message ids / raw JSON)."""
        s = store.summary()
        items = store.recent(limit=12)
        status = s.get("status", {}) or {}
        ok = int(status.get("ok", 0))
        valid = int(s.get("valid", 0))
        defect_rate = (ok / valid * 100.0) if valid else 0.0
        recent = []
        for f in items[:8]:
            recent.append({
                "time": f.get("received_at"),
                "status": f.get("status"),
                "labels": f.get("labels"),
                "score": f.get("max_score"),
            })
        last = recent[0] if recent else None
        return {
            "total": s.get("total", 0),
            "valid": valid,
            "ok": ok,
            "no_detection": int(status.get("no_detection", 0)),
            "defect_rate": round(defect_rate, 2),
            "labels": s.get("labels", {}),
            "last": last,
            "recent": recent,
            "source": get_source_status(),
            "alerts": len(alert_engine.recent(limit=200)),
            "time": datetime.now().astimezone().isoformat(timespec="seconds"),
        }

    @app.websocket("/ws")
    async def ws_endpoint(ws: WebSocket) -> None:
        if app.state.auth_required:
            token = ws.cookies.get(SESSION_COOKIE)
            item = app.state.sessions.get(token) if token else None
            if not item or item["expires"] < time.time():
                await ws.close(code=1008)
                return
        await manager.connect(ws)
        try:
            await ws.send_json({"type": "summary", "summary": store.summary()})
            while True:
                try:
                    await asyncio.wait_for(ws.receive_text(), timeout=30.0)
                except asyncio.TimeoutError:
                    await ws.send_json({"type": "ping",
                                        "time": datetime.now().isoformat(timespec="seconds")})
        except WebSocketDisconnect:
            pass
        finally:
            manager.disconnect(ws)

    @app.get("/", response_class=HTMLResponse)
    def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
    return app


app = create_app(start_mqtt=False)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Industrial Vision web host")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--broker", default="127.0.0.1")
    p.add_argument("--mqtt-port", type=int, default=1883)
    p.add_argument("--topic", default="industrial/k230/+/detection")
    p.add_argument("--db", default="pc_host/storage/host.db")
    p.add_argument("--jsonl", default="pc_host/storage/host.jsonl")
    p.add_argument("--alerts", default="pc_host/storage/alerts.jsonl")
    p.add_argument("--source-events", default="pc_host/storage/source_events.jsonl")
    p.add_argument("--config", default="pc_host/storage/web_config.json")
    p.add_argument("--no-mqtt", action="store_true")
    p.add_argument("--auth", action="store_true", help="require login (user/dev roles)")
    args = p.parse_args(argv)

    import uvicorn

    web = create_app(
        db=args.db, jsonl=args.jsonl, alerts=args.alerts,
        source_events=args.source_events, start_mqtt=not args.no_mqtt,
        broker=args.broker, port=args.mqtt_port, topic=args.topic,
        config_path=args.config, auth_required=args.auth,
    )
    uvicorn.run(web, host=args.host, port=args.port, log_level="info")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())