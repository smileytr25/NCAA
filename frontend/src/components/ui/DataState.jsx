import { CircleAlert } from "lucide-react";
import { SkeletonRows } from "./Skeleton";

export function EmptyState({ title, children, action, className = "" }) {
    return <div className={`empty-panel flex flex-col items-center rounded-2xl px-6 py-14 text-center ${className}`} style={{ boxShadow: "inset 0 0 0 1px var(--color-line)" }}>
        {title && <p className="text-base font-semibold text-slate-100">{title}</p>}
        {children && <div className={`max-w-md text-sm leading-6 text-slate-400 ${title ? "mt-2" : ""}`}>{children}</div>}
        {action && <div className="mt-5">{action}</div>}
    </div>;
}

export function ErrorState({ children }) {
    return <div role="alert" className="callout callout-error"><CircleAlert aria-hidden="true" size={18} strokeWidth={2} /><div>{children}</div></div>;
}

export default function DataState({ loading, error, empty, skeleton, children, loadingMessage, onRetry }) {
    if (loading) return <div role="status" aria-live="polite" aria-label={loadingMessage || "Loading"}>{loadingMessage && <p className="mb-4 text-sm text-slate-300">{loadingMessage}</p>}{skeleton || <SkeletonRows />}<span className="sr-only">Loading data…</span></div>;
    if (error) return <ErrorState>{error}{onRetry && <button type="button" className="btn btn-secondary btn-sm mt-3 block" onClick={onRetry}>Try again</button>}</ErrorState>;
    if (empty) return <EmptyState>{empty}</EmptyState>;
    return children;
}
