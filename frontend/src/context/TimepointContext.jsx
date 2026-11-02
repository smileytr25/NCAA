import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { getData } from "../services/apiClient";
import { TimepointContext } from "./timepoint";
import { arizonaToday, seasonForDate, resolveTimepoint } from "../lib/timepoint";

export function TimepointProvider({ children }) {
    const [searchParams, setSearchParams] = useSearchParams();
    const [dates, setDates] = useState([]);
    const [scheduleSeasons, setScheduleSeasons] = useState([]);
    const [seasonDefaults, setSeasonDefaults] = useState({});
    const [loading, setLoading] = useState(true);
    const today = arizonaToday();
    // Keep choices during navigation, but start each website load at today.
    // Only explicit URL parameters can open a historical view on initial load.
    const [selection, setSelection] = useState(() => ({
        asOf: searchParams.get("as_of") || (searchParams.has("season") ? "" : today),
        season: searchParams.get("season") || seasonForDate(searchParams.get("as_of") || today),
    }));
    const requestedSeason = searchParams.get("season") || selection.season;
    const requestedDate = searchParams.get("as_of") ||
        (requestedSeason === selection.season ? selection.asOf : "");

    useEffect(() => {
        let active = true;
        getData("/timepoints")
            .then((data) => {
                if (!active) return;
                const available = data.dates || [];
                const availableSeasons = data.seasons?.length
                    ? data.seasons
                    : [...new Set(available.map(seasonForDate))];
                setDates(available);
                setScheduleSeasons(availableSeasons);
                setSeasonDefaults(data.season_defaults || {});
                setLoading(false);
            })
            .catch(() => setLoading(false));
        return () => { active = false; };
    }, []);

    const { season, asOf, seasons, seasonDates } = resolveTimepoint({
        today, requestedDate, requestedSeason, dates, seasons: scheduleSeasons, defaults: seasonDefaults,
    });

    useEffect(() => {
        if (loading || !asOf) return;
        if (searchParams.get("as_of") === asOf && searchParams.get("season") === season) return;
        setSearchParams((current) => {
            const next = new URLSearchParams(current);
            next.set("as_of", asOf);
            next.set("season", season);
            return next;
        }, { replace: true });
    }, [loading, asOf, season, searchParams, setSearchParams]);

    const setAsOf = useCallback((value) => {
        if (!value) return;
        const nextSeason = seasonForDate(value);
        setSelection({ asOf: value, season: nextSeason });
        setSearchParams((current) => {
            const next = new URLSearchParams(current);
            next.set("as_of", value);
            next.set("season", nextSeason);
            return next;
        });
    }, [setSearchParams]);

    const setSeason = useCallback((value) => {
        const nextDate = value === seasonForDate(today) ? today : seasonDefaults[value]
            || dates.find((date) => seasonForDate(date) === value)
            || "";
        if (!nextDate) return;
        setSelection({ asOf: nextDate, season: value });
        setSearchParams((current) => {
            const next = new URLSearchParams(current);
            next.set("season", value);
            next.set("as_of", nextDate);
            return next;
        });
    }, [dates, seasonDefaults, setSearchParams, today]);

    const value = { asOf, dates, season, seasons, seasonDates, loading, setAsOf, setSeason };
    return <TimepointContext.Provider value={value}>{children}</TimepointContext.Provider>;
}

