import FeatureCard from "./FeatureCard"

const features = [
    { number: "01", title: "One clear view", description: "Bring schedules, team performance, player production, and rankings into one place." },
    { number: "02", title: "Built for comparison", description: "Find the details behind the score and understand what makes each matchup different." },
    { number: "03", title: "Ready for the next game", description: "Follow the season as it unfolds with data that stays current and useful." },
]

export default function FeatureGrid() {
    return (
        <section className="w-full pb-12">
            <div className="mx-auto w-full max-w-6xl px-6 sm:px-8">
            <div className="grid gap-px overflow-hidden rounded-xl border border-slate-800 bg-slate-800 md:grid-cols-3">
                {features.map((feature) => <FeatureCard key={feature.number} {...feature} />)}
            </div>
            </div>
        </section>
    )
}
