/**
 * Watch with Pivot from the TV app: the Mac plays the game in YouTube TV on this TV (joining live, or from the
 * beginning for a past game), then slides Pivot out beside it (``POST /api/tv/watch``). Only for games that have
 * started and that YouTube TV carries; nothing is offered before tip-off.
 *
 * While the Mac works, this page is paused behind YouTube TV; if something fails, YouTube TV never comes up, so the
 * page is still in front and shows why.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { apiLink, getData, sendData } from "../services/apiClient";
import { gameSearchQuery, streamingLinks } from "../lib/streaming";
import { gamePhase } from "./tvGames";

const STEPS = { playing: "Opening YouTube TV and finding the game…", pivot: "Starting Pivot beside the game…" };

/** Whether the game can be watched with Pivot: it has started, and YouTube TV carries one of its networks. */
export function watchable(game, phase = gamePhase(game)) {
    return Boolean(game) && phase !== "upcoming" && streamingLinks(game, ["youtube_tv"]).length > 0;
}

export function useWatch(game, phase) {
    const [host, setHost] = useState(null);
    const [status, setStatus] = useState(null);
    const [note, setNote] = useState(null);
    const poll = useRef(null);
    useEffect(() => {
        let active = true;
        getData("/tv/app").then((data) => { if (active) setHost(data.host || null); }).catch(() => {});
        return () => { active = false; clearInterval(poll.current); };
    }, []);
    useEffect(() => {
        if (!note || status?.state === "playing" || status?.state === "pivot") return undefined;
        const timer = setTimeout(() => setNote(null), 7000);
        return () => clearTimeout(timer);
    }, [note, status]);

    const follow = useCallback(() => {
        clearInterval(poll.current);
        poll.current = setInterval(async () => {
            try {
                const next = await fetch(apiLink("/tv/watch")).then((response) => response.json());
                setStatus(next);
                if (next.state === "error") { setNote(next.error); clearInterval(poll.current); }
                else if (next.state === "done") { setNote(null); clearInterval(poll.current); }
                else setNote(STEPS[next.state] || null);
            } catch { /* Try again on the next tick. */ }
        }, 2000);
    }, []);

    const watch = useCallback(async () => {
        setNote(STEPS.playing);
        try {
            setStatus(await sendData("/tv/watch", { body: { gameid: game.gameid, query: gameSearchQuery(game), replay: phase === "final" } }));
            follow();
        } catch (error) {
            setNote(error.message);
        }
    }, [game, phase, follow]);

    const hidePivot = useCallback(async () => {
        try {
            await sendData("/tv/pivot", { body: { host, show: false } });
            setStatus(null);
        } catch (error) { setNote(error.message); }
    }, [host]);

    return {
        canWatch: Boolean(host) && watchable(game, phase),
        busy: status?.state === "playing" || status?.state === "pivot",
        pivotShowing: status?.state === "done" && status.gameid === game?.gameid,
        watch, hidePivot, note,
    };
}
