from __future__ import annotations
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.db import db
from app.services import fixtures, gate

router = APIRouter(tags=["可写闸"])


class ArmIn(BaseModel):
    臂: str


class FixtureIn(BaseModel):
    夹具: str = "全部"
    臂: str = "双臂"


@router.get("/闸口")
def gate_overview():
    """闸口态势：当前臂、两臂口径、全板可写格。四路读此同一闸。"""
    with db() as conn:
        return {
            "臂": gate.get_arm(conn),
            "两臂口径": gate.ARM_SPEC,
            "闸口": gate.gate_boards(conn),
        }


@router.get("/闸口/{board_id}")
def gate_board(board_id: int):
    """单板可写格：按选定臂当场复算，写口试写前可先来对读。纯读。"""
    with db() as conn:
        try:
            return gate.gate_verdict(conn, board_id)
        except gate.GateNotFound as e:
            raise HTTPException(404, str(e))


@router.post("/闸口/换臂")
def switch_arm(body: ArmIn):
    """换臂：全局只贯彻一种，换臂留事件可核。"""
    with db(write=True) as conn:
        try:
            return gate.set_arm(conn, body.臂)
        except gate.GateConflict as e:
            raise HTTPException(409, str(e))


@router.get("/夹具")
def fixture_catalog():
    return {
        "夹具": [{"名": k, "说明": v} for k, v in fixtures.FIXTURES.items()],
        "臂": list(gate.ARMS),
    }


@router.post("/夹具/跑")
def run_fixtures(body: FixtureIn):
    """跑夹具：单夹具单臂，或全部夹具×双臂的矩阵。夹具自带刮板，跑完清场还原臂。"""
    try:
        if body.夹具 == "全部":
            return fixtures.run_matrix()
        arm = "双臂对照" if body.夹具 == "列已扳灯写成冲突" else body.臂
        return fixtures.run_fixture(body.夹具, arm)
    except gate.GateNotFound as e:
        raise HTTPException(404, str(e))
    except gate.GateConflict as e:
        raise HTTPException(409, str(e))
