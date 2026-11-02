import { useState } from "react";
import { useApi } from "../hooks/useApi";
import { useTimepoint } from "../hooks/useTimepoint";
import { sendData } from "../services/apiClient";
import { seasonForDate } from "../lib/timepoint";

export default function WatchlistControl({ game }) {
    const { season: selectedSeason } = useTimepoint();
    const [open, setOpen] = useState(false);
    const { data, loading, error: loadError } = useApi(typeof window === "undefined" || !open ? null : "/watchlists");
    const [selected, setSelected] = useState("");
    const [name, setName] = useState("");
    const [message, setMessage] = useState("");
    const [busy, setBusy] = useState(false);
    const [creating, setCreating] = useState(false);
    const [added, setAdded] = useState([]);
    const lists = data?.lists || [];
    const isSaved = (list) => added.includes(String(list.id)) || (list.games || []).some((item) =>
        String(item.date).slice(0, 10) === String(game.date).slice(0, 10) &&
        (String(item.gameid) === String(game.gameid) || (item.away_team === game.away_team && item.home_team === game.home_team)));
    const alreadyAdded = added.includes(String(selected)) || lists.some((list) => String(list.id) === String(selected) && isSaved(list));
    const season = game.season || selectedSeason || seasonForDate(String(game.date).slice(0, 10));

    const addToList = async (listId) => {
        if (busy || added.includes(String(listId)) || lists.some((list) => String(list.id) === String(listId) && isSaved(list))) return;
        setBusy(true);
        setMessage("");
        try {
            await sendData(`/watchlists/${listId}/items`, { body: {
                season, date: String(game.date).slice(0, 10), gameid: game.gameid,
                away_team: game.away_team, home_team: game.home_team,
            } });
            setAdded((value) => [...value, String(listId)]);
            setMessage("Added");
        } catch (error) { setMessage(error.message); }
        finally { setBusy(false); }
    };

    const createAndAdd = async (event) => {
        event.preventDefault();
        if (!name.trim() || creating || busy) return;
        setCreating(true);
        try {
            const created = await sendData("/watchlists", { body: { name: name.trim() } });
            setName("");
            setSelected(String(created.list.id));
            await addToList(created.list.id);
        } catch (error) { setMessage(error.message); }
        finally { setCreating(false); }
    };

    return <div className="mt-3 border-t border-white/10 pt-3">
        <button type="button" aria-expanded={open} onClick={() => { setOpen((value) => !value); setMessage(""); }} className="py-1 text-xs font-semibold text-slate-400 hover:text-[#e4ba73]">{open ? "Close watchlist" : "＋ Add to watchlist"}</button>
        {open && <div className="mt-3 rounded-lg border border-white/10 bg-[#0c111b] p-3">
            {loadError && <p className="text-xs text-rose-300">{loadError}</p>}
            {!loadError && <>
                <label className="block text-[10px] uppercase tracking-wider text-slate-500" htmlFor={`watchlist-${game.gameid}`}>Choose a list</label>
                <div className="mt-2 flex gap-2"><select id={`watchlist-${game.gameid}`} value={selected} onChange={(event) => { setSelected(event.target.value); setMessage(""); }} className="min-w-0 flex-1 rounded-md border border-white/10 bg-[#141c2a] px-2 py-2 text-xs text-white"><option value="">Select a list</option>{lists.map((list) => <option key={list.id} value={list.id}>{list.name} {isSaved(list) ? "· Already added" : `(${list.item_count})`}</option>)}</select><button type="button" disabled={!selected || loading || busy || creating || alreadyAdded} onClick={() => addToList(selected)} className="rounded-md bg-[#e4ba73] px-3 py-2 text-xs font-semibold text-[#0c111b] disabled:opacity-40">{alreadyAdded ? "Already added" : busy ? "Adding…" : "Add"}</button></div>
                <form onSubmit={createAndAdd} className="mt-3 flex gap-2"><input aria-label="New watchlist name" value={name} onChange={(event) => setName(event.target.value)} placeholder="New list name" maxLength={80} className="min-w-0 flex-1 rounded-md border border-white/10 bg-[#141c2a] px-2 py-2 text-xs text-white" /><button type="submit" disabled={!name.trim() || creating || busy} className="rounded-md border border-[#e4ba73]/50 px-3 py-2 text-xs text-[#e4ba73] disabled:opacity-40">{creating ? "Creating…" : "Create & add"}</button></form>
                {message && <p className={`mt-2 text-xs ${message === "Added" ? "text-emerald-300" : "text-rose-300"}`}>{message}</p>}
            </>}
        </div>}
    </div>;
}
