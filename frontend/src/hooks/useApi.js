import { useCallback, useEffect, useState, useSyncExternalStore } from "react";
import { getCachedData, getData, getScoreRevision, isLiveDataPath } from "../services/apiClient";
import { useTimepoint } from "./useTimepoint";

let watchlistRevision = 0;
const subscribeScoreRevision = (notify) => {
    window.addEventListener("espn-scores-updated", notify);
    return () => window.removeEventListener("espn-scores-updated", notify);
};
const subscribeNoScores = () => () => {};

export function useApi(path, params = {}, { refreshInterval = 0, readResponse } = {}) {
    const { asOf, loading: timepointLoading } = useTimepoint();
    const [manualRevision, setManualRevision] = useState(0);
    const refresh = useCallback(() => setManualRevision((value) => Math.max(Date.now(), value + 1)), []);
    const espnRevision = useSyncExternalStore(isLiveDataPath(path) ? subscribeScoreRevision : subscribeNoScores, getScoreRevision, getScoreRevision);
    const requestParams = { ...params, ...(manualRevision ? { refresh: manualRevision } : {}), ...(asOf ? { as_of: asOf } : {}), ...(espnRevision && isLiveDataPath(path) ? { espn_revision: espnRevision } : {}) };
    const paramsKey = JSON.stringify(requestParams);
    const requestKey = `${path}:${paramsKey}`;
    const identityParams = { ...params, ...(asOf ? { as_of: asOf } : {}) };
    delete identityParams.score_revision;
    delete identityParams.espn_revision;
    const dataKey = `${path}:${JSON.stringify(identityParams)}`;
    const cached = path ? getCachedData(path, requestParams) : { hit: false, data: null };
    const [state, setState] = useState({ key: requestKey, dataKey, data: cached.hit ? cached.data : null, loading: Boolean(path) && !cached.hit, error: null });

    useEffect(() => {
        if (!path || timepointLoading) return undefined;
        let active = true;
        let revision = 0;
        const fetchData = () => {
            const current = ++revision;
            const request = JSON.parse(paramsKey);
            if (path.startsWith("/watchlists")) request.mutation = watchlistRevision;
            return getData(path, request, readResponse)
                .then((data) => {
                    if (active && current === revision) setState({
                        key: requestKey, dataKey, data, loading: false, error: null, receivedAt: new Date().toISOString(),
                    });
                })
                .catch((error) => {
                    if (active && current === revision && error.name !== "AbortError") setState((previous) => ({
                        receivedAt: previous.dataKey === dataKey ? previous.receivedAt : null,
                        key: requestKey, dataKey, data: previous.dataKey === dataKey ? previous.data : null,
                        loading: false, error: error.message,
                    }));
                });
        };
        fetchData();
        const changed = (event) => {
            watchlistRevision = Math.max(watchlistRevision, event.detail || 0);
            if (path.startsWith("/watchlists")) fetchData();
        };
        window.addEventListener("watchlists-changed", changed);
        const timer = refreshInterval ? setInterval(fetchData, refreshInterval) : null;
        return () => { active = false; window.removeEventListener("watchlists-changed", changed); if (timer) clearInterval(timer); };
    }, [path, paramsKey, requestKey, dataKey, timepointLoading, refreshInterval, readResponse]);

    if (!path) return { data: null, loading: false, error: null, refresh };
    if (timepointLoading) return { data: null, loading: true, error: null, refresh };
    // Live-score revisions refresh quietly; changing the date/team/filter still
    // gets a fresh loading state and never displays a different selection.
    if (state.dataKey === dataKey && state.data != null) return { ...state, refresh, refreshing: state.key !== requestKey || state.loading };
    return { ...(state.key === requestKey ? state : { data: cached.hit ? cached.data : null, loading: !cached.hit, error: null }), refresh };
}
