import { Link } from "react-router-dom";
import { PRIMARY_NAV, SECONDARY_NAV } from "../config/navigation";

export default function SiteFooter() {
    return <footer className="border-t border-line">
        <div className="mx-auto flex max-w-[1280px] flex-col gap-6 px-4 py-10 sm:px-6 md:flex-row md:items-start md:justify-between lg:px-8">
            <div className="max-w-xs">
                <p className="text-[15px] font-semibold tracking-[-0.01em] text-slate-100">Courtside</p>
                <p className="mt-2 text-[13px] leading-5 text-slate-500">College basketball scores, ratings, and forecasts, seen as of any day of the season.</p>
            </div>
            <nav aria-label="Footer" className="grid grid-cols-2 gap-x-10 gap-y-2 text-[13px] sm:grid-cols-3">
                {[...PRIMARY_NAV, ...SECONDARY_NAV, ["Settings", "/settings"]].map(([label, to]) => <Link key={to} to={to} className="link-quiet">{label}</Link>)}
            </nav>
        </div>
    </footer>;
}
