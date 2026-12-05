"use client";
import {useState} from "react";
import Link from "next/link";
import {FileText,ArrowUpRight} from "lucide-react";
import {Button} from "@/components/ui/button";
import {Workspace} from "@/lib/types";
import {useRemote,dateLabel} from "@/lib/api";
import {PageHeader,Panel,StatusBadge,DownloadButton,ErrorState,LoadingSkeleton,EmptyState} from "@/components/workbench/common";
export default function Reports(){
 const {data,error,loading,refresh}=useRemote<Workspace>("/api/workspace"),[search,setSearch]=useState("");
 const runs=data?.runs.filter(r=>r.status==="cleaned"&&r.original_filename.toLowerCase().includes(search.toLowerCase()))||[];
 return <><PageHeader eyebrow="REPORT LIBRARY" title="The record behind every result." description="Saved settings, column validation, transformations and unresolved values."/><Panel title="Cleaning reports" description="HTML export and browser Print / Save PDF. Dedicated server-generated PDFs are not available."><div className="filterbar"><input aria-label="Search reports" className="field" placeholder="Search by dataset name…" value={search} onChange={e=>setSearch(e.target.value)}/></div>{error?<ErrorState message={error} retry={refresh}/>:loading?<LoadingSkeleton/>:!runs.length?<EmptyState title="No matching reports">Complete a cleaning run to create a saved report.</EmptyState>:<div className="report-grid">{runs.map(run=><article className="report-card" key={run.id}><div className="report-card-top"><span className="file-icon"><FileText size={21}/></span><StatusBadge status={run.display_status}/></div><h3>{run.original_filename}</h3><p>{dateLabel(run.updated_at)}</p><div className="report-tags"><span>HTML</span><span>Print-to-PDF</span><span>Run metadata</span></div><p className="small-text">{run.row_count} rows · {run.column_count} columns · {run.unresolved??"Unavailable"} unresolved checks</p><div className="actions"><Button variant="outline" asChild><Link href={"/runs/"+run.id+"?tab=report"}>View report<ArrowUpRight size={14}/></Link></Button><DownloadButton path={"/api/reports/"+run.id+"/html"} name="agentclean-report.html">HTML</DownloadButton></div></article>)}</div>}</Panel></>;
}

