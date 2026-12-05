"use client";
import Link from "next/link";
import {ArrowUpRight,FileSpreadsheet} from "lucide-react";
import {Run} from "@/lib/types";
import {dateLabel} from "@/lib/api";
import {StatusBadge,EmptyState} from "./common";
export default function RunTable({runs}:{runs:Run[]}){
 if(!runs.length)return <EmptyState title="No saved runs yet">Upload a dataset to begin a traceable cleaning run.</EmptyState>;
 return <div className="table-scroll"><table><caption className="sr-only">Saved cleaning runs</caption><thead><tr><th>Dataset / run</th><th>Status</th><th>Quality</th><th>Rows</th><th>Updated</th><th><span className="sr-only">Actions</span></th></tr></thead><tbody>{runs.map(run=><tr key={run.id}><td><Link href={"/runs/"+run.id} className="dataset-link"><span className="file-icon"><FileSpreadsheet size={17}/></span><span><b>{run.original_filename}</b><small>{run.id.slice(0,8)} · {run.column_count} columns</small></span></Link></td><td><StatusBadge status={run.display_status}/></td><td>{run.quality_score==null?<span className="muted">Unavailable</span>:<div className="inline-score"><b>{run.quality_score}%</b><progress max={100} value={run.quality_score} aria-label={run.original_filename+" quality score"}/></div>}</td><td className="tabular">{run.row_count.toLocaleString()}</td><td className="small-text">{dateLabel(run.updated_at||run.created_at)}</td><td><Link className="icon-link" href={"/runs/"+run.id} aria-label={"Open "+run.original_filename}><ArrowUpRight size={17}/></Link></td></tr>)}</tbody></table></div>;
}

