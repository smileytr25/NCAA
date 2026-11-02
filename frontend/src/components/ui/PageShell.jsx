import NavBar from "../NavBar";
import SiteFooter from "../SiteFooter";

export default function PageShell({ children }) {
    return <div className="flex min-h-screen flex-col bg-[#0c111b] text-slate-100"><a href="#main-content" className="skip-link">Skip to content</a><NavBar /><main id="main-content" tabIndex={-1} className="mx-auto w-full min-w-0 max-w-7xl flex-1 px-4 pb-16 pt-8 outline-none sm:px-8 sm:pb-20 sm:pt-12">{children}</main><SiteFooter /></div>;
}
