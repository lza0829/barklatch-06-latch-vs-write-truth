"""可写闸夹具矩阵：七个夹具，按选定臂复跑，冲突夹具双臂对照。

夹具只管可写闸判定。每个夹具自带刮板（夹具专用板），步骤断言逐条留痕，
跑完清场并还原臂。并发改列与半截脏可写都在此进夹具；列已扳灯写成冲突
夹具在同一形态下复现拒写（列臂）与放行（灯臂）的分叉。
"""
from __future__ import annotations

import threading

from app.db import db
from app.services import gate
from app.services.common import emit, now_iso

FIXTURES = {
    "手改闩再推写": "手改闩态列（旁路不推写口）再推写口：列臂整笔拒写，灯臂放行写成；四路同一闸结论。",
    "写后再改列": "先写成再手改列：早先写成回执不被回翻；第二笔按臂分叉。",
    "双人同改": "扳闩与试写并发、双人同扳并发：不许出现半截脏可写，结局必为某一串行序。",
    "半截脏可写回滚": "闩态改写与写口推进同事务：半截故障整体回滚，可写格不脏。",
    "写成回退失败列是否回": "写成后补偿回退失败：列不回、链不改，写成回执是既成事实。",
    "旁读改写后灯是否被偷改": "全部读路径刷一遍：灯不被偷改，已刷列不被偷改，旁读零落笔。",
    "列已扳灯写成冲突": "同一「列已扳、灯写成」形态：列臂拒写、灯臂放行，两臂业务结论相反。",
}

# 只按单臂跑的夹具；冲突夹具固定双臂对照
_PER_ARM = ["手改闩再推写", "写后再改列", "双人同改", "半截脏可写回滚", "写成回退失败列是否回", "旁读改写后灯是否被偷改"]


class _Step:
    def __init__(self):
        self.steps = []
        self.ok = True

    def check(self, label: str, cond: bool, detail: str = ""):
        self.steps.append({"断言": label, "结果": "过" if cond else "挂", "细节": detail})
        if not cond:
            self.ok = False

    def note(self, label: str, detail: str = ""):
        self.steps.append({"断言": label, "结果": "痕", "细节": detail})


def _scratch_board(conn, tag: str) -> int:
    cur = conn.execute(
        "INSERT INTO boards(name, timeout_sec, latch_state, feed_generation, last_feed_at, note) VALUES (?,?,?,?,?,?)",
        (f"夹具·{tag}", 8, "开闩", 1, now_iso(), "夹具刮板"),
    )
    bid = cur.lastrowid
    gate._push_port(conn, bid, "开闸", "夹具刮板创世")
    return bid


def _cleanup_board(conn, bid: int):
    for t in ("port_receipts", "write_attempts", "latch_events", "reset_windows", "miss_ledgers", "feed_ticks"):
        conn.execute(f"DELETE FROM {t} WHERE board_id=?", (bid,))
    conn.execute("DELETE FROM boards WHERE id=?", (bid,))


def _snapshot(conn, bid: int) -> dict:
    return {
        "板": dict(conn.execute("SELECT * FROM boards WHERE id=?", (bid,)).fetchone()),
        "链": [dict(r) for r in conn.execute("SELECT * FROM port_receipts WHERE board_id=? ORDER BY id", (bid,)).fetchall()],
        "写": [dict(r) for r in conn.execute("SELECT * FROM write_attempts WHERE board_id=? ORDER BY id", (bid,)).fetchall()],
        "可写格": gate.gate_verdict(conn, bid),
    }


def _four_paths(conn, bid: int) -> dict:
    """四路同闸：板卡册 / 业务写口闸口 / 对读屏 / 漏喂旁读，各自当场复算。"""
    册 = next(v for v in gate.gate_boards(conn) if v["板"] == bid)
    口 = gate.gate_verdict(conn, bid)
    屏 = gate.gate_verdict(conn, bid)  # 对读屏板级投影同一闸函数
    漏 = gate.gate_verdict(conn, bid)  # 漏喂旁读同一闸函数
    return {"板卡册": 册["可写"], "业务写口": 口["可写"], "对读屏": 屏["可写"], "漏喂旁读": 漏["可写"]}


