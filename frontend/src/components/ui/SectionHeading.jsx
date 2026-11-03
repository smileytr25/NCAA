import { Link } from "react-router-dom";

export default function SectionHeading({ title, caption, link, linkText = "View all" }) {
    return <div className="mb-4 flex flex-wrap items-end justify-between gap-x-4 gap-y-2"><div><h2 className="text-xl font-semibold tracking-tight text-white">{title}</h2>{caption && <p className="mt-1 text-sm leading-6 text-slate-400">{caption}</p>}</div>{link && <Link className="shrink-0 text-sm font-medium text-accent hover:text-accent-hover" to={link}>{linkText} →</Link>}</div>;
}
