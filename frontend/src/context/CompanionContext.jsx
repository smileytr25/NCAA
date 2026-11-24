import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { getData, sendData } from "../services/apiClient";

const STORAGE_KEY = "courtside-companion:v1";
const CompanionContext = createContext(null);

function readSaved() {
    try {
        const value = JSON.parse(localStorage.getItem(STORAGE_KEY) || "null");
        return value && typeof value === "object" ? value : {};
    } catch { return {}; }
}

function writeSaved(value) {
    try { localStorage.setItem(STORAGE_KEY, JSON.stringify(value)); } catch { /* Panel still works for this visit. */ }
}

// Polling: quick while a job is fresh, slower for long generations; errors back off.
function pollDelay(job, failures) {
    if (failures) return Math.min(15000, 3000 * 2 ** (failures - 1));
    const started = Date.parse(job?.started_at || job?.created_at || "") || Date.now();
    return Date.now() - started > 60000 ? 5000 : 2500;
}

export function CompanionProvider({ children }) {
    const [open, setOpen] = useState(() => Boolean(readSaved().open));
    const [launch, setLaunch] = useState(() => readSaved().launch || null);
    const [jobId, setJobId] = useState(() => readSaved().jobId || null);
    const [job, setJob] = useState(null);
    const [error, setError] = useState("");
    const [pending, setPending] = useState(false);
    const [status, setStatus] = useState(null);

    useEffect(() => { writeSaved({ open, launch, jobId }); }, [open, launch, jobId]);

    useEffect(() => {
        if (!jobId) return undefined;
        let active = true, timer = null, failures = 0;
        const tick = () => getData(`/assessments/${jobId}`).then((data) => {
            if (!active) return;
            failures = 0;
            setJob(data.job);
            setError("");
            if (!data.job.terminal) timer = setTimeout(tick, pollDelay(data.job, 0));
        }).catch((reason) => {
            if (!active) return;
            if (/not found/i.test(reason.message)) { setJobId(null); setJob(null); return; }
            failures += 1;
            setError(`Can’t reach the Courtside API (${reason.message}). Still trying…`);
            timer = setTimeout(tick, pollDelay(null, failures));
        });
        tick();
        return () => { active = false; clearTimeout(timer); };
    }, [jobId]);

    const refreshStatus = useCallback(() => getData("/assessments/status")
        .then(setStatus).catch(() => setStatus({ unreachable: true })), []);
    useEffect(() => { if (open) refreshStatus(); }, [open, refreshStatus]);

    const submit = useCallback(async (game, { question, regenerate = false, deep = false } = {}) => {
        setPending(true);
        setError("");
        try {
            const data = await sendData("/assessments", { body: { gameid: String(game.gameid), question: question || undefined, regenerate, deep } });
            setJob(data.job);
            setJobId(data.job.job_id);
        } catch (reason) {
            setError(reason.message);
        } finally {
            setPending(false);
        }
    }, []);

    const assessGame = useCallback((game, options) => {
        const identity = { gameid: game.gameid, date: String(game.date).slice(0, 10), away_team: game.away_team,
            home_team: game.home_team, season: game.season };
        setLaunch(identity);
        setOpen(true);
        if (jobId && job && !job.terminal && job.game?.gameid === String(game.gameid)) return;
        setJob(null);
        setJobId(null);
        submit(identity, options);
    }, [job, jobId, submit]);

    const retry = useCallback(() => launch && submit(launch, { question: job?.question, regenerate: true, deep: job?.mode === "deep" }), [launch, job, submit]);
    // Deep dive: the same game on the deep-dive model with the full analytics store.
    const deepDive = useCallback(() => launch && submit(launch, { deep: true }), [launch, submit]);
    const cancel = useCallback(async () => {
        if (!jobId) return;
        try { setJob((await sendData(`/assessments/${jobId}/cancel`)).job); }
        catch (reason) { setError(reason.message); }
    }, [jobId]);
    const clear = useCallback(() => { setJobId(null); setJob(null); setLaunch(null); setError(""); }, []);

    // Follow-up questions use the model of the report they extend.
    const value = useMemo(() => ({ open, setOpen, launch, job, error, pending, status, assessGame, retry, cancel, clear, deepDive,
        ask: (question) => launch && submit(launch, { question, deep: job?.mode === "deep" }), refreshStatus }),
    [open, launch, job, error, pending, status, assessGame, retry, cancel, clear, deepDive, submit, refreshStatus]);
    return <CompanionContext.Provider value={value}>{children}</CompanionContext.Provider>;
}

// eslint-disable-next-line react-refresh/only-export-components
export function useCompanion() {
    return useContext(CompanionContext);
}