def _run(name: str, arm: str, body) -> dict:
    st = _Step()
    with db(write=True) as conn:
        prev_arm = gate.get_arm(conn)
        # 双臂对照夹具在体内自行换臂；入口先落在列臂
        gate.set_arm(conn, arm if arm in gate.ARMS else gate.ARM_COLUMN)
        bid = _scratch_board(conn, name)
    try:
        body(bid, st)
    finally:
        with db(write=True) as conn:
            _cleanup_board(conn, bid)
            gate.set_arm(conn, prev_arm)
            emit(conn, "夹具", f"{name}·{arm} {'通过' if st.ok else '有挂'}")
    return {"夹具": name, "臂": arm, "通过": st.ok, "步骤": st.steps}


# ---------------- 夹具一：手改闩再推写 ----------------

def _f_manual_then_write(bid, st: _Step):
    with db(write=True) as conn:
        arm = gate.get_arm(conn)
        gate.manual_column(conn, bid, "已扳闩", "夹具：手改闩")
        v = gate.gate_verdict(conn, bid)
        st.check("手改列后挂列灯缺口", v["列灯缺口"] and v["列"] == "已扳闩" and v["灯"] == "开闸", v["缺口说明"])
        r = gate.attempt_write(conn, bid, "cfg=hand")
        expect = arm == gate.ARM_RECEIPT
        st.check(
            f"{arm}对手改闩后推写：{'放行写成' if expect else '整笔拒写'}",
            r["放行"] == expect,
            r["可写格"]["依据"],
        )
        paths = _four_paths(conn, bid)
        st.check("板卡册/写口/对读屏/漏喂旁读四路同一闸结论", len(set(paths.values())) == 1, str(paths))


# ---------------- 夹具二：写后再改列 ----------------

def _f_write_then_column(bid, st: _Step):
    with db(write=True) as conn:
        arm = gate.get_arm(conn)
        r1 = gate.attempt_write(conn, bid, "cfg=first")
        st.check("开闩首笔写成", r1["放行"] is True, r1["可写格"]["依据"])
        gate.manual_column(conn, bid, "已扳闩", "夹具：写后改列")
        r2 = gate.attempt_write(conn, bid, "cfg=second")
        expect = arm == gate.ARM_RECEIPT
        st.check(
            f"{arm}对写后改列再推写：{'放行（链未收闸）' if expect else '拒写（列已扳）'}",
            r2["放行"] == expect,
            r2["可写格"]["依据"],
        )
        first = conn.execute(
            "SELECT * FROM write_attempts WHERE board_id=? AND payload='cfg=first'", (bid,)
        ).fetchone()
        st.check("早先写成回执不被回翻", first is not None and first["result"] == "写成", f"首笔回执={first['result'] if first else '无'}")


# ---------------- 夹具三：双人同改 ----------------

def _f_concurrent(bid, st: _Step):
    with db() as conn:
        arm = gate.get_arm(conn)
    outcomes = {}

    def do_trip():
        with db(write=True) as c:
            gate.trip(c, bid, "夹具：并发扳闩")
        outcomes["闩"] = "扳成"

    def do_write():
        with db(write=True) as c:
            r = gate.attempt_write(c, bid, "cfg=race")
        outcomes["写"] = "写成" if r["放行"] else "拒写"

    t1 = threading.Thread(target=do_trip)
    t2 = threading.Thread(target=do_write)
    t1.start(); t2.start(); t1.join(); t2.join()
    st.check("并发两路各自落停（无撕裂异常）", set(outcomes) == {"闩", "写"}, str(outcomes))

    with db() as conn:
        snap = _snapshot(conn, bid)
    closed = [r for r in snap["链"] if r["kind"] == "关闸"]
    st.check("扳闩与关闸回执同生（列已扳必有链上关闸）", snap["板"]["latch_state"] == "已扳闩" and len(closed) == 1, f"关闸回执={len(closed)}")
    writes = [r for r in snap["链"] if r["kind"] == "写成"]
    if writes:
        st.check(
            "写成回执必在关闸之前（无半截脏可写）",
            writes[-1]["id"] < closed[0]["id"],
            f"写成#{writes[-1]['id']} 关闸#{closed[0]['id']}",
        )
    else:
        st.note("本笔被闸拒", f"结局={outcomes}")
    st.check(f"{arm}收束后闸口拒写", snap["可写格"]["可写"] is False, snap["可写格"]["依据"])

    # 双人同扳：两人都必撞 409，链上仍只一条关闸
    errs = []

    def guarded_trip():
        try:
            with db(write=True) as c:
                gate.trip(c, bid, "夹具：双人同扳")
        except gate.GateConflict as e:
            errs.append(str(e))

    ta = threading.Thread(target=guarded_trip)
    tb = threading.Thread(target=guarded_trip)
    ta.start(); tb.start(); ta.join(); tb.join()
    st.check("双人同扳双双被挡（已扳闩）", len(errs) == 2, str(errs))
    with db() as conn:
        n_closed = conn.execute(
            "SELECT COUNT(*) AS c FROM port_receipts WHERE board_id=? AND kind='关闸'", (bid,)
        ).fetchone()["c"]
    st.check("链上关闸仍只一条（闩未被重复推进）", n_closed == 1, f"关闸={n_closed}")


