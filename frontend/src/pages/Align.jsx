import React, { useEffect, useState } from "react";
import { api } from "../api";

export default function Align() {
  const [data, setData] = useState(null);
  const [err, setErr] = useState("");

  const load = async () => {
    setErr("");
    try {
      setData(await api.align());
    } catch (e) {
      setErr(String(e.message || e));
    }
  };

  useEffect(() => {
    load();
  }, []);

  return (
    <div className="page">
      <h1>对读屏</h1>
      <p className="sub">闩态列、写口灯、可写格、复位窗、漏喂同屏互证；可写格按选定臂当场复算{data ? `（当前${data.臂}）` : ""}。</p>
      <div className="panel">
        <div className="row">
          <button className="ghost" onClick={load}>
            刷新对读
          </button>
        </div>
        {err && <div className="err">{err}</div>}
      </div>
      {data && (
        <>
          <div className="panel">
            <h3>板卡投影</h3>
            <table>
              <thead>
                <tr>
                  <th>ID</th>
                  <th>名称</th>
                  <th>闩态列</th>
                  <th>写口灯</th>
                  <th>可写格</th>
                  <th>世代</th>
                  <th>最后喂狗</th>
                </tr>
              </thead>
              <tbody>
                {data.板卡投影?.map((b) => (
                  <tr key={b.id} className={b.可写格?.列灯缺口 ? "gap-row" : ""}>
                    <td className="mono">{b.id}</td>
                    <td>{b.name}</td>
                    <td>
                      <span className={`tag ${b.latch_state === "开闩" ? "open" : "tripped"}`}>{b.latch_state}</span>
                      {b.可写格?.列灯缺口 && (
                        <span className="tag gap" title={b.可写格.缺口说明}>
                          列灯缺口
                        </span>
                      )}
                    </td>
                    <td>
                      <span className={`tag ${b.可写格?.灯 === "开闸" ? "open" : "tripped"}`}>{b.可写格?.灯}</span>
                    </td>
                    <td>
                      <span className={`tag ${b.可写格?.可写 ? "open" : "tripped"}`} title={b.可写格?.依据}>
                        {b.可写格?.结论}
                      </span>
                    </td>
                    <td className="mono">{b.feed_generation}</td>
                    <td className="mono">{b.last_feed_at}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="panel">
            <h3>待补漏喂 · {data.待补漏喂?.length || 0}</h3>
            <table>
              <thead>
                <tr>
                  <th>ID</th>
                  <th>板</th>
                  <th>详情</th>
                </tr>
              </thead>
              <tbody>
                {(data.待补漏喂 || []).map((m) => (
                  <tr key={m.id}>
                    <td className="mono">{m.id}</td>
                    <td className="mono">{m.board_id}</td>
                    <td>{m.detail}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="panel">
            <h3>开窗投影 · {data.开窗投影?.length || 0}</h3>
            <pre className="mono" style={{ whiteSpace: "pre-wrap", color: "#cbb79a", margin: 0 }}>
              {JSON.stringify(data.开窗投影 || [], null, 2)}
            </pre>
          </div>
        </>
      )}
    </div>
  );
}
