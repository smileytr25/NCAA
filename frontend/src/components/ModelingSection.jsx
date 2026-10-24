const distributionBars = [24, 38, 57, 76, 91, 100, 86, 64, 42, 27, 16]

export default function ModelingSection() {
    return (
        <section className="flex min-h-screen snap-start items-center px-6 py-24 sm:px-8">
            <div className="mx-auto grid max-w-6xl items-center gap-16 lg:grid-cols-[1fr_0.9fr]">
                <div>
                    <p className="text-sm font-medium uppercase tracking-[0.2em] text-[#9fe2bf]">
                        From data to decisions
                    </p>
                    <h2 className="mt-5 max-w-2xl text-4xl font-semibold tracking-[-0.03em] text-white sm:text-5xl">
                        Model the game, not just the score.
                    </h2>
                    <p className="mt-6 max-w-xl text-lg leading-8 text-slate-400">
                        Machine learning turns team and player context into a range of
                        possible outcomes. Instead of one fragile prediction, see the
                        point distribution and the uncertainty behind it.
                    </p>
                    <p className="mt-4 max-w-xl text-base leading-7 text-slate-500">
                        Use probabilistic modeling to compare matchup edges, evaluate
                        tournament paths, and understand what changes when March Madness
                        raises the stakes.
                    </p>
                    <a
                        href="https://github.com/smileytr25/NCAA"
                        className="mt-8 inline-flex items-center gap-3 text-sm font-semibold text-slate-200 transition-colors hover:text-[#9fe2bf]"
                    >
                        <svg aria-hidden="true" className="h-5 w-5 fill-current" viewBox="0 0 24 24">
                            <path d="M12 .5a12 12 0 0 0-3.79 23.39c.6.11.82-.26.82-.58v-2.03c-3.34.73-4.04-1.61-4.04-1.61-.55-1.39-1.34-1.76-1.34-1.76-1.09-.75.08-.74.08-.74 1.2.08 1.83 1.23 1.83 1.23 1.07 1.83 2.8 1.3 3.48.99.11-.77.42-1.3.76-1.6-2.67-.3-5.47-1.34-5.47-5.95 0-1.31.47-2.38 1.23-3.22-.12-.3-.53-1.52.12-3.18 0 0 1-.32 3.3 1.23a11.5 11.5 0 0 1 6 0c2.3-1.55 3.3-1.23 3.3-1.23.65 1.66.24 2.88.12 3.18.76.84 1.23 1.91 1.23 3.22 0 4.62-2.8 5.65-5.48 5.94.43.37.81 1.1.81 2.22v3.28c0 .32.22.7.83.58A12 12 0 0 0 12 .5Z" />
                        </svg>
                        Contribute to the project
                    </a>
                </div>

                <div className="rounded-2xl border border-slate-800 bg-[#0d1726]/80 p-5 shadow-2xl shadow-black/20 sm:p-7">
                    <div className="flex items-start justify-between">
                        <div>
                            <p className="text-sm font-medium text-slate-300">Projected point margin</p>
                            <p className="mt-2 text-3xl font-semibold text-white">+6.4</p>
                        </div>
                        <span className="rounded-full border border-[#9fe2bf]/30 bg-[#9fe2bf]/10 px-3 py-1 text-xs font-medium text-[#9fe2bf]">
                            80% interval
                        </span>
                    </div>

                    <div className="mt-10 flex h-48 items-end gap-2 border-b border-l border-slate-700 px-3 pb-3 pt-4">
                        {distributionBars.map((height, index) => (
                            <div
                                key={index}
                                className="flex-1 rounded-t-sm bg-gradient-to-t from-[#4d9f77] to-[#b7e4c7] opacity-80 transition-opacity hover:opacity-100"
                                style={{ height: `${height}%` }}
                            ></div>
                        ))}
                    </div>
                    <div className="mt-3 flex justify-between pl-3 text-xs text-slate-500">
                        <span>-8</span>
                        <span>Predicted margin</span>
                        <span>+20</span>
                    </div>

                    <div className="mt-8 grid grid-cols-3 gap-3 border-t border-slate-800 pt-5 text-xs">
                        <div>
                            <p className="text-slate-500">Win probability</p>
                            <p className="mt-1 text-sm font-semibold text-white">68.2%</p>
                        </div>
                        <div>
                            <p className="text-slate-500">Expected total</p>
                            <p className="mt-1 text-sm font-semibold text-white">148.7</p>
                        </div>
                        <div>
                            <p className="text-slate-500">Model confidence</p>
                            <p className="mt-1 text-sm font-semibold text-[#9fe2bf]">High</p>
                        </div>
                    </div>
                </div>
            </div>
        </section>
    )
}
