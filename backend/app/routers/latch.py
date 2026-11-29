from __future__ import annotations
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.db import db
from app.services import gate
from app.services.common import row_to_dict, rows_to_list

router = APIRouter(tags=["复位闩"])


class TripIn(BaseModel):
    board_id: int
    reason: str = "超时未喂"


class ManualIn(BaseModel):
    board_id: int
    目标: str
    理由: str = "人工旁路改列"


@router.get("/闩事件")
def list_latch_events(board_id: int | None = None):
    with db() as conn:
        if board_id is None:
            rows = conn.execute("SELECT * FROM latch_events ORDER BY id DESC LIMIT 80").fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM latch_events WHERE board_id=? ORDER BY id DESC LIMIT 80",
                (board_id,),
            ).fetchall()
        return rows_to_list(rows)


@router.post("/闩/扳闩")
def trip_latch(body: TripIn):
    """扳闩：闩态列改写与写口关闸回执同事务，半截即整体回滚。"""
    with db(write=True) as conn:
        try:
            return gate.trip(conn, body.board_id, body.reason)
        except gate.GateNotFound as e:
            raise HTTPException(404, str(e))
        except gate.GateConflict as e:
            raise HTTPException(409, str(e))


@router.post("/闩/恢复")
def recover_latch(body: TripIn):
    """恢复：开闩与写口开闸回执同事务。"""
    with db(write=True) as conn:
        try:
            return gate.recover(conn, body.board_id, body.reason)
        except gate.GateNotFound as e:
            raise HTTPException(404, str(e))
        except gate.GateConflict as e:
            raise HTTPException(409, str(e))


@router.post("/闩/手改列")
def manual_column(body: ManualIn):
    """手改列：只改写闩态列、不推写口的旁路。专造列灯缺口，留事件可核。"""
    with db(write=True) as conn:
        try:
            return gate.manual_column(conn, body.board_id, body.目标, body.理由)
        except gate.GateNotFound as e:
            raise HTTPException(404, str(e))
        except gate.GateConflict as e:
            raise HTTPException(409, str(e))
