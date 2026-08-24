from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_rejects_unsupported_format():
    response = client.post(
        "/transcriptions",
        files={"file": ("test.txt", b"not audio", "text/plain")},
    )

    assert response.status_code == 400
