import NavBar from "../NavBar";
import SiteFooter from "../SiteFooter";

export default function PageShell({ children }) {
    return <div className="min-h-screen bg-[#0c111b] text-slate-100"><NavBar /><main className="mx-auto w-full max-w-7xl px-5 pb-20 pt-10 sm:px-8 sm:pt-14">{children}</main><SiteFooter /></div>;
}
