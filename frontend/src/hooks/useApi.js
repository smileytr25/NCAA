import { useEffect, useState } from "react";
import { getCachedData, getData, isLiveDataPath } from "../services/apiClient";
import { useTimepoint } from "./useTimepoint";

export function useApi(path, params = {}, { refreshInterval = 0 } = {}) {
    const { asOf, loading: timepointLoading } = useTimepoint();
    const [espnRevision, setEspnRevision] = useState(null);
    useEffect(() => {
        if (!isLiveDataPath(path)) return undefined;
        const changed = (event) => setEspnRevision(event.detail);
        window.addEventListener("espn-scores-updated", changed);
        return () => window.removeEventListener("espn-scores-updated", changed);
    }, [path]);
    const requestParams = { ...params, ...(asOf ? { as_of: asOf } : {}), ...(espnRevision && isLiveDataPath(path) ? { espn_revision: espnRevision } : {}) };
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
        const fetchData = () => getData(path, JSON.parse(paramsKey))
            .then((data) => { if (active) setState({ key: requestKey, dataKey, data, loading: false, error: null }); })
            .catch((error) => { if (active && error.name !== "AbortError") setState({ key: requestKey, dataKey, data: null, loading: false, error: error.message }); });
        fetchData();
        const changed = () => { if (path.startsWith("/watchlists")) fetchData(); };
        window.addEventListener("watchlists-changed", changed);
        const timer = refreshInterval ? setInterval(fetchData, refreshInterval) : null;
        return () => { active = false; window.removeEventListener("watchlists-changed", changed); if (timer) clearInterval(timer); };
    }, [path, paramsKey, requestKey, dataKey, timepointLoading, refreshInterval]);

    if (!path) return { data: null, loading: false, error: null };
    if (timepointLoading) return { data: null, loading: true, error: null };
    // Live-score revisions refresh quietly; changing the date/team/filter still
    // gets a fresh loading state and never displays a different selection.
    if (state.dataKey === dataKey && state.data != null) return state;
    return state.key === requestKey ? state : { data: cached.hit ? cached.data : null, loading: !cached.hit, error: null };
}
