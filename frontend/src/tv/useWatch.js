/**
 * Watch with Pivot from the TV app: the Mac plays the game in YouTube TV on this TV (joining live, or from the
 * beginning for a past game), then slides Pivot out beside it (``POST /api/tv/watch``). Only for games that have
 * started and that YouTube TV carries; nothing is offered before tip-off.
 *
 * In the TV app it goes through the app itself (native.js), so it works whichever server the page came from: it
 * looks for the Mac first, and when the Mac isn't there it says what to do (open Courtside, or turn the Mac on) and
 * keeps looking, starting the game by itself once the Mac connects. In a browser it asks the page's own server.
 *
 * While the Mac works, this page is paused behind YouTube TV; if something fails, YouTube TV never comes up, so the
 * page is still in front and shows why.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { apiLink, getData, sendData } from "../services/apiClient";
import { pivotAvailable } from "../lib/desktop";
import { gameSearchQuery, streamingLinks } from "../lib/streaming";
import { gamePhase } from "./tvGames";
import { checkMac, hasNative, macPrompt, nativeWatch, nativeWatchStatus } from "./native";

const STEPS = { playing: "Opening YouTube TV and finding the game…", pivot: "Starting Pivot beside the game…" };
const LOOK_EVERY_MS = 3000;
const LOOK_FOR_MS = 5 * 60 * 1000;

/** Whether the game can be watched with Pivot: it has started, and YouTube TV carries one of its networks. */
export function watchable(game, phase = gamePhase(game)) {
    return pivotAvailable(game) && phase !== "upcoming" && streamingLinks(game, ["youtube_tv"]).length > 0;
}

export function useWatch(game, phase) {
    const native = hasNative();
    const [host, setHost] = useState(null);
    const [status, setStatus] = useState(null);
    const [note, setNote] = useState(null);
    const [prompt, setPrompt] = useState(null);  // The Mac isn't there: { title, body } while it keeps looking.
    const poll = useRef(null);
    const looking = useRef(null);
    useEffect(() => {
        let active = true;
        if (!native) getData("/tv/app").then((data) => { if (active) setHost(data.host || null); }).catch(() => {});
        return () => { active = false; clearInterval(poll.current); clearTimeout(looking.current); };
    }, [native]);
    useEffect(() => {
        if (!note || status?.state === "playing" || status?.state === "pivot") return undefined;
        const timer = setTimeout(() => setNote(null), 7000);
        return () => clearTimeout(timer);
    }, [note, status]);

    const follow = useCallback(() => {
        clearInterval(poll.current);
        poll.current = setInterval(async () => {
            try {
                const next = native ? await nativeWatchStatus() : await fetch(apiLink("/tv/watch")).then((response) => response.json());
                if (!next) return;
                setStatus(next);
                if (next.state === "error") { setNote(next.error); clearInterval(poll.current); }
                else if (next.state === "done") { setNote(null); clearInterval(poll.current); }
                else setNote(STEPS[next.state] || null);
            } catch { /* Try again on the next tick. */ }
        }, 2000);
    }, [native]);

    const start = useCallback(async () => {
        const body = { gameid: game.gameid, query: gameSearchQuery(game), replay: phase === "final", title: `${game.away_team} at ${game.home_team}` };
        setNote(STEPS.playing);
        try {
            const reply = native ? await nativeWatch(body) : await sendData("/tv/watch", { body });
            if (!reply || reply.error) { setNote(reply?.error || "The TV couldn’t reach your Mac"); return; }
            setStatus(reply);
            follow();
        } catch (error) {
            setNote(error.message);
        }
    }, [game, phase, native, follow]);

    const cancel = useCallback(() => {
        clearTimeout(looking.current);
        looking.current = null;
        setPrompt(null);
    }, []);

    const watch = useCallback(async () => {
        if (!native) { start(); return; }
        setNote("Looking for your Mac…");
        const first = await checkMac();
        if (first === "connected") { start(); return; }
        // Not there: say what to do, and keep looking; the game starts by itself once the Mac connects.
        setNote(null);
        setPrompt(macPrompt(first));
        const until = Date.now() + LOOK_FOR_MS;
        const look = async () => {
            const state = await checkMac();
            if (!looking.current) return;  // Cancelled meanwhile.
            if (state === "connected") {
                looking.current = null;
                setPrompt(null);
                start();
            } else if (Date.now() > until) {
                looking.current = null;
                setPrompt(null);
                setNote("Still couldn’t reach your Mac. Try again once Courtside is open on it.");
            } else {
                setPrompt(macPrompt(state));
                looking.current = setTimeout(look, LOOK_EVERY_MS);
            }
        };
        looking.current = setTimeout(look, LOOK_EVERY_MS);
    }, [native, start]);

    const hidePivot = useCallback(async () => {
        try {
            await sendData("/tv/pivot", { body: { host, show: false } });
            setStatus(null);
        } catch (error) { setNote(error.message); }
    }, [host]);

    return {
        canWatch: (native || Boolean(host)) && watchable(game, phase),
        busy: status?.state === "playing" || status?.state === "pivot",
        pivotShowing: !native && status?.state === "done" && status.gameid === game?.gameid,
        watch, hidePivot, note, prompt, cancel,
    };
}