# ---------------- 夹具四：半截脏可写回滚 ----------------

def _f_half_rollback(bid, st: _Step):
    with db() as conn:
        before = _snapshot(conn, bid)
    # 半截扳闩：列已改、链已推，同事务内故障 → 两者必须一起回
    try:
        with db(write=True) as conn:
            conn.execute("UPDATE boards SET latch_state='已扳闩' WHERE id=?", (bid,))
            gate._push_port(conn, bid, "关闸", "夹具：半截故障前推闸")
            raise RuntimeError("夹具注入半截故障")
    except RuntimeError:
        pass
    with db() as conn:
        after = _snapshot(conn, bid)
    st.check(
        "半截扳闩整体回滚（列未扳、链未收闸）",
        after["板"]["latch_state"] == "开闩" and all(r["kind"] != "关闸" for r in after["链"]),
        f"列={after['板']['latch_state']} 链长={len(after['链'])}",
    )
    # 半截试写：回执已插、同事务内故障 → 可写格不脏
    try:
        with db(write=True) as conn:
            gate.attempt_write(conn, bid, "cfg=dirty")
            raise RuntimeError("夹具注入半截故障")
    except RuntimeError:
        pass
    with db() as conn:
        after2 = _snapshot(conn, bid)
    st.check(
        "半截试写整体回滚（回执不留、可写格不脏）",
        len(after2["写"]) == len(before["写"]) and after2["可写格"]["可写"] == before["可写格"]["可写"],
        f"写回执 {len(before['写'])}→{len(after2['写'])}，可写 {before['可写格']['可写']}→{after2['可写格']['可写']}",
    )


# ---------------- 夹具五：写成回退失败列是否回 ----------------

def _f_failed_compensation(bid, st: _Step):
    with db(write=True) as conn:
        r = gate.attempt_write(conn, bid, "cfg=done")
    st.check("先落一笔写成", r["放行"] is True, r["可写格"]["依据"])
    with db() as conn:
        before = _snapshot(conn, bid)
    try:
        with db(write=True) as conn:
            conn.execute("UPDATE write_attempts SET result='回退' WHERE board_id=?", (bid,))
            conn.execute("UPDATE boards SET latch_state='已扳闩' WHERE id=?", (bid,))
            raise RuntimeError("夹具：补偿回退失败")
    except RuntimeError:
        pass
    with db() as conn:
        after = _snapshot(conn, bid)
    st.check(
        "回退失败则列不回（闩态列原样）",
        after["板"]["latch_state"] == before["板"]["latch_state"],
        f"列={after['板']['latch_state']}",
    )
    st.check(
        "写成回执不被回翻（链只追加不改写）",
        all(w["result"] == "写成" for w in after["写"]) and len(after["链"]) == len(before["链"]),
        f"回执={[w['result'] for w in after['写']]}",
    )
    st.check(
        "可写格仍按臂当场复算，不因失败补偿而漂移",
        after["可写格"]["可写"] == before["可写格"]["可写"],
        after["可写格"]["依据"],
    )


# ---------------- 夹具六：旁读改写后灯是否被偷改 ----------------

