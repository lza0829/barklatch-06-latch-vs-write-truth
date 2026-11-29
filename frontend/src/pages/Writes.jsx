import React, { useEffect, useState } from "react";
import { api } from "../api";

export default function Writes() {
  const [boards, setBoards] = useState([]);
  const [rows, setRows] = useState([]);
  const [chain, setChain] = useState([]);
  const [verdict, setVerdict] = useState(null);
  const [boardId, setBoardId] = useState(1);
  const [payload, setPayload] = useState("cfg=1");
  const [err, setErr] = useState("");
  const [msg, setMsg] = useState("");

  const load = async () => {
    setErr("");
    try {
      setBoards(await api.boards());
      setRows(await api.writes());
      setChain(await api.portChain());
    } catch (e) {
      setErr(String(e.message || e));
    }
  };

  const loadVerdict = async (id) => {
    try {
      setVerdict(await api.gateBoard(id));
    } catch {
      setVerdict(null);
    }
  };

  useEffect(() => {
    load();
  }, []);

  useEffect(() => {
    loadVerdict(boardId);
  }, [boardId]);

  const tryWrite = async () => {
    setErr("");
    setMsg("");
    try {
      const r = await api.tryWrite({ board_id: Number(boardId), payload });
      setMsg(`写成：${r.可写格.依据}`);
      await load();
      await loadVerdict(boardId);
    } catch (e) {
      setErr(`拒写：${String(e.message || e)}`);
      await load();
      await loadVerdict(boardId);
    }
  };

  return (
    <div className="page">
      <h1>业务写口</h1>
      <p className="sub">试写先过可写闸：认列认灯只看全局选定臂；判定与回执落链同事务，拒写也留回执。</p>
      <div className="panel">
        <div className="row">
          <select value={boardId} onChange={(e) => setBoardId(Number(e.target.value))}>
            {boards.map((b) => (
              <option key={b.id} value={b.id}>
                #{b.id} {b.name}
              </option>
            ))}
          </select>
          <input value={payload} onChange={(e) => setPayload(e.target.value)} style={{ minWidth: 180 }} />
          <button onClick={tryWrite}>试写</button>
          <button className="ghost" onClick={load}>
            刷新
          </button>
        </div>
        {verdict && (
          <div className="verdict-strip">
            <span className="mono" style={{ color: "var(--muted)" }}>
              闸口预览·{verdict.臂}
            </span>
            <span className={`tag ${verdict.列 === "开闩" ? "open" : "tripped"}`}>列 {verdict.列}</span>
            <span className={`tag ${verdict.灯 === "开闸" ? "open" : "tripped"}`}>灯 {verdict.灯}</span>
            {verdict.列灯缺口 && (
              <span className="tag gap" title={verdict.缺口说明}>
                列灯缺口
              </span>
            )}
            <span className={`tag ${verdict.可写 ? "open" : "tripped"}`}>可写格 {verdict.结论}</span>
            <span style={{ color: "var(--muted)", fontSize: 12 }}>{verdict.依据}</span>
          </div>
        )}
        {err && <div className="err">{err}</div>}
        {msg && <div className="ok">{msg}</div>}
      </div>
      <div className="panel">
        <h3>写口灯 · 回执事件链</h3>
        <table>
          <thead>
            <tr>
              <th>ID</th>
              <th>板</th>
              <th>类</th>
              <th>详情</th>
              <th>时间</th>
            </tr>
          </thead>
          <tbody>
            {chain.map((r) => (
              <tr key={r.id}>
                <td className="mono">{r.id}</td>
                <td className="mono">{r.board_id}</td>
                <td>
                  <span className={`tag ${r.kind === "开闸" || r.kind === "写成" ? "open" : "tripped"}`}>
                    {r.kind}
                  </span>
                </td>
                <td>{r.detail}</td>
                <td className="mono">{r.at}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="panel">
        <h3>业务写台账</h3>
        <table>
          <thead>
            <tr>
              <th>ID</th>
              <th>板</th>
              <th>载荷</th>
              <th>结果</th>
              <th>依据</th>
              <th>时间</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id}>
                <td className="mono">{r.id}</td>
                <td className="mono">{r.board_id}</td>
                <td className="mono">{r.payload}</td>
                <td>{r.result}</td>
                <td style={{ color: "var(--muted)", fontSize: 12 }}>{r.note}</td>
                <td className="mono">{r.at}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
