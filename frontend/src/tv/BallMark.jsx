/** The ball beside the Courtside name, as in the desktop's header. Shared by the TV and phone apps. */
export default function BallMark({ size = 28, className = "" }) {
    return <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true" className={`flex-none text-[var(--color-accent)] ${className}`} fill="currentColor">
        <circle cx="16" cy="16" r="15" />
        <path stroke="var(--color-on-accent)" strokeWidth="2" fill="none" transform="rotate(-38 16 16)" d="M16 1v30M1 16h30M6 5q12 11 0 22M26 5q-12 11 0 22" />
    </svg>;
}
