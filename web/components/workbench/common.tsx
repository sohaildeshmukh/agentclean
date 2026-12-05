"use client";
import {type ReactNode,useState} from "react";
import {CircleCheck,TriangleAlert,CircleX,Clock,Database,Download,ArrowRight,Info} from "lucide-react";
import {Button} from "@/components/ui/button";
import {Tooltip,TooltipContent,TooltipTrigger} from "@/components/ui/tooltip";
import {download} from "@/lib/api";
export function StatusBadge({status}:{status:string}){
  const kind=/review|warning/i.test(status)?"warning":/complete|cleaned|connected|verified/i.test(status)?"success":/fail|error/i.test(status)?"danger":/running|processing/i.test(status)?"active":"neutral";
  const Icon=kind==="success"?CircleCheck:kind==="warning"?TriangleAlert:kind==="danger"?CircleX:Clock;
  return <span className={"status "+kind}><Icon size={13}/>{status}</span>;
}
export function EmptyState({title,children,action}:{title:string;children?:ReactNode;action?:ReactNode}){
  return <div className="empty"><Database size={28}/><h3>{title}</h3><p>{children}</p>{action}</div>;
}
export function ErrorState({message,retry}:{message:string;retry?:()=>void}){
  return <div role="alert" className="alert danger"><CircleX size={18}/><div><b>Unable to load this view</b><p>{message}</p>{retry&&<Button variant="outline" onClick={retry}>Try again</Button>}</div></div>;
}
export function LoadingSkeleton(){return <div aria-label="Loading data" role="status" className="skeleton-grid">{[1,2,3].map(i=><div key={i} className="skeleton"/>)}</div>}
export function PageHeader({eyebrow,title,description,actions}:{eyebrow?:string;title:string;description?:string;actions?:ReactNode}){
  return <header className="page-heading"><div><span className="eyebrow">{eyebrow||"RESEARCH WORKSPACE"}</span><h1>{title}</h1>{description&&<p>{description}</p>}</div>{actions&&<div className="actions">{actions}</div>}</header>;
}
export function MetricCard({label,value,context,explanation}:{label:string;value:ReactNode;context:string;explanation:string}){
  return <section className="metric-card"><div className="metric-label">{label}<Tooltip><TooltipTrigger asChild><button aria-label={"How "+label+" is calculated"}><Info size={13}/></button></TooltipTrigger><TooltipContent>{explanation}</TooltipContent></Tooltip></div><strong>{value??"Unavailable"}</strong><span className="metric-context">{context}</span></section>;
}
export function Panel({title,description,children,actions,className=""}:{title:string;description?:string;children:ReactNode;actions?:ReactNode;className?:string}){
  return <section className={"panel "+className}><div className="panel-heading"><div><h2>{title}</h2>{description&&<p>{description}</p>}</div>{actions}</div>{children}</section>;
}
export function DownloadButton({path,name,children="Download",variant="outline"}:{path:string;name:string;children?:ReactNode;variant?:"outline"|"default"|"ghost"}){
  const [busy,setBusy]=useState(false),[error,setError]=useState("");
  return <span className="download-control"><Button variant={variant} disabled={busy} onClick={async()=>{setBusy(true);setError("");try{await download(path,name)}catch(e){setError((e as Error).message)}finally{setBusy(false)}}}><Download size={15}/>{busy?"Preparing…":children}</Button>{error&&<span role="alert" className="field-error">{error}</span>}</span>;
}
export function QualityBar({label,value,explanation}:{label:string;value:number|null;explanation:string}){
 return <div className="quality-bar"><div><span title={explanation}>{label}</span><b>{value==null?"Unavailable":value.toFixed(1)+"%"}</b></div>{value!=null&&<progress max={100} value={Math.max(0,Math.min(100,value))} aria-label={label}/>}<small>{explanation}</small></div>;
}

