"use client";
import {useState} from "react";
import {useRemote} from "@/lib/api";
import {Panel, ErrorState, LoadingSkeleton} from "./common";

type Review = {
  reason?: string; count: number | null; lower?: number; upper?: number;
  examples: {row:number; source_row:number|null; value:number}[];
};

function Findings({label, result}:{label:string; result:Review}) {
  return <section><h3>{label}</h3>{result.reason ? <p>{result.reason}</p> : <>
    <p>{result.count} flagged · IQR limits {result.lower} to {result.upper}</p>
    {result.examples.length > 0 && <table><caption>First {result.examples.length} flagged values</caption>
      <thead><tr><th scope="col">Data row</th><th scope="col">Original data row</th><th scope="col">Value</th></tr></thead>
      <tbody>{result.examples.map(e=><tr key={e.row}><td>{e.row}</td><td>{e.source_row ?? "Unavailable"}</td><td>{e.value}</td></tr>)}</tbody>
    </table>}</>}</section>;
}

export default function OutlierReview({id,columns,revision}:{id:string;columns:string[];revision:number}) {
  const [selected,setSelected]=useState(columns[0] ?? "");
  const path="/api/datasets/"+id+"/outliers?"+new URLSearchParams({column:selected,revision:String(revision)});
  const {data,loading,error}=useRemote<{original:Review;cleaned:Review|null;column:string}>(selected ? path : null);
  return <Panel title="Review outliers" description="Limits are computed separately for each version from finite values. Data rows start at 1 after the header.">
    <label>Column <select value={selected} onChange={e=>setSelected(e.target.value)}>{columns.map(c=><option key={c}>{c}</option>)}</select></label>
    {error ? <ErrorState message={error}/> : loading || data?.column !== selected ? <LoadingSkeleton/> :
      <><Findings label="Original" result={data.original}/>{data.cleaned ? <Findings label="Cleaned" result={data.cleaned}/> : <p>Clean the dataset to compare both versions.</p>}</>}
  </Panel>;
}

