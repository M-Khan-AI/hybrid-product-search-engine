from fastapi import FastAPI
from fastapi.testclient import TestClient

from rate_limit import RateLimitMiddleware

def make_client(limit=3):
    app = FastAPI()
    app.add_middleware(RateLimitMiddleware, max_requests=limit, window_seconds=60)

    @app.get("/search")
    def search(q: str = ""):
        return {"results": []}

    @app.get("/health")
    def health():
        return {"ok": True}

    return TestClient(app)


def test_blocks_after_limit():
    c = make_client(3)
    assert [c.get("/search?q=a").status_code for _ in range(3)] == [200, 200, 200]
    r = c.get("/search?q=a")
    assert r.status_code == 429
    assert int(r.headers["Retry-After"]) >= 1


def test_other_paths_not_limited():
    c = make_client(1)
    for _ in range(5):
        assert c.get("/health").status_code == 200


def test_preflight_not_counted():
    c = make_client(1)
    for _ in range(5):
        c.options("/search")
    assert c.get("/search?q=a").status_code == 200