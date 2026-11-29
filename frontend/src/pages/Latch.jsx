import React, { useEffect, useState } from "react";
import { api } from "../api";

export default function Latch() {
  const [boards, setBoards] = useState([]);
  const [events, setEvents] = useState([]);
  const [boardId, setBoardId] = useState(1);
  const [target, setTarget] = useState("已扳闩");
  const [reason, setReason] = useState("人工旁路改列");
  const [err, setErr] = useState("");
  const [msg, setMsg] = useState("");

  const load = async () => {
    setErr("");
    try {
      setBoards(await api.boards());
      setEvents(await api.latchEvents());
    } catch (e) {
      setErr(String(e.message || e));
    }
  };

  useEffect(() => {
    load();
  }, []);

  const trip = async () => {
    setErr("");
    setMsg("");
    try {
      await api.trip({ board_id: Number(boardId), reason: "超时未喂" });
      setMsg("已扳闩并开复位窗");
      await load();
    } catch (e) {
      setErr(String(e.message || e));
    }
  };

  const recover = async () => {
    setErr("");
    setMsg("");
    try {
      await api.recover({ board_id: Number(boardId), reason: "人工恢复" });
      setMsg("已恢复，世代+1");
      await load();
    } catch (e) {
      setErr(String(e.message || e));
    }
  };

  const manual = async () => {
    setErr("");
    setMsg("");
    try {
      const v = await api.manualColumn({ board_id: Number(boardId), 目标: target, 理由: reason });
      setMsg(
        v.列灯缺口 ? `列已刷为${v.列}，挂列灯缺口：${v.缺口说明}` : `列已刷为${v.列}，列灯一致`
      );
      await load();
    } catch (e) {
      setErr(String(e.message || e));
    }
  };

  return (
    <div className="page">
      <h1>复位闩</h1>
      <p className="sub">扳闩/恢复与写口推进同事务；手改列是只改闩态列、不推写口的旁路，专造列灯缺口。</p>
      <div className="panel">
        <div className="row">
          <select value={boardId} onChange={(e) => setBoardId(Number(e.target.value))}>
            {boards.map((b) => (
              <option key={b.id} value={b.id}>
                #{b.id} {b.name} · {b.latch_state}
              </option>
            ))}
          </select>
          <button className="danger" onClick={trip}>
            扳闩
          </button>
          <button onClick={recover}>恢复开闩</button>
          <button className="ghost" onClick={load}>
            刷新
          </button>
        </div>
        <div className="row">
          <select value={target} onChange={(e) => setTarget(e.target.value)}>
            <option value="已扳闩">已扳闩</option>
            <option value="开闩">开闩</option>
          </select>
          <input value={reason} onChange={(e) => setReason(e.target.value)} style={{ minWidth: 200 }} />
          <button className="ghost" onClick={manual}>
            手改列（旁路不推写口）
          </button>
        </div>
        {err && <div className="err">{err}</div>}
        {msg && <div className="ok">{msg}</div>}
      </div>
      <div className="panel">
        <table>
          <thead>
            <tr>
              <th>ID</th>
              <th>板</th>
              <th>动作</th>
              <th>世代</th>
              <th>详情</th>
              <th>时间</th>
            </tr>
          </thead>
          <tbody>
            {events.map((e) => (
              <tr key={e.id}>
                <td className="mono">{e.id}</td>
                <td className="mono">{e.board_id}</td>
                <td>{e.action}</td>
                <td className="mono">{e.generation}</td>
                <td>{e.detail}</td>
                <td className="mono">{e.at}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
