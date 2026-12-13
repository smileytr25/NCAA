import BannerArt from "./BannerArt";

export default function PageHeading({ eyebrow, title, description, action, children }) {
    return <header className="page-banner mb-8 flex flex-col justify-between gap-5 sm:mb-10 md:flex-row md:items-end">
        <BannerArt/>
        <div className="min-w-0 max-w-3xl">
            {eyebrow && <p className="eyebrow mb-2">{eyebrow}</p>}
            <h1 className="text-[2rem] font-semibold leading-[1.1] tracking-[-0.025em] text-slate-100 sm:text-[2.5rem]">{title}</h1>
            {description && <p className="mt-3 max-w-2xl text-[15px] leading-6 text-slate-400 sm:text-base sm:leading-7">{description}</p>}
            {children}
        </div>
        {action && <div className="flex shrink-0 flex-wrap items-center gap-2">{action}</div>}
    </header>;
}
