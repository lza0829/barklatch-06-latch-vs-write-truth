import React, { useEffect, useState } from "react";
import { api } from "../api";

function VerdictTag({ v }) {
  if (!v) return null;
  return (
    <span className={`tag ${v.可写 ? "open" : "tripped"}`} title={v.依据}>
      {v.结论}
    </span>
  );
}

export default function Gate() {
  const [data, setData] = useState(null);
  const [matrix, setMatrix] = useState(null);
  const [openCell, setOpenCell] = useState(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [msg, setMsg] = useState("");

  const load = async () => {
    setErr("");
    try {
      setData(await api.gate());
    } catch (e) {
      setErr(String(e.message || e));
    }
  };

  useEffect(() => {
    load();
  }, []);

  const switchArm = async (arm) => {
    setErr("");
    setMsg("");
    try {
      await api.switchArm(arm);
      setMsg(`已换臂：${arm}（全局只贯彻一种）`);
      await load();
    } catch (e) {
      setErr(String(e.message || e));
    }
  };

  const runAll = async () => {
    setBusy(true);
    setErr("");
    setMsg("");
    setMatrix(null);
    try {
      const m = await api.runFixtures({ 夹具: "全部", 臂: "双臂" });
      setMatrix(m);
      setMsg(m.通过 ? "夹具矩阵全绿" : "夹具有挂，展开看步骤");
      await load();
    } catch (e) {
      setErr(String(e.message || e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="page">
      <h1>可写闸</h1>
      <p className="sub">
        闩态列与写口灯只认一臂，全局只贯彻一种。闸判定与回执落链同事务；四路（板卡册/写口/对读屏/漏喂旁读）同一闸结论。
      </p>

      {data && (
        <div className="panel">
          <h3>闸臂 · 当前贯彻「{data.臂}」</h3>
          <div className="arm-grid">
            {Object.entries(data.两臂口径).map(([arm, spec]) => (
              <div key={arm} className={`arm-card ${data.臂 === arm ? "active" : ""}`}>
                <div className="arm-head">
                  <span className="arm-name">{arm}</span>
                  <span className="mono arm-basis">认{spec.认}</span>
                </div>
                <p className="arm-text">{spec.口径}</p>
                {data.臂 === arm ? (
                  <span className="tag open">贯彻中</span>
                ) : (
                  <button className="ghost" onClick={() => switchArm(arm)}>
                    换到此臂
                  </button>
                )}
              </div>
            ))}
          </div>
          {err && <div className="err">{err}</div>}
          {msg && <div className="ok">{msg}</div>}
        </div>
      )}

      {data && (
        <div className="panel">
          <div className="row">
            <h3 style={{ margin: 0 }}>闸口态势</h3>
            <button className="ghost" onClick={load}>
              刷新
            </button>
          </div>
          <table>
            <thead>
              <tr>
                <th>板</th>
                <th>闩态列{data.臂 === "列臂" ? "（依据）" : ""}</th>
                <th>写口灯{data.臂 === "灯臂" ? "（依据）" : ""}</th>
                <th>末回执</th>
                <th>列灯缺口</th>
                <th>可写格</th>
                <th>依据</th>
              </tr>
            </thead>
            <tbody>
              {data.闸口.map((v) => (
                <tr key={v.板} className={v.列灯缺口 ? "gap-row" : ""}>
                  <td className="mono">
                    #{v.板} {v.板名}
                  </td>
                  <td>
                    <span className={`tag ${v.列 === "开闩" ? "open" : "tripped"}`}>{v.列}</span>
                    {v.窗禁写 && <span className="tag tripped">窗禁写</span>}
                  </td>
                  <td>
                    <span className={`tag ${v.灯 === "开闸" ? "open" : "tripped"}`}>{v.灯}</span>
                    <span className="mono" style={{ color: "var(--muted)", fontSize: 12 }}>
                      链长{v.链长}
                    </span>
                  </td>
                  <td className="mono">
                    {v.末回执 ? `${v.末回执.kind}#${v.末回执.id}` : "-"}
                  </td>
                  <td>{v.列灯缺口 ? <span className="tag gap" title={v.缺口说明}>列灯缺口</span> : "-"}</td>
                  <td>
                    <VerdictTag v={v} />
                  </td>
                  <td style={{ color: "var(--muted)", fontSize: 12 }}>{v.依据}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <div className="panel">
        <div className="row">
          <h3 style={{ margin: 0 }}>夹具矩阵</h3>
          <button onClick={runAll} disabled={busy}>
            {busy ? "跑动中…" : "跑全部夹具×双臂"}
          </button>
        </div>
        <p className="sub" style={{ marginBottom: 12 }}>
          手改闩再推写 / 写后再改列 / 双人同改 / 半截脏可写回滚 / 写成回退失败 / 旁读偷改，各按双臂跑；
          「列已扳灯写成」冲突夹具双臂对照，复现拒写与放行分叉。夹具自带刮板，跑完清场还原臂。
        </p>
        {matrix && (
          <>
            <div className={matrix.通过 ? "ok" : "err"}>
              {matrix.格局} · {matrix.通过 ? "全绿" : "有挂"}
            </div>
            <table>
              <thead>
                <tr>
                  <th>夹具</th>
                  <th>臂</th>
                  <th>结果</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {matrix.结果.map((c, i) => (
                  <React.Fragment key={i}>
                    <tr>
                      <td>{c.夹具}</td>
                      <td className="mono">{c.臂}</td>
                      <td>
                        <span className={`tag ${c.通过 ? "open" : "tripped"}`}>{c.通过 ? "通过" : "有挂"}</span>
                      </td>
                      <td>
                        <button className="ghost" onClick={() => setOpenCell(openCell === i ? null : i)}>
                          {openCell === i ? "收起" : "步骤"}
                        </button>
                      </td>
                    </tr>
                    {openCell === i && (
                      <tr>
                        <td colSpan={4}>
                          <table>
                            <tbody>
                              {c.步骤.map((s, j) => (
                                <tr key={j}>
                                  <td style={{ width: 60 }}>
                                    <span className={`tag ${s.结果 === "过" ? "open" : s.结果 === "挂" ? "tripped" : ""}`}>
                                      {s.结果}
                                    </span>
                                  </td>
                                  <td>{s.断言}</td>
                                  <td className="mono" style={{ color: "var(--muted)", fontSize: 12 }}>
                                    {s.细节}
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </td>
                      </tr>
                    )}
                  </React.Fragment>
                ))}
              </tbody>
            </table>
          </>
        )}
      </div>
    </div>
  );
}
