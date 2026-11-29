from __future__ import annotations
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from app.db import db
from app.services import gate
from app.services.common import rows_to_list

router = APIRouter(tags=["业务写口"])


class WriteIn(BaseModel):
    board_id: int
    payload: str = Field(min_length=1, max_length=200)


@router.get("/写口")
def list_writes(board_id: int | None = None):
    with db() as conn:
        if board_id is None:
            rows = conn.execute("SELECT * FROM write_attempts ORDER BY id DESC LIMIT 80").fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM write_attempts WHERE board_id=? ORDER BY id DESC LIMIT 80",
                (board_id,),
            ).fetchall()
        return rows_to_list(rows)


@router.get("/写口/回执链")
def port_chain(board_id: int | None = None):
    """写口回执事件链旁读：闸令与写回执同链，重放即写口灯。纯读。"""
    with db() as conn:
        if board_id is None:
            rows = conn.execute("SELECT * FROM port_receipts ORDER BY id DESC LIMIT 120").fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM port_receipts WHERE board_id=? ORDER BY id DESC LIMIT 120",
                (board_id,),
            ).fetchall()
        return rows_to_list(rows)


@router.post("/写口/试写")
def try_write(body: WriteIn):
    """试写：闸判定与回执落链同事务。认列认灯只看全局选定臂。"""
    with db(write=True) as conn:
        try:
            r = gate.attempt_write(conn, body.board_id, body.payload)
        except gate.GateNotFound as e:
            raise HTTPException(404, str(e))
        if not r["放行"]:
            raise HTTPException(409, r["可写格"]["依据"])
        return r
