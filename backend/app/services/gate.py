"""可写闸：全库唯一一处可写判定。

两臂口径（全局只贯彻一种，见板规 gate_arm）：
- 列臂：以板卡册闩态列物化为准。列已扳则写口必须整笔拒写，即使灯仍亮写成；
  对读可写格跟列，旁读不得偷改已刷列。
- 灯臂：以写口回执事件链重放为准。回执已写成则本笔可写成立，即使列仍开闩
  或已扳未跟上；对读可写格跟回执链，列可滞后但须挂列灯缺口且可核。

纪律：闩态改写与写口推进（关闸/开闸回执）同事务；试写判定与回执落链同事务；
读侧可写结论一律由本模块当场复算，四路（板卡册/业务写口/对读屏/漏喂旁读）同一闸。
"""
from __future__ import annotations

from app.services.common import emit, now_iso, row_to_dict, rows_to_list

ARM_COLUMN = "列臂"
ARM_RECEIPT = "灯臂"
ARMS = (ARM_COLUMN, ARM_RECEIPT)

ARM_SPEC = {
    ARM_COLUMN: {
        "认": "板卡册闩态列物化",
        "口径": "列已扳则写口必须整笔拒写，即使灯仍亮写成；对读可写格跟列，旁读不得偷改已刷列。",
    },
    ARM_RECEIPT: {
        "认": "写口回执事件链重放",
        "口径": "回执已写成则本笔可写成立，即使列仍开闩或已扳未跟上；对读可写格跟回执链，列可滞后但须挂列灯缺口且可核。",
    },
}


class GateNotFound(Exception):
    pass


class GateConflict(Exception):
    pass


def _setting(conn, key: str, default: str) -> str:
    row = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return row["value"] if row else default


def get_arm(conn) -> str:
    arm = _setting(conn, "gate_arm", ARM_COLUMN)
    return arm if arm in ARMS else ARM_COLUMN


def set_arm(conn, arm: str) -> dict:
    if arm not in ARMS:
        raise GateConflict(f"未知臂：{arm}，只认 {list(ARMS)}")
    prev = get_arm(conn)
    conn.execute(
        "INSERT INTO settings(key, value) VALUES ('gate_arm', ?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (arm,),
    )
    if prev != arm:
        emit(conn, "换臂", f"可写闸 {prev} → {arm}（全局只贯彻一种）")
    return {"臂": arm, "前任": prev}


def replay_port(conn, board_id: int) -> dict:
    """重放写口回执事件链，折出写口灯。

    关闸/开闸是闸令，拨动闸态；写成/拒写是写回执，只作末笔见证，不动闸态。
    """
    rows = conn.execute(
        "SELECT * FROM port_receipts WHERE board_id=? ORDER BY id", (board_id,)
    ).fetchall()
    state = "开闸"
    last_cmd = None
    last_write = None
    for r in rows:
        if r["kind"] in ("关闸", "开闸"):
            state = r["kind"]
            last_cmd = r
        elif r["kind"] in ("写成", "拒写"):
            last_write = r
    return {
        "闸态": state,
        "链长": len(rows),
        "末闸令": row_to_dict(last_cmd) if last_cmd else None,
        "末回执": row_to_dict(last_write) if last_write else None,
    }


def _open_forbid_window(conn, board_id: int):
    return conn.execute(
        "SELECT * FROM reset_windows WHERE board_id=? AND status='开窗' AND forbid_write=1 "
        "ORDER BY id DESC LIMIT 1",
        (board_id,),
    ).fetchone()


def gate_verdict(conn, board_id: int) -> dict:
    """唯一闸口：按选定臂当场复算可写格。纯读，绝不落笔。"""
    b = conn.execute("SELECT * FROM boards WHERE id=?", (board_id,)).fetchone()
    if not b:
        raise GateNotFound("板不存在")
    arm = get_arm(conn)
    port = replay_port(conn, board_id)
    win = _open_forbid_window(conn, board_id)
    column_open = b["latch_state"] == "开闩"
    chain_open = port["闸态"] == "开闸"
    gap = column_open != chain_open
    if gap:
        gap_note = (
            "列已扳而链未收闸（已扳未跟上）" if not column_open else "链已关闸而列仍开闩（列滞后）"
        )
    else:
        gap_note = ""
    if arm == ARM_COLUMN:
        writable = column_open and not win
        basis = f"列臂：认闩态列={b['latch_state']}"
        if win:
            basis += "，复位窗禁写"
        basis += " → " + ("放行" if writable else "整笔拒写")
    else:
        writable = chain_open
        basis = f"灯臂：认回执链重放={port['闸态']}（链长{port['链长']}）→ " + (
            "放行" if writable else "整笔拒写"
        )
    return {
        "板": board_id,
        "板名": b["name"],
        "臂": arm,
        "列": b["latch_state"],
        "窗禁写": bool(win),
        "灯": port["闸态"],
        "链长": port["链长"],
        "末闸令": port["末闸令"],
        "末回执": port["末回执"],
        "列灯缺口": gap,
        "缺口说明": gap_note,
        "可写": writable,
        "结论": "可写" if writable else "拒写",
        "依据": basis,
    }


def gate_boards(conn) -> list[dict]:
    ids = [r["id"] for r in conn.execute("SELECT id FROM boards ORDER BY id").fetchall()]
    return [gate_verdict(conn, i) for i in ids]


