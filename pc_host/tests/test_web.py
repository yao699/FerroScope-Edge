"""Web host API tests (no MQTT, no browser)."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from urllib.parse import quote

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pc_host.web.server import create_app  # noqa: E402

SAMPLE = ROOT / "pc_host/samples/k230_v4_scratch_v4/t13_20250101_081702_1022887_v1.json"


def _app(tmp_path: Path):
    return create_app(
        db=str(tmp_path / "host.db"),
        jsonl=str(tmp_path / "host.jsonl"),
        alerts=str(tmp_path / "alerts.jsonl"),
        source_events=str(tmp_path / "source_events.jsonl"),
        config_path=str(tmp_path / "web_config.json"),
        start_mqtt=False,
    )


def test_web_api_and_static(tmp_path: Path) -> None:
    app = _app(tmp_path)
    with TestClient(app) as client:
        frame = app.state.ingestor.feed(SAMPLE.read_text(encoding="utf-8"))
        assert frame.valid
        r = client.get("/api/frames?status=ok&label=crack")
        assert r.status_code == 200
        data = r.json()
        assert len(data["items"]) == 1
        assert data["summary"]["valid"] == 1
        assert data["items"][0]["inference_ms"] == 19.0

        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["total"] == 1

        summary = client.get("/api/summary")
        assert summary.status_code == 200
        assert summary.json()["labels"]["crack"] == 1

        csv_resp = client.get("/api/export.csv")
        assert csv_resp.status_code == 200
        assert "received_at" in csv_resp.text

        report = client.get("/api/report")
        assert report.status_code == 200
        assert "PC 上位机" in report.text

        # second frame with a different message_id: paging + search still work
        second = json.loads(SAMPLE.read_text(encoding="utf-8"))
        second["message_id"] = "k230-lp4-01:20250101_000002:1"
        app.state.ingestor.feed(json.dumps(second))
        page0 = client.get("/api/frames?limit=1&offset=0").json()
        page1 = client.get("/api/frames?limit=1&offset=1").json()
        assert page0["total"] == 2
        assert len(page0["items"]) == 1
        assert len(page1["items"]) == 1
        assert client.get("/api/frames?q=crack").json()["total"] == 2
        assert client.get("/api/frames?q=no-such-token").json()["total"] == 0
        detail = client.get("/api/frames/" + quote(page0["items"][0]["message_id"], safe=""))
        assert detail.status_code == 200
        assert detail.json()["item"]["message"]["message_id"] == page0["items"][0]["message_id"]

        perf = client.get("/api/performance?hours=24")
        assert perf.status_code == 200
        assert perf.json()["frames"] == 2

        hourly = client.get("/api/stats/hourly?hours=24").json()
        assert hourly["hours"] == 24
        assert sum(x["total"] for x in hourly["items"]) == 2

        hourly_csv = client.get("/api/stats/hourly.csv?hours=24")
        assert hourly_csv.status_code == 200
        assert "text/csv" in hourly_csv.headers["content-type"]
        assert hourly_csv.text.startswith("hour,total,valid,ok")

        cfg = client.get("/api/config").json()
        assert cfg["alerts"]["no_detection_n"] == 3
        cfg["alerts"]["no_detection_n"] = 2
        cfg["alerts"]["low_score"] = 0.3
        cfg["auto_export_minutes"] = 0
        put = client.put("/api/config", json=cfg)
        assert put.status_code == 200
        assert put.json()["alerts"]["no_detection_n"] == 2
        assert client.get("/api/config").json()["alerts"]["low_score"] == 0.3

        page = client.get("/")
        assert page.status_code == 200
        assert "alert-badge" in page.text
        assert "演示模式" in page.text

        assert client.get("/").status_code == 200
        assert client.get("/static/app.js").status_code == 200


def test_websocket_initial_summary(tmp_path: Path) -> None:
    app = _app(tmp_path)
    with TestClient(app) as client:
        app.state.ingestor.feed(SAMPLE.read_text(encoding="utf-8"))
        with client.websocket_connect("/ws") as ws:
            msg = ws.receive_json()
            assert msg["type"] == "summary"
            assert msg["summary"]["valid"] == 1
def test_auth_roles_and_user_overview(tmp_path: Path) -> None:
    app = create_app(
        db=str(tmp_path / "auth.db"),
        jsonl=str(tmp_path / "auth.jsonl"),
        alerts=str(tmp_path / "auth_alerts.jsonl"),
        source_events=str(tmp_path / "auth_events.jsonl"),
        config_path=str(tmp_path / "auth_config.json"),
        start_mqtt=False,
        auth_required=True,
    )
    with TestClient(app) as client:
        assert client.get("/", follow_redirects=False).status_code == 302
        assert client.get("/api/frames").status_code == 401

        bad = client.post("/api/login", json={"username": "user", "password": "wrong"})
        assert bad.status_code == 401

        login = client.post("/api/login", json={"username": "user", "password": "user123"})
        assert login.status_code == 200
        assert login.json()["role"] == "user"
        assert client.get("/api/me").json()["role"] == "user"
        assert client.get("/api/frames").status_code == 403
        overview = client.get("/api/user/overview")
        assert overview.status_code == 200
        assert "recent" in overview.json()
        assert client.get("/api/export.csv").status_code == 403

        client.post("/api/logout")
        assert client.get("/api/me").json()["authenticated"] is False

        dev = client.post("/api/login", json={"username": "dev", "password": "dev123"})
        assert dev.status_code == 200
        assert dev.json()["role"] == "developer"
        assert client.get("/api/frames").status_code == 200
