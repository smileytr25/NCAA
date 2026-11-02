import { useState } from "react";
import { DataState, GameSummary, PageHeading, PageShell, SectionHeading } from "../components/ui";
import GameCard from "../components/GameCard";
import { useApi } from "../hooks/useApi";
import { sendData } from "../services/apiClient";

function Watchlists() {
    const [refresh, setRefresh] = useState(0);
    const [selectedId, setSelectedId] = useState("");
    const [name, setName] = useState("");
    const [message, setMessage] = useState("");
    const { data, loading, error } = useApi("/watchlists", { refresh });
    const lists = data?.lists || [];
    const selected = selectedId || (lists[0] ? String(lists[0].id) : "");
    const { data: detail, error: detailError } = useApi(selected ? `/watchlists/${selected}` : null, { refresh });

    const createList = async (event) => {
        event.preventDefault();
        if (!name.trim()) return;
        setMessage("");
        try {
            const result = await sendData("/watchlists", { body: { name: name.trim() } });
            setName("");
            setSelectedId(String(result.list.id));
            setMessage("List created");
            setRefresh((value) => value + 1);
        } catch (value) { setMessage(value.message); }
    };

    const removeItem = async (item) => {
        try {
            await sendData(`/watchlists/${selected}/items`, { method: "DELETE", body: { gameid: item.saved_gameid || item.gameid, date: item.game_date } });
            setRefresh((value) => value + 1);
        } catch (value) { setMessage(value.message); }
    };

    return <PageShell>
        <PageHeading eyebrow="Your slate" title="Want to watch" description="Create named lists and save games from any schedule or game panel." />
        <form onSubmit={createList} className="mb-8 flex max-w-xl gap-2">
            <input aria-label="Watchlist name" value={name} onChange={(event) => setName(event.target.value)} placeholder="Name a new list" maxLength={80} className="min-w-0 flex-1 rounded-lg border border-white/10 bg-[#141c2a] px-3 py-2.5 text-sm text-white" />
            <button type="submit" disabled={!name.trim()} className="rounded-lg bg-[#e4ba73] px-4 py-2.5 text-sm font-semibold text-[#0c111b] disabled:opacity-40">Create list</button>
        </form>
        {message && <p className="mb-5 text-sm text-[#e4ba73]">{message}</p>}
        <DataState loading={loading} error={error} empty={!lists.length && !loading ? "No watchlists yet. Create one above or add a game from the schedule." : null}>
            {lists.length > 0 && <div className="grid gap-8 lg:grid-cols-[16rem_1fr]">
                <div className="space-y-2">
                    {lists.map((list) => <button type="button" key={list.id} onClick={() => setSelectedId(String(list.id))} className={`w-full rounded-lg border px-4 py-3 text-left ${String(list.id) === selected ? "border-[#e4ba73]/60 bg-[#e4ba73]/10" : "border-white/10 bg-[#141c2a] hover:border-white/30"}`}><span className="block text-sm font-semibold text-white">{list.name}</span><span className="mt-1 block text-xs text-slate-500">{list.item_count} {list.item_count === 1 ? "game" : "games"}</span></button>)}
                </div>
                <div>
                    <SectionHeading title={detail?.list?.name || "Selected list"} caption={`${detail?.items?.length || 0} saved games`} />
                    {detailError && <p className="rounded-lg border border-rose-400/20 bg-rose-400/10 p-4 text-sm text-rose-200">{detailError}</p>}
                    {!detailError && detail?.items?.length === 0 && <p className="rounded-lg border border-white/10 p-6 text-sm text-slate-400">Add games from the schedule to start this list.</p>}
                    <div className="flex flex-wrap items-start gap-3">{detail?.items?.map((item) => {
                        const action = <div className="mt-3 border-t border-white/10 pt-3"><button type="button" onClick={() => removeItem(item)} className="text-xs font-semibold text-slate-400 hover:text-rose-300">Remove from watchlist</button></div>;
                        return item.home_points != null
                            ? <GameCard key={item.id} gamePayload={item} watchlistAction={action} />
                            : <div key={item.id} className="w-full sm:w-[22rem]"><GameSummary game={item} watchlistAction={action} /></div>;
                    })}</div>
                </div>
            </div>}
        </DataState>
    </PageShell>;
}

export default Watchlists;
