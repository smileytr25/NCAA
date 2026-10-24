function LoadingOverlay() {
    return (
        <div role="status" aria-live="polite" className="fixed inset-0 z-50 flex items-center justify-center bg-[#0c111b]/80 px-6 backdrop-blur-sm">
            <div className="flex w-full max-w-xs flex-col items-center rounded-xl border border-white/15 bg-[#141c2a] px-8 py-7 text-center shadow-2xl shadow-black/40">
                <div className="h-9 w-9 animate-spin rounded-full border-[3px] border-slate-700 border-t-[#e4ba73] motion-reduce:animate-none" aria-hidden="true"></div>
                <p className="mt-5 text-sm font-medium text-white">Loading the slate</p>
                <p className="mt-1 text-xs text-slate-400">Gathering games and performances</p>
            </div>
        </div>
    );
}

export default LoadingOverlay;
