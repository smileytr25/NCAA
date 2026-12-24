import { useState } from "react";
import { Plus, Trash2 } from "lucide-react";
import { DataState, EmptyState, ErrorState, PageHeading, PageShell, SectionHeading, SkeletonCards, SkeletonRows } from "../components/ui";
import GameCard from "../components/GameCard";
import { useApi } from "../hooks/useApi";
import { sendData } from "../services/apiClient";

function Watchlists() {
    const [selectedId, setSelectedId] = useState("");
    const [name, setName] = useState("");
    const [message, setMessage] = useState("");
    const { data, loading, error } = useApi("/watchlists");
    const lists = data?.lists || [];
    const selected = selectedId || (lists[0] ? String(lists[0].id) : "");
    const { data: detail, loading: detailLoading, error: detailError, refresh: refreshDetail } = useApi(selected ? `/watchlists/${selected}` : null, {}, { refreshInterval: 120000 });
    const [creating, setCreating] = useState(false);
    const [removing, setRemoving] = useState(null);
    const [edit, setEdit] = useState(null);
    const [saving, setSaving] = useState(false);
    const selectList = (id) => { setSelectedId(String(id)); setEdit(null); setMessage(""); };
    const listed = lists.find((list) => String(list.id) === selected);

    const manageList = async (event) => {
        event.preventDefault();
        if (!edit || saving || !listed) return;
        setSaving(true);
        setMessage("");
        try {
            await sendData(`/watchlists/${selected}`, edit.mode === "delete"
                ? { method: "DELETE" } : { method: "PATCH", body: { name: edit.name } });
            if (edit.mode === "delete") selectList(lists.find((list) => String(list.id) !== selected)?.id || "");
            setEdit(null);
        } catch (value) { setMessage(value.message); }
        finally { setSaving(false); }
    };

    const createList = async (event) => {
        event.preventDefault();
        if (!name.trim() || creating) return;
        setCreating(true);
        setMessage("");
        try {
            const result = await sendData("/watchlists", { body: { name: name.trim() } });
            setName("");
            selectList(result.list.id);
        } catch (value) { setMessage(value.message); }
        finally { setCreating(false); }
    };

    const removeItem = async (item) => {
        if (removing !== null) return;
        setRemoving(item.id);
        try {
            await sendData(`/watchlists/${selected}/items`, { method: "DELETE", body: { gameid: item.saved_gameid || item.gameid, date: item.game_date } });
        } catch (value) { setMessage(value.message); }
        finally { setRemoving(null); }
    };

    const createForm = <form onSubmit={createList} className="flex gap-2">
        <input aria-label="Watchlist name" value={name} onChange={(event) => setName(event.target.value)} placeholder="New list" maxLength={80} className="field min-w-0 flex-1" />
        <button type="submit" disabled={!name.trim() || creating} aria-label="Create list" className="btn btn-primary w-10 px-0">{creating ? "…" : <Plus aria-hidden="true" size={18} strokeWidth={2.2} />}</button>
    </form>;

    return <PageShell>
        <PageHeading title="Watchlists" description="Named lists of games to watch. Save games from any game card or from March Lab." />
        {message && <div className="mb-5"><ErrorState>{message}</ErrorState></div>}
        <DataState loading={loading} error={error} skeleton={<SkeletonRows rows={4} />}>
            {!lists.length ? <EmptyState title="No watchlists yet" action={<div className="w-72 max-w-full">{createForm}</div>}>Create a list, then use the bookmark on any game card to save games to it.</EmptyState>
                : <div className="grid gap-8 lg:grid-cols-[16rem_minmax(0,1fr)]">
                    <aside className="space-y-3">
                        <nav aria-label="Your watchlists" className="card list overflow-hidden p-1.5">
                            {lists.map((list) => {
                                const active = String(list.id) === selected;
                                return <button type="button" key={list.id} aria-current={active ? "true" : undefined} disabled={saving} onClick={() => selectList(list.id)} className={`flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-left transition-colors ${active ? "bg-white/[0.08]" : "hover:bg-white/[0.04]"}`}>
                                    <span className={`min-w-0 flex-1 truncate text-[14px] font-medium ${active ? "text-slate-100" : "text-slate-300"}`}>{list.name}</span>
                                    <span className="text-[13px] tabular-nums text-slate-500">{list.item_count}</span>
                                </button>;
                            })}
                        </nav>
                        {createForm}
                    </aside>
                    <div className="min-w-0">
                        <SectionHeading title={listed?.name || detail?.list?.name || "Selected list"} caption={detailLoading ? "Loading saved games…" : detail ? `${detail.items.length} saved ${detail.items.length === 1 ? "game" : "games"}` : undefined} />
                        {listed && <div className="mb-5 flex flex-wrap gap-2">
                            <button type="button" className="btn btn-secondary btn-sm" disabled={saving} onClick={() => setEdit({ mode: "rename", name: listed.name })}>Rename list</button>
                            <button type="button" className="btn btn-secondary btn-sm" disabled={saving} onClick={() => setEdit({ mode: "delete" })}>Delete list</button>
                        </div>}
                        {edit && <form className="card mb-5 flex flex-wrap items-center gap-3 p-4" onSubmit={manageList}>
                            {edit.mode === "rename" ? <input aria-label="New list name" className="field" maxLength={80} required value={edit.name} onChange={(event) => setEdit({ ...edit, name: event.target.value })} />
                                : <p className="w-full text-sm text-slate-300">Delete “{listed?.name}” and remove its saved games from this list?</p>}
                            <button type="submit" className="btn btn-primary btn-sm" disabled={saving || (edit.mode === "rename" && !edit.name.trim())}>{saving ? "Saving…" : edit.mode === "delete" ? "Confirm delete" : "Save name"}</button>
                            <button type="button" className="btn btn-secondary btn-sm" disabled={saving} onClick={() => setEdit(null)}>Cancel</button>
                        </form>}
                        <DataState loading={detailLoading} error={detailError} onRetry={refreshDetail} skeleton={<SkeletonCards count={4} className="grid gap-3 md:grid-cols-2" />}>
                            {!detailError && detail?.items?.length === 0 ? <EmptyState>Use the bookmark on any game card to add games here.</EmptyState>
                                : <div className="stagger grid items-start gap-3 md:grid-cols-2">{detail?.items?.map((item) => {
                                    const action = <button type="button" disabled={removing !== null} onClick={() => removeItem(item)} aria-label="Remove from watchlist" title="Remove from watchlist" className="icon-btn h-8 w-8 hover:!text-negative">{removing === item.id ? <span className="text-[12px]">…</span> : <Trash2 aria-hidden="true" size={15} strokeWidth={2} />}</button>;
                                    return <GameCard key={item.id} gamePayload={item} watchlistAction={action} />;
                                })}</div>}
                        </DataState>
                    </div>
                </div>}
        </DataState>
    </PageShell>;
}

export default Watchlists;
