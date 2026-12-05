"use client";
import {useState} from "react";
import Link from "next/link";
import {Plus,Search} from "lucide-react";
import {Button} from "@/components/ui/button";
import {useRemote} from "@/lib/api";
import {Workspace} from "@/lib/types";
import {PageHeader,Panel,LoadingSkeleton,ErrorState} from "@/components/workbench/common";
import RunTable from "@/components/workbench/run-table";
export default function Datasets(){
 const {data,error,loading,refresh}=useRemote<Workspace>("/api/workspace"),[search,setSearch]=useState(""),[status,setStatus]=useState("all"),[format,setFormat]=useState("all");
 const runs=data?.runs.filter(run=>run.original_filename.toLowerCase().includes(search.toLowerCase())&&(status==="all"||run.display_status===status)&&(format==="all"||run.original_filename.toLowerCase().endsWith("."+format)))||[];
 return <><PageHeader eyebrow="DATASETS & HISTORY" title="Every dataset has a history." description="Open a preserved run, inspect its report or download its original file." actions={<Button asChild><Link href="/runs/new"><Plus size={16}/>New upload</Link></Button>}/><Panel title="Saved datasets" description={data?.scope||"Loading saved history"}><div className="filterbar"><label className="search-field"><Search size={16}/><input aria-label="Search datasets" placeholder="Search datasets…" value={search} onChange={e=>setSearch(e.target.value)}/></label><select aria-label="Filter status" value={status} onChange={e=>setStatus(e.target.value)}><option value="all">All statuses</option><option>Completed</option><option>Needs review</option><option>Draft</option></select><select aria-label="Filter file format" value={format} onChange={e=>setFormat(e.target.value)}><option value="all">All formats</option><option value="csv">CSV</option><option value="xlsx">XLSX</option></select><span className="muted small-text">{runs.length} datasets</span></div>{error?<ErrorState message={error} retry={refresh}/>:loading?<LoadingSkeleton/>:<RunTable runs={runs}/>}</Panel><p className="muted small-text">Archives and automated retention are not enabled. Saved originals remain on this computer until manually removed.</p></>;
}

