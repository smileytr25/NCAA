import { NavLink } from "react-router-dom";

export default function NavBar() {
    const links = [
        ["Home", "/"], ["Games", "/today"], ["Teams", "/teams"],
        ["Players", "/players"], ["Leaders", "/stats"],
        ["Rankings", "/rankings"], ["Conferences", "/conferences"],
        ["Bracket", "/bracketology"], ["Schedule", "/schedule"],
    ];
    return (
        <header className="sticky top-0 z-40 border-b border-white/10 bg-[#0c111b]/95 backdrop-blur-md">
            <nav className="mx-auto flex max-w-7xl flex-wrap items-center gap-x-6 gap-y-2 px-5 py-4 sm:px-8" aria-label="Main navigation">
                <NavLink to="/" className="mr-3 flex items-center gap-2 text-base font-black tracking-tight text-white">
                    <span className="flex h-8 w-8 items-center justify-center rounded-md bg-[#e4ba73] text-[#0c111b]">N</span>
                    COURTSIDE<span className="text-[#e4ba73]">.</span>
                </NavLink>
                <div className="flex flex-1 items-center gap-5 overflow-x-auto py-1 text-sm whitespace-nowrap [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
                    {links.map(([label, to]) => (
                        <NavLink key={to} to={to} end={to === "/"} className={({ isActive }) => `font-medium transition hover:text-white ${isActive ? "text-[#e4ba73]" : "text-slate-400"}`}>{label}</NavLink>
                    ))}
                </div>
            </nav>
        </header>
    );
}
