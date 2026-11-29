import React, { useEffect, useState } from "react";
import { api } from "../api";

export default function Miss() {
  const [rows, setRows] = useState([]);
  const [side, setSide] = useState([]);
  const [err, setErr] = useState("");
  const [msg, setMsg] = useState("");

  const load = async () => {
    setErr("");
    try {
      setRows(await api.miss());
      setSide(await api.missSide());
    } catch (e) {
      setErr(String(e.message || e));
    }
  };

  useEffect(() => {
    load();
  }, []);

  const close = async (id) => {
    setErr("");
    setMsg("");
    try {
      await api.closeMiss({ ledger_id: id, note: "已补" });
      setMsg(`台账#${id} 已关闭`);
      await load();
    } catch (e) {
      setErr(String(e.message || e));
    }
  };

  return (
    <div className="page">
      <h1>漏喂台账</h1>
      <p className="sub">扳闩可自动挂待补缺口。漏喂旁读与板卡册/写口/对读屏同一闸，旁读纯读不偷改。</p>
      <div className="panel">
        <div className="row">
          <button className="ghost" onClick={load}>
            刷新
          </button>
        </div>
        {err && <div className="err">{err}</div>}
        {msg && <div className="ok">{msg}</div>}
        <h3>漏喂旁读 · 可写格</h3>
        <table>
          <thead>
            <tr>
              <th>板</th>
              <th>待补</th>
              <th>闩态列</th>
              <th>写口灯</th>
              <th>可写格</th>
              <th>依据</th>
            </tr>
          </thead>
          <tbody>
            {side.map((s) => (
              <tr key={s.板} className={s.可写格?.列灯缺口 ? "gap-row" : ""}>
                <td className="mono">
                  #{s.板} {s.板名}
                </td>
                <td className="mono">{s.待补}</td>
                <td>
                  <span className={`tag ${s.可写格?.列 === "开闩" ? "open" : "tripped"}`}>{s.可写格?.列}</span>
                  {s.可写格?.列灯缺口 && (
                    <span className="tag gap" title={s.可写格.缺口说明}>
                      列灯缺口
                    </span>
                  )}
                </td>
                <td>
                  <span className={`tag ${s.可写格?.灯 === "开闸" ? "open" : "tripped"}`}>{s.可写格?.灯}</span>
                </td>
                <td>
                  <span className={`tag ${s.可写格?.可写 ? "open" : "tripped"}`}>{s.可写格?.结论}</span>
                </td>
                <td style={{ color: "var(--muted)", fontSize: 12 }}>{s.可写格?.依据}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="panel">
        <h3>台账</h3>
        <table>
          <thead>
            <tr>
              <th>ID</th>
              <th>板</th>
              <th>状态</th>
              <th>详情</th>
              <th>开立</th>
              <th>关闭</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id}>
                <td className="mono">{r.id}</td>
                <td className="mono">{r.board_id}</td>
                <td>
                  <span className={`tag ${r.status === "待补" ? "tripped" : "open"}`}>{r.status}</span>
                </td>
                <td>{r.detail}</td>
                <td className="mono">{r.opened_at}</td>
                <td className="mono">{r.closed_at || "-"}</td>
                <td>
                  {r.status === "待补" && (
                    <button className="ghost" onClick={() => close(r.id)}>
                      关闭
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
