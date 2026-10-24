export default function HeroSection() {
    return (
        <section className="relative isolate mx-auto w-full max-w-6xl px-6 pb-10 pt-16 sm:px-8 sm:pt-20">
            <div className="pointer-events-none absolute -right-40 -top-32 -z-10 h-96 w-96 rounded-full bg-[#9fe2bf]/10 blur-3xl"></div>
            <div className="pointer-events-none absolute -left-48 top-72 -z-10 h-80 w-80 rounded-full bg-blue-500/10 blur-3xl"></div>
            <div className="max-w-3xl">
                <p className="inline-flex items-center gap-2 text-sm font-medium uppercase tracking-[0.2em] text-[#9fe2bf]">
                    <span className="h-2 w-2 rounded-full bg-[#9fe2bf] shadow-[0_0_14px_#9fe2bf]"></span>
                    NCAA analytics
                </p>
                <h1 className="mt-6 text-5xl font-semibold tracking-[-0.04em] text-white sm:text-7xl">
                    See the game before it happens.
                </h1>
                <p className="mt-6 max-w-2xl text-lg leading-8 text-slate-400 sm:text-xl">
                    A clearer way to explore college basketball. Compare teams,
                    understand matchups, and turn a mountain of data into a better
                    read on every game.
                </p>
                <div className="mt-10 flex flex-col gap-4 sm:flex-row">
                    <a href="/teams" className="rounded-lg bg-[#9fe2bf] px-5 py-3 text-center text-sm font-semibold text-[#0b1220] transition-colors hover:bg-[#b7e4c7]">
                        Explore the data
                    </a>
                    <a href="/rankings" className="rounded-lg border border-slate-700 px-5 py-3 text-center text-sm font-semibold text-slate-200 transition-colors hover:border-slate-500 hover:bg-white/5">
                        View rankings
                    </a>
                </div>
            </div>
        </section>
    )
}
