"use client";
import Link from "next/link";
import {ArrowRight,Plus,Upload,FileSpreadsheet,CheckCheck,ShieldCheck,Activity} from "lucide-react";
import {Button} from "@/components/ui/button";
import {Workspace} from "@/lib/types";
import {useRemote} from "@/lib/api";
import {PageHeader,MetricCard,Panel,ErrorState,LoadingSkeleton,EmptyState,StatusBadge} from "@/components/workbench/common";
import RunTable from "@/components/workbench/run-table";
export default function Dashboard(){
 const {data,error,loading,refresh}=useRemote<Workspace>("/api/workspace");
 return <><PageHeader eyebrow="DATA WORKSPACE" title="Reliable data. A transparent process." description="Profile, standardize and validate your datasets—with every decision open to review." actions={<Button asChild><Link href="/runs/new"><Plus size={16}/>New Cleaning Run</Link></Button>}/>
 <div className="context-strip"><span><ShieldCheck size={15}/>Your original files stay intact</span><span><Activity size={15}/>Mock mode · no LLM calls for cleaning</span><Link href="/settings">View configuration <ArrowRight size={13}/></Link></div>
 {error?<ErrorState message={error} retry={refresh}/>:loading?<LoadingSkeleton/>:data&&<>
 <div className="metrics-grid"><MetricCard label="Cleaning runs" value={data.metrics.runs} context={data.scope} explanation="Number of saved runs in the current history window. Each upload starts one run."/><MetricCard label="Datasets processed" value={data.runs.filter(r=>r.status==="cleaned").length} context="Runs with a cleaned result" explanation="Count of completed saved datasets in this history window."/><MetricCard label="Quality improvement" value={data.metrics.average_improvement==null?"Unavailable":(data.metrics.average_improvement>0?"+":"")+data.metrics.average_improvement+" pp"} context={data.metrics.evaluated_runs+" measured runs"} explanation="Mean difference between the heuristic quality scores before and after cleaning, in percentage points."/><MetricCard label="Unresolved values" value={data.metrics.unresolved??"Unavailable"} context="Preserved for review" explanation="Sum of invalid counts in saved per-column operations. A value may appear in more than one operation; this is not a unique-cell count."/></div>
 {data.warning&&<div className="alert warning">{data.warning}</div>}
 <div className="dashboard-grid"><div><Panel title="Recent cleaning runs" description="Your latest datasets, outcomes and review states." actions={<Link className="text-link" href="/datasets">View all <ArrowRight size={14}/></Link>}><RunTable runs={data.runs.slice(0,6)}/></Panel>
 <Panel title="An auditable path from upload to export"><div className="quick-steps">{[{title:"Bring your dataset",text:"CSV or Excel. Original bytes are preserved.",icon:Upload},{title:"Define and review",text:"Inspect types and approve the actual operations.",icon:FileSpreadsheet},{title:"Validate and export",text:"Review unresolved values, then download.",icon:CheckCheck}].map((step,i)=><div key={step.title}><span className="step-number">{i+1}</span><step.icon size={20}/><h3>{step.title}</h3><p>{step.text}</p></div>)}</div></Panel></div>
 <aside><Panel title="Start with a sample" description="Explore the workflow before using your own data."><div className="sample-illustration"><FileSpreadsheet size={30}/><span>customer_orders.csv<small>Included synthetic sample</small></span></div><p className="muted">Mixed dates, missing values and a duplicate row. See what changes—and what needs review.</p><Button variant="outline" className="full-width" asChild><Link href="/runs/new?sample=1"><Upload size={15}/>Upload Sample Dataset</Link></Button></Panel>
 <Panel title="Recent activity" description="Derived from saved run outcomes."><div className="activity-list">{data.runs.slice(0,4).map(run=><Link key={run.id} href={"/runs/"+run.id}><span className={"activity-dot "+(run.unresolved?"amber":"green")}/><div><b>{run.display_status==="Draft"?"Dataset uploaded":run.unresolved?"Values flagged for review":"Cleaning result saved"}</b><small>{run.original_filename}</small></div></Link>)}{!data.runs.length&&<p className="muted">Activity appears after your first upload.</p>}</div></Panel>
 <div className="integrity-note"><ShieldCheck size={20}/><div><b>Built for review</b><p>Quality scores are documented heuristics. A higher score does not guarantee correct data.</p></div></div></aside></div></>}
 </>;
}

