import {Suspense} from "react";
import NewRun from "@/components/workbench/new-run";
import {LoadingSkeleton} from "@/components/workbench/common";
export default function Page(){return <Suspense fallback={<LoadingSkeleton/>}><NewRun/></Suspense>}

