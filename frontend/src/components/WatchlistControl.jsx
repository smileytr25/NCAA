import { useRef, useState } from "react";
import { Bookmark, BookmarkCheck, Check, Plus } from "lucide-react";
import { useApi } from "../hooks/useApi";
import { useTimepoint } from "../hooks/useTimepoint";
import { sendData } from "../services/apiClient";
import { seasonForDate } from "../lib/timepoint";
import { usePopover } from "./ui/usePopover";

export default function WatchlistControl({ game }) {
    const { season: selectedSeason } = useTimepoint();
    const popoverRef = useRef(null);
    const popover = usePopover(popoverRef);
    const { open } = popover;
    const { data, loading, error: loadError } = useApi(typeof window === "undefined" || !open ? null : "/watchlists");
    const [name, setName] = useState("");
    const [message, setMessage] = useState("");
    const [busy, setBusy] = useState(null);
    const [creating, setCreating] = useState(false);
    const [added, setAdded] = useState([]);
    const lists = data?.lists || [];
    const isSaved = (list) => added.includes(String(list.id)) || (list.games || []).some((item) =>
        String(item.date).slice(0, 10) === String(game.date).slice(0, 10) &&
        (String(item.gameid) === String(game.gameid) || (item.away_team === game.away_team && item.home_team === game.home_team)));
    const season = game.season || selectedSeason || seasonForDate(String(game.date).slice(0, 10));
    const savedAnywhere = added.length > 0;

    const addToList = async (listId) => {
        if (busy !== null || added.includes(String(listId)) || lists.some((list) => String(list.id) === String(listId) && isSaved(list))) return;
        setBusy(String(listId));
        setMessage("");
        try {
            await sendData(`/watchlists/${listId}/items`, { body: {
                season, date: String(game.date).slice(0, 10), gameid: game.gameid,
                away_team: game.away_team, home_team: game.home_team,
            } });
            setAdded((value) => [...value, String(listId)]);
            setMessage("Added");
        } catch (error) { setMessage(error.message); }
        finally { setBusy(null); }
    };

    const createAndAdd = async (event) => {
        event.preventDefault();
        if (!name.trim() || creating || busy !== null) return;
        setCreating(true);
        try {
            const created = await sendData("/watchlists", { body: { name: name.trim() } });
            setName("");
            await addToList(created.list.id);
        } catch (error) { setMessage(error.message); }
        finally { setCreating(false); }
    };

    const Icon = savedAnywhere ? BookmarkCheck : Bookmark;
    return <div ref={popoverRef} className="relative">
        <button type="button" aria-expanded={open} aria-haspopup="dialog" aria-label="Add to watchlist" title="Add to watchlist" onClick={() => { popover.toggle(); setMessage(""); }} className={`icon-btn h-8 w-8 ${open || savedAnywhere ? "text-accent" : ""}`}><Icon aria-hidden="true" size={16} strokeWidth={2} /></button>
        {open && <div role="dialog" aria-label="Add to watchlist" className="popover bottom-[calc(100%+6px)] right-0 w-64" style={{ "--origin": "bottom right" }}>
            <p className="px-2.5 pb-1.5 pt-1.5 text-[13px] font-semibold text-slate-100">Save to a watchlist</p>
            {loadError && <p className="px-2.5 pb-2 text-[13px] text-negative">{loadError}</p>}
            {!loadError && <>
                {loading && !lists.length && <p className="px-2.5 py-2 text-[13px] text-slate-500">Loading lists…</p>}
                <div className="max-h-48 overflow-y-auto">{lists.map((list) => {
                    const saved = isSaved(list);
                    return <button key={list.id} type="button" disabled={saved || busy !== null || creating} onClick={() => addToList(list.id)} className="menu-item disabled:cursor-default">
                        <span className="min-w-0 flex-1 truncate">{list.name}</span>
                        {saved ? <span className="inline-flex items-center gap-1 text-[12px] text-positive"><Check aria-hidden="true" size={14} strokeWidth={2.4} />{added.includes(String(list.id)) ? "Added" : "Already added"}</span>
                            : <span className="text-[12px] tabular-nums text-slate-500">{busy === String(list.id) ? "Adding…" : list.item_count}</span>}
                    </button>;
                })}</div>
                <form onSubmit={createAndAdd} className="mt-1.5 flex gap-1.5 border-t border-line p-1.5 pt-2.5">
                    <input aria-label="New watchlist name" value={name} onChange={(event) => setName(event.target.value)} placeholder="New list" maxLength={80} className="field field-sm min-w-0 flex-1" />
                    <button type="submit" aria-label="Create list and add game" disabled={!name.trim() || creating || busy !== null} className="btn btn-primary btn-sm px-2.5">{creating ? "…" : <Plus aria-hidden="true" size={16} strokeWidth={2.2} />}</button>
                </form>
                {message && message !== "Added" && <p className="px-2.5 pb-1.5 text-[12px] text-negative">{message}</p>}
            </>}
        </div>}
    </div>;
}
