"""API tests. Run: python -m pytest"""
import base64
import io
import json
import os
import tempfile
from pathlib import Path

import pytest
from PIL import Image

os.environ["OCULA_DB_PATH"] = str(Path(tempfile.mkdtemp()) / "test.db")
os.environ["OCULA_ADMIN_PASSWORD"] = "test-only-password"
os.environ["OCULA_STORE_UPLOAD_DETAILS"] = "0"

from fastapi.testclient import TestClient  # noqa: E402

from app import db, server  # noqa: E402

SAMPLES = Path(__file__).resolve().parent.parent / "assets" / "samples"


@pytest.fixture
def client():
    server.request_times.clear()
    server.login_failures.clear()
    return TestClient(server.app)


def login(client):
    res = client.post("/api/admin/login", json={"username": "admin", "password": "test-only-password"})
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['token']}"}


@pytest.mark.parametrize("name, expected", [
    ("cataract_sample.jpg", "Cataract"),
    ("conjunctivitis_sample.jpg", "Conjunctivitis"),
    ("eyelid_sample.jpeg", "Eyelid"),
    ("normal_sample.jpg", "Normal"),
    ("uveitis_sample.jpg", "Uveitis"),
])
def test_samples_are_classified(client, name, expected):
    body = client.post(f"/api/detect?sample_name={name}").json()
    assert body["detected_class"] == expected
    assert body["confidence"] > 98


def test_upload_is_screened_without_keeping_its_name(client):
    files = {"file": ("jane-doe.jpg", (SAMPLES / "uveitis_sample.jpg").read_bytes(), "image/jpeg")}
    body = client.post("/api/detect", files=files).json()
    assert body["detected_class"] == "Uveitis"
    scan = client.get("/api/admin/scans", headers=login(client)).json()["scans"][0]
    assert scan["id"] == body["scan_id"]
    assert scan["filename"] == "Uploaded image" and scan["thumbnail"] == ""


def test_base64_upload(client):
    image = base64.b64encode((SAMPLES / "uveitis_sample.jpg").read_bytes()).decode()
    body = client.post("/api/detect", json={"image": f"data:image/jpeg;base64,{image}"}).json()
    assert body["detected_class"] == "Uveitis"


def test_blank_image_is_rejected(client):
    buf = io.BytesIO()
    Image.new("RGB", (200, 200), "white").save(buf, "PNG")
    body = client.post("/api/detect", files={"file": ("a.png", buf.getvalue(), "image/png")}).json()
    assert body["diagnosis_status"] == "non_ocular"


def test_bad_uploads(client):
    assert client.post("/api/detect", files={"file": ("a.jpg", b"not an image", "image/jpeg")}).status_code == 400
    assert client.post("/api/detect", json={"image": "%%%"}).status_code == 400
    assert client.post("/api/detect", json=[1]).status_code == 400
    assert client.post("/api/detect").status_code == 400
    assert client.post("/api/detect?sample_name=../../app/db.py").status_code == 404


def test_oversized_bodies_are_rejected(client, monkeypatch):
    monkeypatch.setattr(server, "MAX_BODY_BYTES", 1000)
    assert client.post("/api/detect", files={"file": ("a.jpg", b"x" * 2000, "image/jpeg")}).status_code == 413
    chunks = (b"x" * 500 for _ in range(5))  # no Content-Length
    assert client.post("/api/detect", content=chunks,
                       headers={"Content-Type": "application/json"}).status_code == 413


def test_too_many_pixels(client, monkeypatch):
    monkeypatch.setattr(server, "MAX_IMAGE_PIXELS", 100)
    files = {"file": ("a.jpg", (SAMPLES / "uveitis_sample.jpg").read_bytes(), "image/jpeg")}
    assert client.post("/api/detect", files=files).status_code == 413


def test_rate_limit(client, monkeypatch):
    monkeypatch.setattr(server, "REQUESTS_PER_MINUTE", 2)
    codes = [client.post("/api/detect").status_code for _ in range(3)]
    assert codes == [400, 400, 429]


def test_pdf_report(client):
    image = base64.b64encode((SAMPLES / "uveitis_sample.jpg").read_bytes()).decode()
    res = client.post("/api/download_pdf", json={
        "scan_id": 1, "disease": "Uveitis", "confidence": 99.0, "image_b64": image,
        "summary": "<img src='file:///nope.png'/> <b>unclosed", "recommendations": ["a & b <i>"],
    })
    assert res.status_code == 200 and res.content.startswith(b"%PDF")
    assert client.post("/api/download_pdf", json={"scan_id": "x"}).status_code == 400


