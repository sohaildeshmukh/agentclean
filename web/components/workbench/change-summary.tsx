"use client";
import {Report} from "@/lib/types";

export default function ChangeSummary({report}:{report:Report}) {
  const result=report.comparison;
  if(!result)return <section><h3>Change comparison unavailable</h3><p>This older report has no source-row change summary. Run cleaning again to collect it.</p></section>;
  return <>
    <section aria-labelledby="change-summary-title">
      <h3 id="change-summary-title">What actually changed</h3>
      <div className="summary-stat-grid">
        <div><span>Final changed cells</span><b>{result.changed_cells.toLocaleString()}</b></div>
        <div><span>Surviving rows changed</span><b>{result.changed_rows.toLocaleString()}</b></div>
        <div><span>Rows removed</span><b>{result.rows_removed.toLocaleString()}</b></div>
        <div><span>Column types changed</span><b>{result.type_changed_columns}</b></div>
      </div>
      <p>{result.definition}</p>
      {report.original_profile.quality_score===report.result_profile?.quality_score&&<p className="alert note">The quality score stayed the same. It measures missing values and duplicates; formatting and type corrections can still change your data. Use these measured counts and the cleaned preview to inspect the outcome.</p>}
      <div className="table-scroll"><table><caption className="sr-only">Changes for every column</caption><thead><tr><th>Column</th><th>Changed cells</th><th>Original type</th><th>Cleaned type</th></tr></thead><tbody>{result.columns.map(c=><tr key={c.column}><th scope="row">{c.column}</th><td>{c.changed_cells}</td><td>{c.dtype_before}</td><td>{c.dtype_after}{c.type_changed?" (converted)":""}</td></tr>)}</tbody></table></div>
    </section>
    <section><h3>Operation outcomes</h3><p>Counts below describe each operation; a cell may change in more than one operation.</p><div className="table-scroll"><table><thead><tr><th>Operation</th><th>Changed cells</th><th>Rows before → after</th><th>Attempts</th></tr></thead><tbody>{report.operation_results?.map((op,i)=><tr key={i}><td>{op.operation.replaceAll("_"," ")}</td><td>{op.changed_cells}</td><td>{op.rows_before} → {op.rows_after}</td><td>{op.attempts}</td></tr>)}</tbody></table></div></section>
    <section><h3>Measured stage timings</h3><div className="table-scroll"><table><thead><tr><th>Stage</th><th>Duration</th><th>Outcome</th></tr></thead><tbody>{report.stage_timings?.map((t,i)=><tr key={i}><td>{t.agent}</td><td>{t.duration_ms} ms</td><td>{t.status}</td></tr>)}</tbody></table></div><p>Engine: {report.workflow_engine||"Unavailable"}. Deterministic tools; no LLM calls in this milestone. Stage timings exclude some graph and reporting overhead.</p></section>
  </>;
}
