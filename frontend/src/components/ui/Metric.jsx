export default function Metric({ label, value, detail }) {
    return <div className="rounded-xl border border-white/10 bg-[#141c2a] p-5"><p className="text-xs font-medium uppercase tracking-[0.15em] text-slate-500">{label}</p><p className="mt-2 text-3xl font-semibold tabular-nums tracking-tight text-white">{value ?? "—"}</p>{detail && <p className="mt-1 text-xs text-slate-500">{detail}</p>}</div>;
}