def test_admin_requires_login(client):
    for headers in ({}, {"Authorization": "Bearer x"}, {"Authorization": "Bearer 9999999999.aa.bb"},
                    {"Authorization": "Bearer é.é".encode("latin-1")}):
        assert client.get("/api/admin/stats", headers=headers).status_code == 401
    assert client.delete("/api/admin/scans/1").status_code == 401


def test_admin_session_and_logout(client):
    headers = login(client)
    assert client.get("/api/admin/stats", headers=headers).status_code == 200
    client.post("/api/admin/logout", headers=headers)
    assert client.get("/api/admin/stats", headers=headers).status_code == 401


def test_expired_session_is_rejected(client):
    payload = "1.abc"
    token = f"{payload}.{server.sign_session(payload)}"
    assert client.get("/api/admin/stats", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_login_lockout(client):
    codes = [client.post("/api/admin/login", json={"username": "admin", "password": "no"}).status_code
             for _ in range(6)]
    assert codes == [401] * 5 + [429]


def test_page_and_headers(client):
    res = client.get("/", headers={"Origin": "https://example.com"})
    assert res.status_code == 200
    assert "frame-ancestors 'none'" in res.headers["content-security-policy"]
    assert "access-control-allow-origin" not in res.headers


def test_public_site_does_not_mention_admin(client):
    for path in ("/", "/static/common.js", "/openapi.json"):
        res = client.get(path)
        assert res.status_code == 200 and "admin" not in res.text.lower(), path


def test_admin_page_is_hidden_until_a_password_is_set(client, monkeypatch):
    res = client.get("/admin")
    assert res.status_code == 200 and "noindex" in res.headers["x-robots-tag"]
    monkeypatch.setattr(server, "get_password_hash", lambda username: None)
    assert client.get("/admin").status_code == 404
    assert client.post("/api/admin/login", json={"username": "admin", "password": ""}).status_code == 404


def test_statistics_search_and_delete(client):
    headers = login(client)
    before = client.get("/api/admin/stats", headers=headers).json()["data"]
    scan_id = client.post("/api/detect?sample_name=eyelid_sample.jpeg").json()["scan_id"]
    after = client.get("/api/admin/stats", headers=headers).json()["data"]
    assert after["total_scans"] == before["total_scans"] + 1
    assert after["today_scans"] == before["today_scans"] + 1
    assert after["disease_counts"]["Eyelid Disorders"] == before["disease_counts"]["Eyelid Disorders"] + 1
    assert after["avg_confidence"] > 90
    found = client.get("/api/admin/scans?q=eyelid_sample", headers=headers).json()["scans"]
    assert found[0]["id"] == scan_id
    assert client.delete(f"/api/admin/scans/{scan_id}", headers=headers).status_code == 200
    assert client.delete(f"/api/admin/scans/{scan_id}", headers=headers).status_code == 404


def test_hosted_database(client, monkeypatch):
    """The gateway receives the caller's Vercel token and the same SQL as the local database."""
    tokens = []

    def fake_gateway(request, timeout):
        assert request.full_url == "https://history.example/query"
        tokens.append(request.get_header("Authorization"))
        statements = [(s["sql"], s["params"]) for s in json.loads(request.data)["statements"]]
        return io.BytesIO(json.dumps({"results": db.run_local(statements)}).encode())

    monkeypatch.setattr(db, "HISTORY_URL", "https://history.example")
    monkeypatch.setattr(db.urllib.request, "urlopen", fake_gateway)
    vercel = {"x-vercel-oidc-token": "signed-by-vercel"}
    scan_id = client.post("/api/detect?sample_name=normal_sample.jpg", headers=vercel).json()["scan_id"]
    headers = {**login(client), **vercel}
    newest = client.get("/api/admin/scans", headers=headers).json()["scans"][0]
    assert newest["id"] == scan_id and newest["timestamp"].endswith("Z")
    assert client.get("/api/admin/stats", headers=headers).json()["data"]["today_scans"] > 0
    assert set(tokens) == {"Bearer signed-by-vercel"}


def test_screening_works_when_the_database_is_down(client, monkeypatch):
    def broken(*statements):
        raise OSError("database is down")

    monkeypatch.setattr(db, "run", broken)
    body = client.post("/api/detect?sample_name=normal_sample.jpg").json()
    assert body["detected_class"] == "Normal" and body["scan_id"] is None
