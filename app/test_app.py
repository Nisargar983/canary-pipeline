from app import app


def test_home():
    assert app.test_client().get("/").status_code == 200


def test_health():
    assert app.test_client().get("/health").get_json() == {"status": "ok"}


def test_metrics():
    client = app.test_client()
    client.get("/")
    assert b"http_requests_total" in client.get("/metrics").data
