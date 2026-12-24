import { ChevronLeft } from "lucide-react";
import { Link } from "react-router-dom";

export default function BackLink({ to, children }) {
    return <Link to={to} className="-ml-1 inline-flex min-h-9 items-center gap-1 rounded-full pl-1 pr-3 text-sm font-medium text-slate-400 transition-colors hover:bg-white/5 hover:text-slate-100">
        <ChevronLeft aria-hidden="true" size={17} strokeWidth={2} />{children}
    </Link>;
}
