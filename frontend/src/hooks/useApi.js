import { useEffect, useState } from "react";
import { getCachedData, getData } from "../services/apiClient";
import { useTimepoint } from "./useTimepoint";

export function useApi(path, params = {}) {
    const { asOf, loading: timepointLoading } = useTimepoint();
    const requestParams = { ...params, ...(asOf ? { as_of: asOf } : {}) };
    const paramsKey = JSON.stringify(requestParams);
    const requestKey = `${path}:${paramsKey}`;
    const cached = path ? getCachedData(path, requestParams) : { hit: false, data: null };
    const [state, setState] = useState({ key: requestKey, data: cached.hit ? cached.data : null, loading: Boolean(path) && !cached.hit, error: null });

    useEffect(() => {
        if (!path || timepointLoading) return undefined;
        let active = true;
        getData(path, JSON.parse(paramsKey))
            .then((data) => { if (active) setState({ key: requestKey, data, loading: false, error: null }); })
            .catch((error) => { if (active && error.name !== "AbortError") setState({ key: requestKey, data: null, loading: false, error: error.message }); });
        return () => { active = false; };
    }, [path, paramsKey, requestKey, timepointLoading]);

    if (!path) return { data: null, loading: false, error: null };
    if (timepointLoading) return { data: null, loading: true, error: null };
    return state.key === requestKey ? state : { data: cached.hit ? cached.data : null, loading: !cached.hit, error: null };
}
