import { useCallback, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { getData } from "../services/apiClient";
import { TimepointContext } from "./timepoint";

export function TimepointProvider({ children }) {
    const [searchParams, setSearchParams] = useSearchParams();
    const [dates, setDates] = useState([]);
    const [loading, setLoading] = useState(true);
    const [storedDate] = useState(() => sessionStorage.getItem("courtside-as-of") || "");
    const requested = searchParams.get("as_of") || storedDate;
    const [defaultDate, setDefaultDate] = useState("");

    useEffect(() => {
        let active = true;
        getData("/timepoints")
            .then((data) => {
                if (!active) return;
                const available = data.dates || [];
                setDates(available);
                const inRange = requested && (!available.length || (requested >= available[available.length - 1] && requested <= available[0]));
                if (!inRange) {
                    const next = data.latest_result_date || available[0] || "";
                    setDefaultDate(next);
                    if (next) setSearchParams((current) => { const nextParams = new URLSearchParams(current); nextParams.set("as_of", next); return nextParams; }, { replace: true });
                }
                setLoading(false);
            })
            .catch(() => setLoading(false));
        return () => { active = false; };
    }, [requested, setSearchParams]);

    const asOf = requested || defaultDate;
    const setAsOf = useCallback((value) => {
        if (value) sessionStorage.setItem("courtside-as-of", value);
        else sessionStorage.removeItem("courtside-as-of");
        setSearchParams((current) => { const next = new URLSearchParams(current); if (value) next.set("as_of", value); else next.delete("as_of"); return next; });
    }, [setSearchParams]);

    const value = useMemo(() => ({ asOf, dates, loading, setAsOf }), [asOf, dates, loading, setAsOf]);
    return <TimepointContext.Provider value={value}>{children}</TimepointContext.Provider>;
}

