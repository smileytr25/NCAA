import { useEffect, useState } from "react";
import { getData } from "./api";

export function useApi(path, params = {}) {
    const paramsKey = JSON.stringify(params);
    const [state, setState] = useState({ data: null, loading: true, error: null });

    useEffect(() => {
        const controller = new AbortController();
        getData(path, JSON.parse(paramsKey), controller.signal)
            .then((data) => setState({ data, loading: false, error: null }))
            .catch((error) => {
                if (error.name !== "AbortError") setState({ data: null, loading: false, error: error.message });
            });
        return () => controller.abort();
    }, [path, paramsKey]);

    return state;
}
