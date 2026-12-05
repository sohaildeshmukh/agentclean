"use client";
import {useState} from "react";
import {Send,MessageSquare} from "lucide-react";
import {Button} from "@/components/ui/button";
import {Profile} from "@/lib/types";
import {request} from "@/lib/api";
export default function ChatComposer({profile,onGoal}:{profile:Profile;onGoal:(goal:string)=>void}){
 const [messages,setMessages]=useState<{role:string;content:string;goal?:string}[]>([]),[text,setText]=useState(""),[busy,setBusy]=useState(false);
 async function send(event:React.FormEvent){event.preventDefault();if(!text.trim())return;const value=text;setText("");setBusy(true);setMessages(items=>[...items,{role:"user",content:value}]);try{const data=await request<{reply:string;suggested_goal?:string}>("/api/chat",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({message:value,profile_summary:{rows:profile.rows,columns:profile.columns,missing_cells:profile.missing_cells,duplicate_rows:profile.duplicate_rows}})});setMessages(items=>[...items,{role:"assistant",content:data.reply,goal:data.suggested_goal}])}catch(e){setMessages(items=>[...items,{role:"assistant",content:(e as Error).message}])}finally{setBusy(false)}}
 return <section className="chat-panel"><div className="panel-heading"><h2><MessageSquare size={16}/>Dataset helper</h2><span className="tiny-label">LOCAL GUIDED MODE</span></div><p className="small-text muted">Ask about the profile, cleaning settings or exports. The helper suggests goals; it cannot undo or execute transformations.</p><div className="chat-messages" aria-live="polite">{messages.map((m,i)=><div className={"chat-message "+m.role} key={i}><b>{m.role==="user"?"You":"AgentClean helper"}</b><p>{m.content}</p>{m.goal&&<button className="text-link" onClick={()=>onGoal(m.goal!)}>Use suggested goal</button>}</div>)}</div><form onSubmit={send} className="chat-form"><input aria-label="Message to dataset helper" placeholder="Ask about missing values or a cleaning setting…" value={text} maxLength={1200} onChange={e=>setText(e.target.value)}/><Button type="submit" size="icon" disabled={busy||!text.trim()} aria-label="Send message">{busy?<span className="small-text">…</span>:<Send size={16}/>}</Button></form></section>;
}

