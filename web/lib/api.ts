"use client";
import {useEffect,useState} from "react";
export const API=process.env.NEXT_PUBLIC_API_BASE_URL||"http://127.0.0.1:8000";
export async function request<T>(path:string,init?:RequestInit):Promise<T>{
  const response=await fetch(API+path,{...init,signal:init?.signal||AbortSignal.timeout(30000)});
  const data=await response.json();
  if(!response.ok)throw Error(typeof data.detail==="string"?data.detail:"The request could not be completed. Check the selected settings.");
  return data;
}
export function useRemote<T>(path:string|null){
  const [data,setData]=useState<T|null>(null),[error,setError]=useState(""),[loading,setLoading]=useState(Boolean(path)),[version,setVersion]=useState(0);
  useEffect(()=>{if(!path)return;const controller=new AbortController();setLoading(true);setError("");
    request<T>(path,{signal:AbortSignal.any([controller.signal,AbortSignal.timeout(30000)])}).then(setData).catch(e=>{if(e.name!=="AbortError")setError(e.message)}).finally(()=>{if(!controller.signal.aborted)setLoading(false)});
    return()=>controller.abort();
  },[path,version]);
  return {data,error,loading,refresh:()=>setVersion(v=>v+1)};
}
export const readable=(value:unknown)=>value==null?"—":typeof value==="object"?JSON.stringify(value):String(value);
export const dateLabel=(value?:string)=>value?new Date(value).toLocaleString():"Unavailable";
export async function download(path:string,name:string){
  const response=await fetch(API+path,{signal:AbortSignal.timeout(120000)});
  if(!response.ok){const data=await response.json();throw Error(data.detail||"Export unavailable.")}
  const url=URL.createObjectURL(await response.blob()),anchor=document.createElement("a");
  anchor.href=url;anchor.download=name;anchor.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}

