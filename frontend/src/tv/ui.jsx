/** Building blocks for the TV screens: focusable tiles, rows, tabs, the game tile, and loading/empty states. */
import { useEffect, useRef } from "react";
import { Link } from "react-router-dom";
import { TeamMark } from "../components/ui";
import BannerArt from "../components/ui/BannerArt";
import { useTeamColors } from "../context/TeamColorsContext";
import { vizVars } from "../lib/matchupColors";
import { useScoreHealth } from "./live";
import BallMark from "./BallMark";
import { gamePhase, leader, networks, statusText } from "./tvGames";

/** A link that's a stop for the remote. ``focusKey`` lets Back return focus to it. */
export function TvLink({ to, focusKey, className = "", autoFocus, children, ...rest }) {
    return <Link to={to} className={`tv-focusable ${className}`} data-focus-key={focusKey || to} data-autofocus={autoFocus ? "" : undefined} {...rest}>{children}</Link>;
}

export function TvButton({ primary, className = "", focusKey, autoFocus, children, ...rest }) {
    return <button type="button" className={`tv-button tv-focusable ${primary ? "tv-primary" : ""} ${className}`}
        data-focus-key={focusKey} data-autofocus={autoFocus ? "" : undefined} {...rest}>{children}</button>;
}

/** A titled, side-scrolling row of tiles. */
export function Row({ title, caption, children, className = "" }) {
    return <section className={`tv-row ${className}`}>
        <div className="tv-row-head"><h2 className="tv-heading court-slash">{title}</h2>{caption && <span className="tv-caption">{caption}</span>}</div>
        <div className="tv-row-scroller" data-row-scroll>{children}</div>
    </section>;
}

export function ScreenTitle({ eyebrow, title, caption, children }) {
    return <header className="tv-banner court-banner flex items-end justify-between gap-6 pr-[150px]">
        <BannerArt />
        <div className="min-w-0">
            {eyebrow && <p className="tv-eyebrow mb-2">{eyebrow}</p>}
            <h1 className="tv-title court-display">{title}</h1>
            {caption && <p className="mt-1.5 text-[15px] text-[var(--tv-muted)]">{caption}</p>}
        </div>
        {children}
    </header>;
}

/** When the scores were last checked, or a warning when they've fallen behind. */
export function ScoreStatus({ className = "" }) {
    const { problem, checked } = useScoreHealth();
    if (!problem && !checked) return null;
    return <p role="status" className={`flex items-center gap-2 text-[13px] ${problem ? "text-[var(--color-caution)]" : "text-[var(--tv-dim)]"} ${className}`}>
        <span aria-hidden="true" className={`h-[7px] w-[7px] flex-none rounded-full ${problem ? "bg-[var(--color-caution)]" : "bg-[var(--color-positive)]"}`} />
        {problem ? `${problem}${checked ? ` · last checked ${checked}` : ""}` : `Scores checked ${checked}`}
    </p>;
}

/**
 * Tabs that switch as focus moves across them (the TV pattern: no need to press OK). ``options`` is
 * ``[[value, label], …]``.
 */
export function Tabs({ label, value, onChange, options, className = "", focusPrefix = "tab" }) {
    return <div role="tablist" aria-label={label} className={`tv-tabs ${className}`}>
        {options.map(([key, text]) => <button key={key} type="button" role="tab" aria-selected={value === key}
            className="tv-tab tv-focusable" data-focus-key={`${focusPrefix}:${key}`} data-autofocus={value === key ? "" : undefined}
            onFocus={() => value !== key && onChange(key)} onClick={() => onChange(key)}>{text}</button>)}
    </div>;
}

export function LiveDot() {
    return <span aria-hidden="true" className="tv-live-dot" />;
}

export function Logo({ name, src, size = 28, plate = false }) {
    const mark = <TeamMark name={name} src={src} size="h-full w-full" />;
    if (!plate) return <span className="inline-flex shrink-0" style={{ width: size, height: size }}>{mark}</span>;
    const inner = Math.round(size * 0.68);
    return <span className="tv-logo-plate shrink-0" style={{ width: size, height: size }}>
        <span className="inline-flex" style={{ width: inner, height: inner }}>{mark}</span>
    </span>;
}

function TileTeam({ name, logo, rank, score, trailing }) {
    return <div className={`tv-game-team court-stripe ${trailing ? "tv-trailing" : ""}`}>
        <Logo name={name} src={logo} size={28} />
        <span className="tv-name">{rank ? <span className="tv-rank">{rank}</span> : null}{name}</span>
        {score != null && <span className="tv-score court-display">{score}</span>}
    </div>;
}

