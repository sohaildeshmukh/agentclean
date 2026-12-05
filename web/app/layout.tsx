import type {Metadata} from "next";
import "./globals.css";
import AppShell from "@/components/workbench/app-shell";
import {TooltipProvider} from "@/components/ui/tooltip";
export const metadata:Metadata={title:"AgentClean | Data Workbench",description:"Transparent data standardization, validation and analysis"};
export default function RootLayout({children}:Readonly<{children:React.ReactNode}>){
 return <html lang="en"><body><a href="#main-content" className="skip-link">Skip to content</a><TooltipProvider><AppShell>{children}</AppShell></TooltipProvider></body></html>;
}

