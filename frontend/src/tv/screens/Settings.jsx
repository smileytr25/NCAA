/** About the TV app: how Watch with Pivot works and how to drive the app with the remote. */
import { ScreenTitle, TvLink } from "../ui";

const REMOTE = [
    ["Arrows", "Move between games, tabs, and buttons. Down past the last one scrolls the page."],
    ["OK", "Open what’s highlighted."],
    ["Back", "Go back a screen. From Home, it leaves Courtside."],
    ["Left edge", "Press left from the first column to open the menu."],
];

export default function Settings() {
    return <>
        <ScreenTitle title="Settings" caption="Courtside on the TV" />
        <section className="tv-panel">
            <h2 className="tv-heading court-slash">Watch with Pivot (Mac on)</h2>
            <p className="mt-2 max-w-[640px] text-[15px] leading-6 text-[var(--tv-muted)]">
                On a live or finished game that YouTube TV carries, <span className="font-semibold text-[var(--tv-text)]">Watch with Pivot</span> has
                your Mac open YouTube TV here, find the game, and start it (live games join live; finished ones play from the start),
                then slide Pivot out beside it. It takes about a minute. Games that haven’t tipped off don’t have it yet.
            </p>
            <TvLink to="/" autoFocus focusKey="settings:home" className="tv-button mt-5">Back to Home</TvLink>
        </section>
        <section className="tv-panel mt-5">
            <h2 className="tv-heading court-slash">Using the remote</h2>
            <dl className="mt-3 grid grid-cols-[120px_1fr] gap-x-6 gap-y-2.5 text-[15px]">
                {REMOTE.map(([key, text]) => <div key={key} className="contents"><dt className="font-semibold">{key}</dt><dd className="text-[var(--tv-muted)]">{text}</dd></div>)}
            </dl>
            <p className="mt-4 text-[13px] text-[var(--tv-dim)]">With your Mac on, Courtside on the TV runs from it, Watch with Pivot included. With the Mac off, it runs from Courtside’s site, with live scores straight from ESPN. Booklets, March Lab, and the AI companion are on the Mac.</p>
        </section>
    </>;
}