/** One game as a tile: status and network on top, then each team with its score. Opens the game. */
export function GameTile({ game, focusKey }) {
    const phase = gamePhase(game);
    const ahead = leader(game);
    const network = networks(game);
    const themes = useTeamColors();
    return <TvLink to={`/games/${encodeURIComponent(game.gameid)}`} focusKey={focusKey || `game:${game.gameid}`} className="tv-card tv-game"
        style={vizVars(game.away_team, game.home_team, themes)} data-live={phase === "live"}
        aria-label={`${game.away_team} at ${game.home_team}, ${statusText(game)}`}>
        <div className="tv-game-status">
            <span className={`inline-flex items-center gap-2 ${phase === "live" ? "tv-live-text" : ""}`}>{phase === "live" && <LiveDot />}{statusText(game)}</span>
            {network && <span className="tv-network">{network}</span>}
        </div>
        <TileTeam name={game.away_team} logo={game.away_logo} rank={game.away_rank} score={phase === "upcoming" ? null : game.away_points} trailing={phase === "final" && ahead === "home"} />
        <TileTeam name={game.home_team} logo={game.home_logo} rank={game.home_rank} score={phase === "upcoming" ? null : game.home_points} trailing={phase === "final" && ahead === "away"} />
    </TvLink>;
}

/** Away's chance in its color, home's in its, as one bar. */
export function ChanceBar({ away, className = "" }) {
    if (away == null) return null;
    return <div aria-hidden="true" className={`tv-chance ${className}`}>
        <span style={{ flexGrow: away, background: "var(--viz-away)" }} />
        <span style={{ flexGrow: 1 - away, background: "var(--viz-home)" }} />
    </div>;
}

export function Skeleton({ width = "100%", height = 120, className = "" }) {
    return <div aria-hidden="true" className={`tv-skeleton ${className}`} style={{ width, height }} />;
}

export function SkeletonRow({ count = 4, width = 262, height = 128 }) {
    return <div className="tv-row-scroller">{Array.from({ length: count }, (_, i) => <Skeleton key={i} width={width} height={height} className="flex-none" />)}</div>;
}

/** A centered message for an empty or failed screen; ``onRetry`` adds "Try again", ``action`` any other button. */
export function Message({ title, children, action, onRetry }) {
    return <div className="flex flex-col items-center justify-center py-20 text-center">
        <p className="court-display text-[34px] uppercase">{title}</p>
        {children && <p className="mt-3 max-w-[460px] text-[15px] leading-6 text-[var(--tv-muted)]">{children}</p>}
        {onRetry && <div className="mt-6"><TvButton primary autoFocus focusKey="retry" onClick={onRetry}>Try again</TvButton></div>}
        {action && <div className="mt-6">{action}</div>}
    </div>;
}

/**
 * Watch with Pivot's "your Mac isn't there" prompt (useWatch): what to do, while it keeps looking for the Mac.
 * Everything behind it is inert, so the remote stays on Cancel; Back on the remote also leaves the screen.
 */
export function MacPrompt({ prompt, onCancel }) {
    const button = useRef(null);
    useEffect(() => {
        if (!prompt) return undefined;
        const behind = [...document.querySelectorAll(".tv-main, .tv-rail")];
        const before = document.activeElement;
        behind.forEach((element) => { element.inert = true; });
        button.current?.focus();
        return () => {
            behind.forEach((element) => { element.inert = false; });
            before?.focus?.({ preventScroll: true });
        };
    }, [prompt]);
    if (!prompt) return null;
    return <div role="alertdialog" aria-labelledby="mac-prompt-title" className="fixed inset-0 z-40 flex items-center justify-center bg-black/75">
        <div className="tv-panel w-[560px] px-10 py-9 text-center shadow-2xl">
            <BallMark size={56} className="mx-auto mb-6 animate-pulse" />
            <h2 id="mac-prompt-title" className="court-display text-[36px] uppercase">{prompt.title}</h2>
            <p className="mx-auto mt-3 max-w-[440px] text-[16px] leading-7 text-[var(--tv-muted)]">{prompt.body}</p>
            <p className="mt-5 text-[13px] font-semibold text-[var(--tv-dim)]">Looking for your Mac…</p>
            <button ref={button} type="button" onClick={onCancel} className="tv-button tv-focusable mt-6" data-focus-key="mac-prompt:cancel">Cancel</button>
        </div>
    </div>;
}
