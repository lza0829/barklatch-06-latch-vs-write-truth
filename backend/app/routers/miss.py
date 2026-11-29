from __future__ import annotations
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.db import db
from app.services import gate
from app.services.common import emit, now_iso, row_to_dict, rows_to_list

router = APIRouter(tags=["漏喂台账"])


class CloseIn(BaseModel):
    ledger_id: int
    note: str = "已补"


@router.get("/漏喂")
def list_miss(board_id: int | None = None):
    with db() as conn:
        if board_id is None:
            rows = conn.execute("SELECT * FROM miss_ledgers ORDER BY id DESC LIMIT 80").fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM miss_ledgers WHERE board_id=? ORDER BY id DESC LIMIT 80",
                (board_id,),
            ).fetchall()
        return rows_to_list(rows)


@router.get("/漏喂/旁读")
def miss_side_read():
    """漏喂旁读：每板待补数与可写格同屏，与板卡册/写口/对读屏同一闸。纯读。"""
    with db() as conn:
        verdicts = gate.gate_boards(conn)
        open_counts = {
            r["board_id"]: r["c"]
            for r in conn.execute(
                "SELECT board_id, COUNT(*) AS c FROM miss_ledgers WHERE status='待补' GROUP BY board_id"
            ).fetchall()
        }
        return [
            {"板": v["板"], "板名": v["板名"], "待补": open_counts.get(v["板"], 0), "可写格": v}
            for v in verdicts
        ]


@router.post("/漏喂/关闭")
def close_miss(body: CloseIn):
    with db(write=True) as conn:
        row = conn.execute("SELECT * FROM miss_ledgers WHERE id=?", (body.ledger_id,)).fetchone()
        if not row:
            raise HTTPException(404, "台账不存在")
        if row["status"] != "待补":
            raise HTTPException(409, "台账已关闭")
        now = now_iso()
        conn.execute(
            "UPDATE miss_ledgers SET status='已补', closed_at=?, detail=? WHERE id=?",
            (now, f"{row['detail']} | {body.note}", body.ledger_id),
        )
        emit(conn, "漏喂关闭", f"台账#{body.ledger_id}", str(body.ledger_id))
        return row_to_dict(conn.execute("SELECT * FROM miss_ledgers WHERE id=?", (body.ledger_id,)).fetchone())
