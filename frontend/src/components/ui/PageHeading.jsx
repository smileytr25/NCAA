export default function PageHeading({ eyebrow, title, description, action }) {
    return <div className="mb-9 flex flex-col justify-between gap-5 border-b border-white/10 pb-7 md:flex-row md:items-end"><div>{eyebrow && <p className="mb-3 text-xs font-semibold uppercase tracking-[0.22em] text-[#e4ba73]">{eyebrow}</p>}<h1 className="text-4xl font-semibold tracking-tight text-white sm:text-5xl">{title}</h1>{description && <p className="mt-3 max-w-2xl text-sm leading-6 text-slate-400 sm:text-base">{description}</p>}</div>{action}</div>;
}