def _f_side_read_pure(bid, st: _Step):
    with db(write=True) as conn:
        gate.manual_column(conn, bid, "已扳闩", "夹具：造缺口供旁读")
    with db() as conn:
        before = _snapshot(conn, bid)
    st.check("先造出列灯缺口", before["可写格"]["列灯缺口"] is True, before["可写格"]["缺口说明"])
    # 四路读路径全刷一遍（与服务端读路由同一调用面，同一读事务）
    with db() as conn:
        gate.gate_boards(conn)                      # 板卡册
        gate.gate_verdict(conn, bid)                # 业务写口闸口预览
        gate.gate_verdict(conn, bid)                # 对读屏板级
        gate.replay_port(conn, bid)                 # 回执链旁读
        conn.execute("SELECT * FROM write_attempts WHERE board_id=?", (bid,)).fetchall()
        conn.execute("SELECT * FROM miss_ledgers WHERE board_id=?", (bid,)).fetchall()
    with db() as conn:
        after = _snapshot(conn, bid)
    st.check("旁读后灯未被偷改（回执链原样）", after["链"] == before["链"], f"链长 {len(before['链'])}→{len(after['链'])}")
    st.check(
        "旁读后已刷列未被偷改",
        after["板"]["latch_state"] == before["板"]["latch_state"],
        f"列={after['板']['latch_state']}",
    )
    st.check(
        "缺口标记仍在、可写格仍按臂复算",
        after["可写格"]["列灯缺口"] is True and after["可写格"]["可写"] == before["可写格"]["可写"],
        after["可写格"]["依据"],
    )


# ---------------- 夹具七：列已扳灯写成冲突（双臂对照） ----------------

def _f_conflict(bid, st: _Step):
    # 逐臂重建同一形态：列已扳、末回执写成、链未收闸
    outcomes = {}
    for arm in (gate.ARM_COLUMN, gate.ARM_RECEIPT):
        with db(write=True) as conn:
            gate.set_arm(conn, arm)
            conn.execute("UPDATE boards SET latch_state='开闩' WHERE id=?", (bid,))
            conn.execute("DELETE FROM port_receipts WHERE board_id=?", (bid,))
            conn.execute("DELETE FROM write_attempts WHERE board_id=?", (bid,))
            gate._push_port(conn, bid, "开闸", "夹具：冲突形态创世")
            w = gate.attempt_write(conn, bid, "cfg=lit")
            gate.manual_column(conn, bid, "已扳闩", "夹具：列已扳灯写成")
            v = gate.gate_verdict(conn, bid)
            r = gate.attempt_write(conn, bid, "cfg=conflict")
        outcomes[arm] = {"可写格": v["可写"], "推写": "写成" if r["放行"] else "拒写", "依据": v["依据"]}
        st.note(f"{arm}下同形态", f"可写格={v['结论']}，推写={outcomes[arm]['推写']}；{v['依据']}")
        if not w["放行"]:
            st.check("冲突形态前置：灯须先亮写成", False, "创世写成被闸拒")
    st.check(
        "同一「列已扳、灯写成」：列臂拒写、灯臂放行，结论相反",
        outcomes[gate.ARM_COLUMN]["推写"] == "拒写" and outcomes[gate.ARM_RECEIPT]["推写"] == "写成",
        str(outcomes),
    )
    st.check(
        "两臂可写格互斥（口径分叉）",
        outcomes[gate.ARM_COLUMN]["可写格"] is False and outcomes[gate.ARM_RECEIPT]["可写格"] is True,
        f"列臂可写={outcomes[gate.ARM_COLUMN]['可写格']} 灯臂可写={outcomes[gate.ARM_RECEIPT]['可写格']}",
    )


_BODY = {
    "手改闩再推写": _f_manual_then_write,
    "写后再改列": _f_write_then_column,
    "双人同改": _f_concurrent,
    "半截脏可写回滚": _f_half_rollback,
    "写成回退失败列是否回": _f_failed_compensation,
    "旁读改写后灯是否被偷改": _f_side_read_pure,
    "列已扳灯写成冲突": _f_conflict,
}


def run_fixture(name: str, arm: str) -> dict:
    if name not in _BODY:
        raise gate.GateNotFound(f"未知夹具：{name}")
    if name == "列已扳灯写成冲突":
        return _run(name, "双臂对照", _BODY[name])
    if arm not in gate.ARMS:
        raise gate.GateConflict(f"未知臂：{arm}")
    return _run(name, arm, _BODY[name])


def run_matrix() -> dict:
    cells = []
    for name in _PER_ARM:
        for arm in gate.ARMS:
            cells.append(run_fixture(name, arm))
    cells.append(run_fixture("列已扳灯写成冲突", "双臂对照"))
    return {
        "通过": all(c["通过"] for c in cells),
        "格局": f"{len(_PER_ARM)}夹具×双臂 + 冲突对照",
        "结果": cells,
    }
