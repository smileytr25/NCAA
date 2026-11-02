import { useEffect, useState } from "react";
import { getCachedData, getData } from "../services/apiClient";
import { useTimepoint } from "./useTimepoint";

export function useApi(path, params = {}, { refreshInterval = 0 } = {}) {
    const { asOf, loading: timepointLoading } = useTimepoint();
    const requestParams = { ...params, ...(asOf ? { as_of: asOf } : {}) };
    const paramsKey = JSON.stringify(requestParams);
    const requestKey = `${path}:${paramsKey}`;
    const cached = path ? getCachedData(path, requestParams) : { hit: false, data: null };
    const [state, setState] = useState({ key: requestKey, data: cached.hit ? cached.data : null, loading: Boolean(path) && !cached.hit, error: null });

    useEffect(() => {
        if (!path || timepointLoading) return undefined;
        let active = true;
        const fetchData = () => getData(path, JSON.parse(paramsKey))
            .then((data) => { if (active) setState({ key: requestKey, data, loading: false, error: null }); })
            .catch((error) => { if (active && error.name !== "AbortError") setState({ key: requestKey, data: null, loading: false, error: error.message }); });
        fetchData();
        const changed = () => { if (path.startsWith("/watchlists")) fetchData(); };
        window.addEventListener("watchlists-changed", changed);
        const timer = refreshInterval ? setInterval(fetchData, refreshInterval) : null;
        return () => { active = false; window.removeEventListener("watchlists-changed", changed); if (timer) clearInterval(timer); };
    }, [path, paramsKey, requestKey, timepointLoading, refreshInterval]);

    if (!path) return { data: null, loading: false, error: null };
    if (timepointLoading) return { data: null, loading: true, error: null };
    return state.key === requestKey ? state : { data: cached.hit ? cached.data : null, loading: !cached.hit, error: null };
}
