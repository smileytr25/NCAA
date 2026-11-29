/** Shared by the TV and phone apps: "today" that moves at midnight, and live scores that refresh as ESPN updates. */
import { useEffect, useMemo, useRef, useState } from "react";
import { arizonaToday, seasonForDate } from "../lib/timepoint";
import { getData, invalidateLiveData } from "../services/apiClient";

export function useToday() {
    const [today, setToday] = useState(() => arizonaToday());
    useEffect(() => {
        const timer = setInterval(() => setToday(arizonaToday()), 60000);
        return () => clearInterval(timer);
    }, []);
    return today;
}

/** The timepoint context fixed at today: no rewinding the season on the TV or phone. */
export function useTodayTimepoint(today) {
    return useMemo(() => ({
        asOf: today, season: seasonForDate(today), loading: false,
        dates: [], seasons: [], seasonDates: [], setAsOf: () => {}, setSeason: () => {},
    }), [today]);
}

/** Every 5 seconds, ask whether the server finished a new ESPN pull; if so, live views refetch. */
export function useEspnSync() {
    const previous = useRef(undefined);
    useEffect(() => {
        let active = true;
        const check = async () => {
            try {
                const data = await getData("/espn/status");
                if (!active) return;
                if (data.succeeded && data.last_completed_at && previous.current !== undefined && data.last_completed_at !== previous.current) {
                    invalidateLiveData();
                    window.dispatchEvent(new CustomEvent("espn-scores-updated", { detail: data.last_completed_at }));
                }
                previous.current = data.last_completed_at;
            } catch { /* The next check tries again. */ }
        };
        check();
        const timer = setInterval(check, 5000);
        return () => { active = false; clearInterval(timer); };
    }, []);
}
