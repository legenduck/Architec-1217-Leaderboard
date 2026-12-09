"""리더보드 서버의 동작: 올리기, 더 좋은 기록만 남기기, 순서, 내 줄 표시, 저장."""

from fastapi.testclient import TestClient

from scoring import score
from server import create_app


def client(tmp_path, ip="10.0.0.1"):
    return TestClient(create_app(tmp_path / "leaderboard.json"), client=(ip, 50000))


def entry(name, passed, cost, seconds=100.0):
    return {"name": name, "passed": passed, "total": 336, "cost_usd": cost, "elapsed_seconds": seconds}


def test_score_rewards_passing_and_charges_cost():
    assert score(336, 336, 0) == 100
    assert score(325, 336, 0.086) > score(332, 336, 0.406) > score(244, 336, 0.015)


def test_upload_and_order(tmp_path):
    site = client(tmp_path)
    site.post("/api/entries", json=entry("가", 244, 0.015))
    site.post("/api/entries", json=entry("나", 325, 0.086))
    rows = site.get("/api/leaderboard", params={"name": "가"}).json()["entries"]
    assert [(row["rank"], row["name"]) for row in rows] == [(1, "나"), (2, "가")]
    assert [row["mine"] for row in rows] == [False, True]
    assert "ip" not in rows[0]


def test_second_upload_keeps_the_better_one(tmp_path):
    site = client(tmp_path)
    site.post("/api/entries", json=entry("가", 300, 0.05))
    worse = site.post("/api/entries", json=entry("가", 250, 0.05)).json()
    assert worse["saved"] is False and worse["entries"][0]["passed"] == 300
    better = site.post("/api/entries", json=entry("가", 320, 0.05)).json()
    assert better["saved"] is True and [row["passed"] for row in better["entries"]] == [320]


def test_same_name_from_another_pc_is_another_person(tmp_path):
    client(tmp_path, "10.0.0.1").post("/api/entries", json=entry("가", 300, 0.05))
    rows = client(tmp_path, "10.0.0.2").post("/api/entries", json=entry("가", 310, 0.05)).json()["entries"]
    assert [(row["passed"], row["mine"]) for row in rows] == [(310, True), (300, False)]


def test_records_survive_a_restart(tmp_path):
    client(tmp_path).post("/api/entries", json=entry(" 가  나 ", 300, 0.05))
    rows = client(tmp_path).get("/api/leaderboard").json()["entries"]
    assert [row["name"] for row in rows] == ["가 나"]


def test_bad_values_are_refused(tmp_path):
    site = client(tmp_path)
    assert site.post("/api/entries", json=entry("", 300, 0.05)).status_code == 400
    assert site.post("/api/entries", json=entry("가" * 21, 300, 0.05)).status_code == 400
    assert site.post("/api/entries", json=entry("가", 400, 0.05)).status_code == 400
    assert site.post("/api/entries", json=entry("가", 300, -1)).status_code == 400
    assert site.post("/api/entries", json={"name": "가"}).json() == {"detail": "보낸 값이 올바르지 않습니다."}
    assert site.get("/api/leaderboard").json()["entries"] == []


def test_page_and_info(tmp_path):
    site = client(tmp_path)
    assert "리더보드" in site.get("/").text
    assert site.get("/api/info").json()["port"] == 8000
