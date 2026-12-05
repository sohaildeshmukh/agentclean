"use client";
import { useEffect, useState } from "react";

export type ColumnRule = {column: string; operation: string; parameters: Record<string, string | boolean | null>};
type FieldSchema = {title?: string; type?: string; enum?: (string | null)[]; const?: string; default?: string | boolean | null; anyOf?: FieldSchema[]};
type Operation = {operation: string; arguments: {properties: Record<string, FieldSchema>}};

const labels: Record<string,string> = {
  date_order: "Date interpretation", invalid_policy: "If a value is invalid",
  target_format: "Output format", lowercase_local: "Lowercase the email username (explicit change)",
  collapse_internal: "Collapse repeated spaces inside values", region: "Phone region",
  currency: "Currency", decimal_separator: "Decimal separator", default_scheme: "Scheme for URLs without one",
};
const values: Record<string,string> = {
  preserve: "Keep original and flag for review", null: "Replace invalid values with missing values",
  raise: "Stop this cleaning run", reject: "Flag ambiguous dates", DMY: "Day / month / year",
  MDY: "Month / day / year", IN: "India", US: "United States", GB: "United Kingdom",
};
export default function ColumnRules({api, columns, rules, onChange, disabled}: {
  api: string; columns: string[]; rules: ColumnRule[]; onChange: (rules: ColumnRule[])=>void; disabled: boolean;
}) {
  const [catalog,setCatalog]=useState<Operation[]>([]);
  const [error,setError]=useState("");
  const [column,setColumn]=useState(columns[0]||"");
  const [operation,setOperation]=useState("date");
  const [parameters,setParameters]=useState<ColumnRule["parameters"]>({});
  useEffect(()=>{
    const controller=new AbortController();
    fetch(api+"/api/standardizers",{signal:controller.signal}).then(async response=>{
      if(!response.ok)throw Error("Restart the backend to load the Stage 2 cleaning rules.");
      const data=await response.json();setCatalog(data.standardizers);
    }).catch(e=>{if(e.name!=="AbortError")setError(e.message)});
    return ()=>controller.abort();
  },[api]);
  const selected=catalog.find(item=>item.operation===operation);
  const fields=selected?.arguments.properties||{};
  const activeColumn=columns.includes(column)?column:columns[0]||"";
  function add(){
    if(!activeColumn||!selected)return;
    onChange([...rules.filter(rule=>rule.column!==activeColumn),{column:activeColumn,operation,parameters}]);
  }
  return <details className="column-rules"><summary><b>Column-specific rules</b> · {rules.length} selected</summary>
    <p className="muted">Choose a type and interpretation for a column. This replaces automatic formatting for that column. Invalid values stay unchanged by default.</p>
    {error&&<p role="alert">{error}</p>}
    <fieldset disabled={disabled} style={{border:0,padding:0}}>
      <div className="row">
        <label>Column<select className="field" value={activeColumn} onChange={e=>setColumn(e.target.value)}>{columns.map(name=><option key={name}>{name}</option>)}</select></label>
        <label>Standardizer<select className="field" value={operation} onChange={e=>{setOperation(e.target.value);setParameters({})}}>{catalog.map(item=><option key={item.operation}>{item.operation}</option>)}</select></label>
      </div>
      {Object.entries(fields).filter(([,field])=>field.const===undefined).map(([name,field])=>{
        const choice=field.enum||field.anyOf?.find(item=>item.enum)?.enum;
        const nullable=field.anyOf?.some(item=>item.type==="null");
        const current=parameters[name]??field.default;
        if(field.type==="boolean")return <label className="option" key={name}><input type="checkbox" checked={Boolean(current)} onChange={e=>setParameters({...parameters,[name]:e.target.checked})}/>{labels[name]||field.title}</label>;
        return <label key={name} style={{display:"block"}}>{labels[name]||field.title}
          <select className="field" value={current==null?"":String(current)} onChange={e=>setParameters({...parameters,[name]:e.target.value||null})}>
            {nullable&&<option value="">Unspecified — flag values needing context</option>}
            {choice?.map(value=><option value={String(value)} key={String(value)}>{values[String(value)]||String(value)}</option>)}
          </select></label>;
      })}
      <button type="button" className="secondary" onClick={add} disabled={!selected||!activeColumn}>Add / replace column rule</button>
      <ul>{rules.map(rule=><li key={rule.column}><b>{rule.column}</b> → {rule.operation} {Object.entries(rule.parameters).filter(([,value])=>value!==null).map(([key,value])=>(labels[key]||key)+": "+(values[String(value)]||String(value))).join(" · ")} <button type="button" className="secondary" onClick={()=>onChange(rules.filter(item=>item.column!==rule.column))}>Remove</button></li>)}</ul>
    </fieldset>
    <p className="muted">Address/location rules normalize whitespace only. Phone checks validate supported syntax, not ownership or reachability. Currency is formatted without exchange-rate conversion.</p>
  </details>;
}
