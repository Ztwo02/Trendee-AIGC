import json

from fastapi.testclient import TestClient

from src import web_app
from src.graph import NODES


def events(response):
    for frame in response.text.split("\n\n"):
        if frame.startswith("event: "):
            event, data = frame.splitlines()
            yield event.removeprefix("event: "), json.loads(data.removeprefix("data: "))


def test_http_stream_and_console():
    with TestClient(web_app.app) as client:
        assert client.get("/").status_code == 200
        assert "Content-Security-Policy" in client.get("/").headers
        assert client.get("/static/workbench.js").status_code == 200
        assert "/api/runs" in client.get("/openapi.json").json()["paths"]
        assert len(client.get("/api/config").json()["examples"]) == 4
        response = client.post("/api/runs", json={"scenario": "luma-missing", "use_json_word_count": True})
    assert response.headers["content-type"].startswith("text/event-stream")
    stream = list(events(response))
    assert stream[0] == ("run", {"scenario": "luma-missing", "mock": True})
    assert [payload["node"] for event, payload in stream
            if event == "node" and payload["status"] == "started"] == list(NODES)
    final_event, payload = stream[-1]
    assert final_event == "result" and payload["qa"]["passed"]
    assert "offers" not in json.loads(payload["artifacts"]["meta_and_schema.json"])["json_ld"]["pdp"]
    assert "<h1>" in payload["preview"]["blog"]


def test_api_handling_of_bad_requests_and_missing_model(monkeypatch):
    monkeypatch.setattr(web_app, "live_configured", lambda: False)
    with TestClient(web_app.app) as client:
        assert client.post("/api/runs", json={"scenario": "unknown"}).status_code == 422
        assert client.post("/api/runs", json={"mock": False}).status_code == 409


def test_gallery_only_serves_archived_assets(tmp_path):
    fake_image = tmp_path / "comparison_v1_vs_v2.png"
    fake_image.write_bytes(b"image data")
    (tmp_path / "scratch.png").write_bytes(b"unlisted data")
    (tmp_path / "blog_banner.png").write_bytes(b"banner data")
    (tmp_path / "prompts.json").write_text(json.dumps({"shots": [{
        "output_file": "blog_banner.png", "alt_text": "A white shirt in a rail concourse.",
        "caption": "LUMA illustrated rail commute.",
    }]}), encoding="utf-8")
    with TestClient(web_app.create_app(images_dir=tmp_path)) as client:
        files = client.get("/api/gallery").json()
        assert [item["url"] for item in files] == [
            "/api/gallery/blog_banner.png", "/api/gallery/comparison_v1_vs_v2.png",
        ]
        assert files[0]["alt"] == "A white shirt in a rail concourse."
        assert client.get(files[1]["url"]).content == fake_image.read_bytes()
        assert client.get("/api/gallery/scratch.png").status_code == 404