def _push_port(conn, board_id: int, kind: str, detail: str, ref: str | None = None):
    return conn.execute(
        "INSERT INTO port_receipts(board_id, kind, at, detail, ref) VALUES (?,?,?,?,?)",
        (board_id, kind, now_iso(), detail, ref),
    )


def trip(conn, board_id: int, reason: str) -> dict:
    """扳闩：改闩态列与推写口关闸回执同事务，半截即整体回滚。"""
    b = conn.execute("SELECT * FROM boards WHERE id=?", (board_id,)).fetchone()
    if not b:
        raise GateNotFound("板不存在")
    if b["latch_state"] == "已扳闩":
        raise GateConflict("已经扳闩")
    now = now_iso()
    gen = b["feed_generation"]
    conn.execute("UPDATE boards SET latch_state='已扳闩' WHERE id=?", (board_id,))
    cur = conn.execute(
        "INSERT INTO latch_events(board_id, action, generation, at, detail) VALUES (?,?,?,?,?)",
        (board_id, "扳闩", gen, now, reason),
    )
    from datetime import datetime, timedelta, timezone

    win_sec = int(_setting(conn, "reset_window_sec", "20"))
    closes = (datetime.now(timezone.utc) + timedelta(seconds=win_sec)).replace(microsecond=0).isoformat()
    conn.execute(
        "INSERT INTO reset_windows(board_id, status, opened_at, closes_at, forbid_write) VALUES (?,?,?,?,1)",
        (board_id, "开窗", now, closes),
    )
    if _setting(conn, "miss_auto_open", "1") == "1":
        conn.execute(
            "INSERT INTO miss_ledgers(board_id, status, opened_at, detail) VALUES (?,?,?,?)",
            (board_id, "待补", now, f"扳闩触发漏喂缺口：{reason}"),
        )
    _push_port(conn, board_id, "关闸", f"扳闩联动：{reason}", str(cur.lastrowid))
    emit(conn, "扳闩", f"板#{board_id} {reason}，同事务推写口关闸，开复位窗{win_sec}s", str(cur.lastrowid))
    return gate_verdict(conn, board_id)


def recover(conn, board_id: int, reason: str) -> dict:
    """恢复：开闩与推写口开闸回执同事务。"""
    b = conn.execute("SELECT * FROM boards WHERE id=?", (board_id,)).fetchone()
    if not b:
        raise GateNotFound("板不存在")
    if b["latch_state"] != "已扳闩":
        raise GateConflict("当前未扳闩")
    now = now_iso()
    new_gen = b["feed_generation"] + 1
    conn.execute(
        "UPDATE boards SET latch_state='开闩', feed_generation=?, last_feed_at=? WHERE id=?",
        (new_gen, now, board_id),
    )
    conn.execute(
        "UPDATE reset_windows SET status='关窗', closes_at=? WHERE board_id=? AND status='开窗'",
        (now, board_id),
    )
    cur = conn.execute(
        "INSERT INTO latch_events(board_id, action, generation, at, detail) VALUES (?,?,?,?,?)",
        (board_id, "恢复", new_gen, now, reason or "人工恢复"),
    )
    _push_port(conn, board_id, "开闸", f"恢复联动：{reason or '人工恢复'}", str(cur.lastrowid))
    emit(conn, "恢复", f"板#{board_id} 世代→{new_gen}，同事务推写口开闸", str(cur.lastrowid))
    return gate_verdict(conn, board_id)


def manual_column(conn, board_id: int, target: str, reason: str) -> dict:
    """手改列：只改写闩态列，不推写口。旁路，专门制造列灯缺口；留事件可核。"""
    if target not in ("开闩", "已扳闩"):
        raise GateConflict("目标闩态只认 开闩/已扳闩")
    b = conn.execute("SELECT * FROM boards WHERE id=?", (board_id,)).fetchone()
    if not b:
        raise GateNotFound("板不存在")
    if b["latch_state"] == target:
        raise GateConflict(f"列已是{target}")
    conn.execute("UPDATE boards SET latch_state=? WHERE id=?", (target, board_id))
    emit(conn, "手改列", f"板#{board_id} 闩态列→{target}（旁路不推写口）：{reason}", str(board_id))
    return gate_verdict(conn, board_id)


def attempt_write(conn, board_id: int, payload: str) -> dict:
    """试写：闸判定与回执落链同事务。拒写也落回执，链上可核。"""
    verdict = gate_verdict(conn, board_id)
    now = now_iso()
    result = "写成" if verdict["可写"] else "拒写"
    cur = conn.execute(
        "INSERT INTO write_attempts(board_id, payload, result, at, note) VALUES (?,?,?,?,?)",
        (board_id, payload, result, now, verdict["依据"]),
    )
    _push_port(conn, board_id, result, f"载荷[{payload}] {verdict['依据']}", str(cur.lastrowid))
    emit(conn, "业务写" if verdict["可写"] else "拒写", f"板#{board_id} {result}：{verdict['依据']}", str(cur.lastrowid))
    attempt = row_to_dict(conn.execute("SELECT * FROM write_attempts WHERE id=?", (cur.lastrowid,)).fetchone())
    return {"回执": attempt, "可写格": verdict, "放行": verdict["可写"]}
