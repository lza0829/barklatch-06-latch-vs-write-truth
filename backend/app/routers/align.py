from __future__ import annotations
from fastapi import APIRouter, HTTPException
from app.db import db
from app.services import gate
from app.services.common import row_to_dict, rows_to_list

router = APIRouter(tags=["对读屏"])


@router.get("/对读")
def align_snapshot():
    """对读屏：闩态列、写口灯、可写格、复位窗、漏喂同屏互证。纯读。"""
    with db() as conn:
        boards = rows_to_list(conn.execute("SELECT * FROM boards ORDER BY id").fetchall())
        verdicts = {v["板"]: v for v in gate.gate_boards(conn)}
        for b in boards:
            b["可写格"] = verdicts[b["id"]]
        open_windows = rows_to_list(
            conn.execute("SELECT * FROM reset_windows WHERE status='开窗' ORDER BY id").fetchall()
        )
        open_miss = rows_to_list(
            conn.execute("SELECT * FROM miss_ledgers WHERE status='待补' ORDER BY id").fetchall()
        )
        recent_feeds = rows_to_list(
            conn.execute("SELECT * FROM feed_ticks ORDER BY id DESC LIMIT 12").fetchall()
        )
        recent_writes = rows_to_list(
            conn.execute("SELECT * FROM write_attempts ORDER BY id DESC LIMIT 12").fetchall()
        )
        recent_chain = rows_to_list(
            conn.execute("SELECT * FROM port_receipts ORDER BY id DESC LIMIT 12").fetchall()
        )
        return {
            "臂": gate.get_arm(conn),
            "板卡投影": boards,
            "开窗投影": open_windows,
            "待补漏喂": open_miss,
            "近节拍": recent_feeds,
            "近写口": recent_writes,
            "近回执链": recent_chain,
        }


@router.get("/对读/板/{board_id}")
def align_board(board_id: int):
    with db() as conn:
        board = row_to_dict(conn.execute("SELECT * FROM boards WHERE id=?", (board_id,)).fetchone())
        if not board:
            raise HTTPException(404, "板不存在")
        win = row_to_dict(
            conn.execute(
                "SELECT * FROM reset_windows WHERE board_id=? ORDER BY id DESC LIMIT 1",
                (board_id,),
            ).fetchone()
        )
        miss = row_to_dict(
            conn.execute(
                "SELECT * FROM miss_ledgers WHERE board_id=? ORDER BY id DESC LIMIT 1",
                (board_id,),
            ).fetchone()
        )
        last_feed = row_to_dict(
            conn.execute(
                "SELECT * FROM feed_ticks WHERE board_id=? ORDER BY id DESC LIMIT 1",
                (board_id,),
            ).fetchone()
        )
        chain = rows_to_list(
            conn.execute(
                "SELECT * FROM port_receipts WHERE board_id=? ORDER BY id DESC LIMIT 12",
                (board_id,),
            ).fetchall()
        )
        return {
            "板": board,
            "可写格": gate.gate_verdict(conn, board_id),
            "最近复位窗": win,
            "最近漏喂": miss,
            "最近节拍": last_feed,
            "回执链": chain,
        }
