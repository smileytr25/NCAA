export default function FeatureCard({ number, title, description }) {
    return (
        <article className="bg-[#0d1726]/95 p-6">
            <p className="text-sm font-medium text-[#9fe2bf]">{number}</p>
            <h2 className="mt-5 text-lg font-semibold text-white">{title}</h2>
            <p className="mt-3 text-sm leading-6 text-slate-400">{description}</p>
        </article>
    )
}
