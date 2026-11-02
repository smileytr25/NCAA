import { NavLink } from "react-router-dom";

export default function TeamSections({ team }) {
    const base = `/teams/${encodeURIComponent(team)}`;
    return <nav aria-label="Team sections" className="mt-5 flex flex-wrap gap-x-6 gap-y-3 border-b border-white/10 pb-3 text-sm">
        {[[base, "Overview"], [`${base}/analytics`, "Advanced analytics"], [`${base}/transition`, "Season transition"]].map(([to, label]) =>
            <NavLink key={to} to={to} end className={({ isActive }) => isActive ? "font-medium text-[#e4ba73]" : "text-slate-400 hover:text-white"}>{label}</NavLink>)}
    </nav>;
}
