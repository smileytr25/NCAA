import { NavLink } from "react-router-dom";

export default function TeamSections({ team }) {
    const base = `/teams/${encodeURIComponent(team)}`;
    return <nav aria-label="Team sections" className="mb-2 mt-5 flex gap-1 overflow-x-auto border-b border-white/10 text-sm">
        {[[base, "Overview"], [`${base}/analytics`, "Advanced analytics"], [`${base}/transition`, "Season transition"]].map(([to, label]) =>
            <NavLink key={to} to={to} end className={({ isActive }) => `shrink-0 border-b-2 px-3 py-3 transition-colors ${isActive ? "border-[#e4ba73] font-medium text-[#e4ba73]" : "border-transparent text-slate-400 hover:text-white"}`}>{label}</NavLink>)}
    </nav>;
}
