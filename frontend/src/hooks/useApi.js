import { useEffect, useState } from "react";
import { getCachedData, getData } from "../services/apiClient";

export function useApi(path, params = {}) {
    const paramsKey = JSON.stringify(params);
    const cached = path ? getCachedData(path, params) : { hit: false, data: null };
    const [state, setState] = useState({ data: cached.hit ? cached.data : null, loading: Boolean(path) && !cached.hit, error: null });

    useEffect(() => {
        if (!path) return undefined;
        let active = true;
        getData(path, JSON.parse(paramsKey))
            .then((data) => { if (active) setState({ data, loading: false, error: null }); })
            .catch((error) => { if (active && error.name !== "AbortError") setState({ data: null, loading: false, error: error.message }); });
        return () => { active = false; };
    }, [path, paramsKey]);

    return state;
}
