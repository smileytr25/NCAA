import NavBar from "../NavBar";
import SiteFooter from "../SiteFooter";

export default function PageShell({ children, wide = false }) {
    return <div className="court-shell flex min-h-screen flex-col bg-canvas text-slate-100">
        <a href="#main-content" className="skip-link">Skip to content</a>
        <NavBar />
        <div className="court-body">
            <main id="main-content" tabIndex={-1} className={`app-main mx-auto w-full min-w-0 flex-1 px-4 pb-20 pt-6 outline-none sm:px-6 sm:pt-10 lg:px-8 ${wide ? "max-w-[1440px]" : "max-w-[1280px]"}`}>{children}</main>
            <SiteFooter />
        </div>
    </div>;
}
