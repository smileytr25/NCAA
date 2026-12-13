/** Identity header for a team or player page: mark, name, and one meta line. */
export default function EntityHeader({ media, eyebrow, title, meta, action }) {
    return <header className="entity-banner mt-5 flex flex-wrap items-center gap-x-5 gap-y-4">
        {media}
        <div className="min-w-0 flex-1">
            {eyebrow && <p className="mb-1 text-[13px] font-medium text-slate-400">{eyebrow}</p>}
            <h1 className="text-[2rem] font-semibold leading-[1.1] tracking-[-0.025em] text-slate-100 sm:text-[2.5rem]">{title}</h1>
            {meta && <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1.5 text-[14px] text-slate-400">{meta}</div>}
        </div>
        {action && <div className="flex shrink-0 flex-wrap gap-2">{action}</div>}
    </header>;
}
