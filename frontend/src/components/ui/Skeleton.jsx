export function Skeleton({ className = "" }) {
    return <span aria-hidden="true" className={`skeleton block ${className}`} />;
}

/** Placeholder game cards at the real card's geometry. */
export function SkeletonCards({ count = 6, className = "grid gap-3 sm:grid-cols-2 xl:grid-cols-3" }) {
    return <div className={className} aria-hidden="true">
        {Array.from({ length: count }, (_, index) => <div key={index} className="card p-4">
            <Skeleton className="h-3 w-24" />
            {[0, 1].map((row) => <div key={row} className="mt-4 flex items-center gap-3"><Skeleton className="h-7 w-7 rounded-full" /><Skeleton className="h-3.5 flex-1" /><Skeleton className="h-5 w-8" /></div>)}
            <Skeleton className="mt-5 h-3 w-32" />
        </div>)}
    </div>;
}

/** Placeholder list or table rows. */
export function SkeletonRows({ rows = 6 }) {
    return <div className="card overflow-hidden" aria-hidden="true">
        {Array.from({ length: rows }, (_, index) => <div key={index} className="flex items-center gap-3 px-4 py-3.5" style={{ boxShadow: index ? "inset 0 1px 0 var(--color-line)" : undefined }}>
            <Skeleton className="h-8 w-8 rounded-full" />
            <div className="flex-1 space-y-2"><Skeleton className="h-3 w-2/5" /><Skeleton className="h-2.5 w-1/4" /></div>
            <Skeleton className="h-4 w-10" />
        </div>)}
    </div>;
}
