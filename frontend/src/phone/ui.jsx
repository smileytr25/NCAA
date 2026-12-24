/** Building blocks for the phone screens: headers, game rows, segmented controls, and "Open on TV". */
import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ChevronLeft, Tv } from "lucide-react";
import { TeamMark } from "../components/ui";
import BannerArt from "../components/ui/BannerArt";
import { useTeamColors } from "../context/TeamColorsContext";
import { vizVars } from "../lib/matchupColors";
import { getData, sendData } from "../services/apiClient";
import { useScoreHealth } from "../tv/live";
import { gamePhase, leader, networks, statusText } from "../tv/tvGames";

export function Title({ title, sub, children }) {
    return <header className="ph-banner court-banner">
        <BannerArt />
        <h1 className="ph-title court-display">{title}</h1>
        {sub && <p className="ph-sub">{sub}</p>}
        {children}
    </header>;
}

/** When the scores were last checked, or a warning when they've fallen behind. */
export function ScoreStatus({ className = "" }) {
    const { problem, checked } = useScoreHealth();
    if (!problem && !checked) return null;
    return <p role="status" className={`flex items-center gap-2 text-[13px] ${problem ? "text-[var(--color-caution)]" : "text-[var(--ph-dim)]"} ${className}`}>
        <span aria-hidden="true" className={`h-1.5 w-1.5 flex-none rounded-full ${problem ? "bg-[var(--color-caution)]" : "bg-[var(--color-positive)]"}`} />
        {problem ? `${problem}${checked ? ` · last checked ${checked}` : ""}` : `Scores checked ${checked}`}
    </p>;
}

/** A sticky bar with Back, for screens you drill into. */
export function TopBar({ label = "Back", children }) {
    const navigate = useNavigate();
    return <div className="ph-topbar">
        <button type="button" className="ph-back" onClick={() => (window.history.length > 1 ? navigate(-1) : navigate("/"))}>
            <ChevronLeft aria-hidden="true" size={22} strokeWidth={2.4} />{label}
        </button>
        <span className="flex-1" />
        {children}
    </div>;
}

export function Section({ title, caption, action, children, className = "" }) {
    return <section className={`ph-section ${className}`}>
        {(title || action) && <div className="ph-section-head">
            <h2 className="ph-heading court-slash">{title}</h2>
            {action || (caption && <span className="ph-caption">{caption}</span>)}
        </div>}
        {children}
    </section>;
}

export function Logo({ name, src, size = 26, plate = false }) {
    const mark = <TeamMark name={name} src={src} size="h-full w-full" />;
    if (!plate) return <span className="inline-flex shrink-0" style={{ width: size, height: size }}>{mark}</span>;
    const inner = Math.round(size * 0.68);
    return <span className="ph-plate shrink-0" style={{ width: size, height: size }}><span className="inline-flex" style={{ width: inner, height: inner }}>{mark}</span></span>;
}

function TeamLine({ name, logo, rank, score, trailing }) {
    return <div className={`ph-team court-stripe ${trailing ? "ph-trailing" : ""}`}>
        <Logo name={name} src={logo} size={24} />
        <span className="ph-name">{rank ? <span className="ph-rank">{rank}</span> : null}{name}</span>
        {score != null && <span className="ph-score court-display">{score}</span>}
    </div>;
}

/** One game as a list row: status on the left, both teams and scores on the right. */
export function GameRow({ game }) {
    const phase = gamePhase(game);
    const ahead = leader(game);
    const [status, bottom] = statusText(game).split(" · ");  // "2nd half" over "3:11 left"
    const [, top, zone] = /^(.+ [AP]M) ([A-Z]{2,4})$/.exec(status) || [null, status, null];  // "7:30 PM" over "MST · ESPN"
    const below = [zone, networks(game)].filter(Boolean).join(" · ");
    const themes = useTeamColors();
    return <Link to={`/games/${encodeURIComponent(game.gameid)}`} className="ph-game ph-press" style={vizVars(game.away_team, game.home_team, themes)}>
        <div className={`ph-game-status ${phase === "live" ? "ph-live" : ""}`}>
            {phase === "live" && <span aria-hidden="true" className="ph-live-dot" />}
            {top}
            {bottom && <small className={phase === "live" ? "!text-[var(--ph-live)]" : ""}>{bottom}</small>}
            {below && <small>{below}</small>}
        </div>
        <div className="min-w-0">
            <TeamLine name={game.away_team} logo={game.away_logo} rank={game.away_rank} score={phase === "upcoming" ? null : game.away_points} trailing={phase === "final" && ahead === "home"} />
            <TeamLine name={game.home_team} logo={game.home_logo} rank={game.home_rank} score={phase === "upcoming" ? null : game.home_points} trailing={phase === "final" && ahead === "away"} />
        </div>
    </Link>;
}

export function GameList({ games }) {
    return <div className="ph-list">{games.map((game) => <GameRow key={game.gameid} game={game} />)}</div>;
}

/** A segmented control; ``options`` is ``[[value, label], …]``. */
export function Segmented({ label, value, onChange, options, className = "" }) {
    return <div role="tablist" aria-label={label} className={`ph-seg ${className}`}>
        {options.map(([key, text]) => <button key={key} type="button" role="tab" aria-selected={value === key} onClick={() => onChange(key)}>{text}</button>)}
    </div>;
}

export function ChanceBar({ away, className = "" }) {
    if (away == null) return null;
    return <div aria-hidden="true" className={`ph-chance ${className}`}>
        <span style={{ flexGrow: away, background: "var(--viz-away)" }} />
        <span style={{ flexGrow: 1 - away, background: "var(--viz-home)" }} />
    </div>;
}

export function Skeleton({ height = 120, className = "" }) {
    return <div aria-hidden="true" className={`ph-skeleton ${className}`} style={{ height }} />;
}

/** A centered message for an empty or failed screen; ``onRetry`` adds "Try again". */
export function Empty({ title, children, onRetry }) {
    return <div className="py-16 text-center">
        <p className="court-display text-[30px] uppercase">{title}</p>
        {children && <p className="mx-auto mt-2 max-w-[300px] text-[14.5px] leading-6 text-[var(--ph-muted)]">{children}</p>}
        {onRetry && <button type="button" className="ph-button ph-primary mt-5" onClick={onRetry}>Try again</button>}
    </div>;
}

export function Toast({ children }) {
    return children ? <div role="status" className="ph-toast">{children}</div> : null;
}

/**
 * "Open on TV": shown while Courtside is open on the TV (it checks in with the server every couple of seconds);
 * sends this page there.
 */
export function OpenOnTv({ path, label = "Open on TV" }) {
    const [online, setOnline] = useState(false);
    const [note, setNote] = useState(null);
    useEffect(() => {
        let active = true;
        const check = () => getData("/remote/tv", { t: Math.floor(Date.now() / 8000) }).then((data) => { if (active) setOnline(Boolean(data.online)); }).catch(() => {});
        check();
        const timer = setInterval(check, 8000);
        return () => { active = false; clearInterval(timer); };
    }, []);
    useEffect(() => {
        if (!note) return undefined;
        const timer = setTimeout(() => setNote(null), 3000);
        return () => clearTimeout(timer);
    }, [note]);
    if (!online) return null;
    const send = async () => {
        try {
            await sendData("/remote/tv", { body: { path } });
            setNote("Opening on your TV");
        } catch (error) { setNote(error.message); }
    };
    return <>
        <button type="button" className="ph-button" onClick={send}><Tv aria-hidden="true" size={18} />{label}</button>
        <Toast>{note}</Toast>
    </>;
}
