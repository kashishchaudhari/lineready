import pytest
from clickhouse_connect.driver.exceptions import OperationalError
from fastapi.testclient import TestClient

from lineready import api, pipeline


@pytest.fixture(scope="module")
def web(db):
    pipeline.run_once(db)
    api.db = db
    with TestClient(api.app, raise_server_exceptions=False) as c:
        yield c


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    api._fresh.clear()
    monkeypatch.setattr(api, "slow_pace", api.Pace(1000))
    monkeypatch.setattr(api, "ask_pace", api.Pace(1000))


def test_health_sites_and_safety_headers(web):
    r = web.get("/api/sites")
    assert web.get("/healthz").json() == {"ok": True} and [s["id"] for s in r.json()] == ["oak", "river"]
    assert r.headers["x-frame-options"] == "DENY" and "default-src 'self'" in r.headers["content-security-policy"]
    assert "costs" not in r.json()[0]


@pytest.mark.parametrize("s,n,carts", [("oak", 16, 2), ("river", 9, 1)])
def test_floor(web, s, n, carts):
    f = web.get(f"/api/floor?site={s}").json()
    assert len(f["risks"]) == n and len(f["carts"]) == carts and f["age_min"] < 5
    assert f["risks"] == sorted(f["risks"], key=lambda r: (-r["risk"], r["minutes_left"]))


def test_replay_of_a_finished_shift(web):
    past = [x for x in web.get("/api/shifts?site=oak").json()["past"]]
    r = web.get(f"/api/replay?site=oak&shift={past[1]}").json()
    assert len(r["frames"]) == 97 and r["frames"][0]["units"] == 0 and r["frames"][-1]["units"] > 80


@pytest.mark.parametrize("url", ["/api/floor?site=nope", "/api/replay?site=oak&shift=2020-01-01A", "/api/replay?site=oak&shift=';DROP TABLE events", "/api/howto/..%2F..%2Fetc", "/api/nope"])
def test_unknown_things_are_404(web, url):
    assert web.get(url).status_code == 404


@pytest.mark.skipif(not api.DIST.is_dir(), reason="web page not built")
@pytest.mark.parametrize("url", ["/..%2F..%2Fbackend%2Fpyproject.toml", "/%2e%2e/%2e%2e/backend/pyproject.toml", "/assets/..%2F..%2F..%2Fbackend%2Fpyproject.toml", "/%2Fetc%2Fpasswd"])
def test_nobody_can_read_server_files(web, url):
    r = web.get(url)
    assert "ruff" not in r.text and "root:" not in r.text and (r.status_code == 404 or "<title>LineReady</title>" in r.text)


def test_whatif(web):
    r = web.post("/api/whatif", json={"site": "river", "carts": 2, "boxes": 1}).json()
    assert r["verdict"] == "better" and r["idea"]["stop_min"] < r["now"]["stop_min"]


@pytest.mark.parametrize("body", [{"site": "oak", "carts": 99}, {"site": "oak", "carts": 0}, {"site": "oak", "carts": 2, "speed": 1}, {"site": "oak", "carts": "x"}, {"site": "oak", "carts": 2, "evil": 1}])
def test_whatif_refuses_silly_values(web, body):
    assert web.post("/api/whatif", json=body).status_code == 422


def test_check_finds_the_planted_mistakes_and_the_fix_helps(web):
    csv = web.get("/api/template.csv?site=oak&broken=true").text
    r = web.post("/api/check", json={"csv": csv, "takt": 4, "carts": 2}).json()
    assert {p["kind"] for p in r["problems"]} >= {"asks_too_late", "no_station", "bad_number", "store_runs_dry", "twice"}
    assert not r["can_run"] and r["before"] is None and r["after"]["stop_min"] >= 0
    again = web.post("/api/check", json={"csv": r["fixed_csv"], "takt": 4, "carts": r["carts"]}).json()
    assert again["problems"] == [] and again["before"]["units"] > 90


def test_check_refuses_junk_kindly(web):
    r = web.post("/api/check", json={"csv": "hello", "takt": 4, "carts": 2})
    assert r.status_code == 422 and "Missing columns" in r.json()["detail"]
    assert web.post("/api/check", json={"csv": "x" * 250_000, "takt": 4, "carts": 2}).status_code == 413


def test_score_and_ask_and_howto(web):
    s = web.get("/api/score").json()
    assert s["test"]["ours"]["shifts"] >= 200 and s["health"]["sites"] and s["shifts"] and s["ai"] is False
    r = web.post("/api/ask", json={"site": "oak", "text": "What should I do if a cart is broken?"}).json()
    assert r["by"] == "rules" and r["docs"][0]["id"] == "03-broken-cart" and web.get("/api/howto/03-broken-cart").json()["text"]
    assert web.post("/api/ask", json={"site": "oak", "text": "x" * 201}).status_code == 422
    assert web.post("/api/ask", json={"site": "oak", "text": "why?", "about": "x", "earlier": ["What runs out first?"]}).status_code == 200
    for bad in ({"earlier": ["a"] * 4}, {"earlier": ["x" * 201]}, {"about": "x" * 41}, {"answers": ["made up"]}):
        assert web.post("/api/ask", json={"site": "oak", "text": "why?", **bad}).status_code == 422


def test_rate_limit(web, monkeypatch):
    monkeypatch.setattr(api, "ask_pace", api.Pace(3))
    codes = [web.post("/api/ask", json={"site": "oak", "text": "hi"}).status_code for _ in range(5)]
    assert codes == [200, 200, 200, 429, 429]


def test_database_trouble_is_a_calm_503(web, monkeypatch):
    def down(*a, **k):
        raise OperationalError("Code: 210 secret-host:8123 refused")

    monkeypatch.setattr(api.db, "rows", down)
    for url in ("/api/floor?site=oak", "/healthz", "/api/score"):
        r = web.get(url)
        assert r.status_code == 503 and "secret-host" not in r.text


def test_many_people_share_one_floor(web, monkeypatch):
    calls = []
    real = api.now_floor
    monkeypatch.setattr(api, "now_floor", lambda s: calls.append(1) or real(s))
    assert [web.get("/api/floor?site=oak").status_code for _ in range(6)] == [200] * 6 and len(calls) == 1


def test_inside_errors_are_not_shown_to_people(web, monkeypatch):
    monkeypatch.setattr(api, "now_floor", lambda s: 1 / 0)
    r = web.get("/api/floor?site=oak")
    assert r.status_code == 500 and "division" not in r.text
