import { ChevronRight } from "lucide-react";

export default function Methodology({ children }) {
    return <details className="disclosure mb-5 rounded-xl border border-line px-4">
        <summary className="flex min-h-11 cursor-pointer items-center gap-2 text-sm font-semibold text-slate-200">
            <ChevronRight aria-hidden="true" size={16} className="disclosure-chevron" />
            How is this calculated?
        </summary>
        <div className="max-w-prose space-y-2 pb-4 text-sm leading-6 text-slate-300">{children}</div>
    </details>;
}
