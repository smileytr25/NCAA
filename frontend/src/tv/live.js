/** Shared by the TV and phone apps: "today" that moves at midnight, and live scores that refresh as ESPN updates. */
import { useEffect, useMemo, useState } from "react";
import { publish, snapshot, useScoreSync } from "../hooks/useScoreSync";
import { formatUpdateTime, scoreSyncHealth } from "../lib/freshness";
import { arizonaToday, seasonForDate } from "../lib/timepoint";
import { getData, publishScoreRevision } from "../services/apiClient";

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
    useEffect(() => {
        let active = true;
        const check = async () => {
            try {
                const data = await getData("/espn/status");
                if (!active) return;
                publish({ status: data, unavailable: false });
                if (data.succeeded) publishScoreRevision(data.last_completed_at);
            } catch { if (active) publish({ ...snapshot, unavailable: true }); }
        };
        check();
        const timer = setInterval(check, 5000);
        return () => { active = false; clearInterval(timer); };
    }, []);
}

const PROBLEMS = {
    failed: "Scores didn’t refresh", stale: "Scores are behind", unavailable: "Can’t check for new scores",
};

/**
 * How fresh the scores are: ``{ problem, checked }``, a short warning (or null) and when ESPN last answered (null when
 * the server doesn't say, as on the static site, which reads ESPN itself).
 */
export function useScoreHealth() {
    const { status, unavailable } = useScoreSync();
    const now = Date.parse(status?.server_time);
    return { problem: PROBLEMS[scoreSyncHealth(status, now, unavailable)] || null, checked: formatUpdateTime(status?.last_success_at) };
}
