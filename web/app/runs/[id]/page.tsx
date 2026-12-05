import RunWorkspace from "@/components/workbench/run-workspace";
export default async function Page({params,searchParams}:{params:Promise<{id:string}>;searchParams:Promise<{tab?:string}>}){
 const {id}=await params;const query=await searchParams;
 return <RunWorkspace id={id} initialTab={query.tab==="report"?"report":"review"}/>;
}

