"""可写闸测试：夹具矩阵全过 + 关键口径 API 级复验。"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.db import db
from app.main import app
from app.services import fixtures, gate


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_fixture_matrix_all_pass():
    """七夹具：六夹具×双臂 + 冲突对照，全绿。"""
    matrix = fixtures.run_matrix()
    failed = [
        (c["夹具"], c["臂"], [s for s in c["步骤"] if s["结果"] == "挂"])
        for c in matrix["结果"]
        if not c["通过"]
    ]
    assert matrix["通过"], f"夹具有挂：{failed}"


def test_conflict_diverges_by_arm():
    """同一「列已扳、灯写成」：列臂拒写、灯臂放行，结论相反。"""
    r = fixtures.run_fixture("列已扳灯写成冲突", "双臂对照")
    assert r["通过"], r["步骤"]
    notes = [s["细节"] for s in r["步骤"] if s["结果"] == "痕"]
    assert any("拒写" in n for n in notes) and any("写成" in n for n in notes)


def test_api_write_follows_selected_arm(client):
    """API 级：手改列已扳后，列臂 409、灯臂放行；四路可写格一致。"""
    bid = client.post("/api/板卡", json={"name": "闸测板", "timeout_sec": 8}).json()["id"]
    try:
        client.post("/api/闩/手改列", json={"board_id": bid, "目标": "已扳闩", "理由": "测试"})

        client.post("/api/闸口/换臂", json={"臂": "列臂"})
        r = client.post("/api/写口/试写", json={"board_id": bid, "payload": "a=1"})
        assert r.status_code == 409
        v = client.get(f"/api/闸口/{bid}").json()
        assert v["可写"] is False and v["列灯缺口"] is True

        client.post("/api/闸口/换臂", json={"臂": "灯臂"})
        r = client.post("/api/写口/试写", json={"board_id": bid, "payload": "a=1"})
        assert r.status_code == 200
        assert r.json()["回执"]["result"] == "写成"

        # 四路同一闸结论
        gate_v = client.get(f"/api/闸口/{bid}").json()["可写"]
        boards_v = next(b for b in client.get("/api/板卡").json() if b["id"] == bid)["可写格"]["可写"]
        align_v = client.get(f"/api/对读/板/{bid}").json()["可写格"]["可写"]
        miss_v = next(m for m in client.get("/api/漏喂/旁读").json() if m["板"] == bid)["可写格"]["可写"]
        assert gate_v == boards_v == align_v == miss_v is True
    finally:
        client.post("/api/闸口/换臂", json={"臂": "列臂"})
        with db() as conn:
            fixtures._cleanup_board(conn, bid)


def test_receipt_chain_is_append_only_and_light_replays(client):
    """回执链只追加；扳闩同事务推关闸，恢复同事务推开闸，灯随链重放。"""
    bid = client.post("/api/板卡", json={"name": "链测板", "timeout_sec": 8}).json()["id"]
    try:
        client.post(f"/api/闩/扳闩", json={"board_id": bid, "reason": "测"})
        v = client.get(f"/api/闸口/{bid}").json()
        assert v["灯"] == "关闸" and v["列"] == "已扳闩" and v["列灯缺口"] is False
        client.post(f"/api/闩/恢复", json={"board_id": bid, "reason": "测"})
        v = client.get(f"/api/闸口/{bid}").json()
        assert v["灯"] == "开闸" and v["列灯缺口"] is False
        chain = client.get(f"/api/写口/回执链?board_id={bid}").json()
        kinds = [r["kind"] for r in reversed(chain)]
        assert kinds == ["开闸", "关闸", "开闸"]
    finally:
        with db() as conn:
            fixtures._cleanup_board(conn, bid)


def test_arm_setting_rejects_unknown(client):
    r = client.post("/api/板规", json={"key": "gate_arm", "value": "第三臂"})
    assert r.status_code == 409
