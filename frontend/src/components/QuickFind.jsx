import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Link, useNavigate } from "react-router-dom";
import { ArrowUpRight, Search, X } from "lucide-react";
import { NAV_LINKS } from "../config/navigation";
import { useApi } from "../hooks/useApi";
import { PlayerPortrait, TeamMark } from "./ui/Media";

function Finder({ close, icons }) {
    const dialog = useRef(null);
    const navigate = useNavigate();
    const [input, setInput] = useState("");
    const [query, setQuery] = useState("");
    const [index, setIndex] = useState(0);
    const term = input.trim().toLowerCase();
    useEffect(() => {
        const timer = setTimeout(() => setQuery(term), 250);
        return () => clearTimeout(timer);
    }, [term]);
    const teams = useApi(term ? "/teams" : null);
    const players = useApi(query.length >= 2 && query === term ? "/players" : null, { q: query });
    const games = useApi(term ? "/overview" : null);
    const matches = value => value?.toLowerCase().includes(term);
    const results = [
        ...NAV_LINKS.filter(([name]) => matches(name)).map(([name,to]) => {
            const Icon = icons[to];
            return {name,to,detail:"Page",mark:<Icon size={17} aria-hidden="true"/>};
        }),
        ...(teams.data || []).filter(t => matches(t.team)).slice(0,6).map(t => ({
            name:t.team, detail:t.conference || "Team", to:"/teams/"+encodeURIComponent(t.team),
            mark:<TeamMark name={t.team} src={t.logo_url} size="h-7 w-7"/>,
        })),
        ...(players.data || []).filter(p=>matches(p.player) || matches(p.team)).slice(0,6).map(p => ({
            name:p.player, detail:p.team, to:"/players/"+encodeURIComponent(p.player)+"?team="+encodeURIComponent(p.team),
            mark:<PlayerPortrait name={p.player} src={p.photo_url} size="h-7 w-7"/>,
        })),
        ...(games.data?.recent_games || []).filter(g => matches(g.away_team) || matches(g.home_team)).slice(0,4).map(g => ({
            name:g.away_team+" at "+g.home_team, detail:g.date, to:"/games/"+encodeURIComponent(g.gameid),
            mark:<TeamMark name={g.away_team} src={g.away_logo} size="h-7 w-7"/>,
        })),
    ];
    const active = Math.min(index, results.length-1);
    useEffect(() => {
        const element = dialog.current;
        element.showModal();
        element.querySelector("input").focus();
        return () => element.close();
    }, []);
    useEffect(() => {
        dialog.current.querySelector('[aria-selected="true"]')?.scrollIntoView({block:"nearest"});
    }, [active]);
    function handleKey(e) {
        if (e.nativeEvent.isComposing) return;
        if (e.key === "Enter" && results[active]) {
            e.preventDefault();
            close();
            navigate(results[active].to);
        } else if (["ArrowUp","ArrowDown"].includes(e.key) && results.length) {
            e.preventDefault();
            setIndex((active + (e.key === "ArrowUp" ? -1 : 1) + results.length) % results.length);
        }
    }
    const loading = term !== query || players.loading || games.loading || teams.loading;
    return createPortal(<dialog ref={dialog} className="quick-find" aria-label="Search Courtside" onCancel={close}
        onClick={e => { if (e.target === dialog.current) close(); }}>
        <div className="finder-field">
            <Search size={21} aria-hidden="true"/>
            <input type="text" role="combobox" aria-label="Find a page, team, player or recent game" aria-controls="finder-list"
                aria-expanded="true" aria-activedescendant={active >= 0 ? "find-"+active : undefined}
                placeholder="Find a page, team, player or recent game" value={input}
                onChange={e => { setInput(e.target.value); setIndex(0); }} onKeyDown={handleKey}/>
            <button className="icon-btn" onClick={close} aria-label="Close search"><X size={17}/></button>
        </div>
        <div id="finder-list" role="listbox" aria-label="Search results">
            {results.map(({name,mark,detail,to},i) => <Link key={to} to={to} tabIndex={-1} onClick={close}
                role="option" aria-selected={active===i} id={"find-"+i} onPointerMove={()=>setIndex(i)}>
                <span>{mark}</span><b className="truncate">{name}</b><small>{detail}</small><ArrowUpRight size={15}/>
            </Link>)}
            {!results.length && <p role="status">{loading ? "Searching…" : teams.error || players.error || games.error ? "Some results are unavailable." : "No matches found."}</p>}
        </div>
        <div className="finder-keys"><span>↑ ↓ &nbsp; Navigate</span><span>↵ &nbsp; Open</span><span>Esc &nbsp; Close</span></div>
    </dialog>, document.body);
}

export default function QuickFind({ icons }) {
    const [open,setOpen] = useState(false);
    useEffect(() => {
        const keys = event => {
            if (!(event.metaKey || event.ctrlKey) || event.key.toLowerCase() !== "k") return;
            if (document.querySelector('[aria-modal="true"]:not([inert]):not([inert] *)')) return;
            event.preventDefault();
            setOpen(value=>!value);
        };
        window.addEventListener("keydown",keys);
        return () => window.removeEventListener("keydown",keys);
    }, []);
    return <>
        <button className="find-trigger" aria-label="Search Courtside" aria-keyshortcuts="Meta+k Control+k" onClick={()=>setOpen(true)}>
            <Search size={16}/><span>Search Courtside</span><kbd>{/Mac/.test(navigator.platform) ? "⌘" : "Ctrl"} K</kbd>
        </button>
        {open && <Finder close={()=>setOpen(false)} icons={icons}/>}
    </>;
}
