export default function DataState({ loading, error, empty, children }) {
    if (loading) return <div className="rounded-xl border border-white/10 bg-white/[0.03] px-5 py-12 text-center text-sm text-slate-400">Loading data…</div>;
    if (error) return <div role="alert" className="rounded-xl border border-rose-500/30 bg-rose-500/5 px-5 py-8 text-sm text-rose-200">{error}</div>;
    if (empty) return <div className="rounded-xl border border-white/10 bg-white/[0.03] px-5 py-10 text-center text-sm text-slate-400">{empty}</div>;
    return children;
}
