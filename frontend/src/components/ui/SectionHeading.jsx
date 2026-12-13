import { ChevronRight } from "lucide-react";
import { Link } from "react-router-dom";

export default function SectionHeading({ title, caption, link, linkText = "See all", action, as: Heading = "h2" }) {
    return <div className="section-heading mb-4 flex flex-wrap items-end justify-between gap-x-4 gap-y-2">
        <div className="min-w-0">
            <Heading className="text-xl font-semibold tracking-[-0.015em] text-slate-100">{title}</Heading>
            {caption && <p className="mt-1 text-sm leading-6 text-slate-400">{caption}</p>}
        </div>
        {action}
        {link && <Link className="group inline-flex h-8 shrink-0 items-center gap-0.5 text-sm font-medium text-accent transition-colors hover:text-accent-hover" to={link}>{linkText}<ChevronRight aria-hidden="true" size={16} strokeWidth={2} className="transition-transform group-hover:translate-x-0.5" /></Link>}
    </div>;
}
