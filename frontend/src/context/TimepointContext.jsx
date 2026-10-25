import { useCallback, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { getData } from "../services/apiClient";
import { TimepointContext } from "./timepoint";

function seasonForDate(value) {
    if (!value) return "";
    const [year, month] = value.split("-").map(Number);
    const startYear = month >= 10 ? year : year - 1;
    return `${startYear}-${String(startYear + 1).slice(-2)}`;
}

export function TimepointProvider({ children }) {
    const [searchParams, setSearchParams] = useSearchParams();
    const [dates, setDates] = useState([]);
    const [asOf, setAsOfState] = useState("");
    const [season, setSeasonState] = useState("");
    const [scheduleSeasons, setScheduleSeasons] = useState([]);
    const [seasonDefaults, setSeasonDefaults] = useState({});
    const [loading, setLoading] = useState(true);
    const storedDate = sessionStorage.getItem("courtside-as-of") || "";
    const storedSeason = sessionStorage.getItem("courtside-season") || "";
    const requestedDate = searchParams.get("as_of") || storedDate;
    const requestedSeason = searchParams.get("season") || storedSeason;

    useEffect(() => {
        let active = true;
        getData("/timepoints")
            .then((data) => {
                if (!active) return;
                const available = data.dates || [];
                const availableSeasons = data.seasons?.length
                    ? data.seasons
                    : [...new Set(available.map(seasonForDate))];
                const fallbackDate = data.latest_result_date || available[0] || "";
                const requestedDateSeason = seasonForDate(requestedDate);
                const fallbackSeason = seasonForDate(fallbackDate);
                const nextSeason = availableSeasons.includes(requestedSeason)
                    ? requestedSeason
                    : availableSeasons.includes(requestedDateSeason)
                        ? requestedDateSeason
                        : availableSeasons.includes(fallbackSeason)
                            ? fallbackSeason
                            : availableSeasons[0] || "";
                const seasonDates = available.filter((date) => seasonForDate(date) === nextSeason);
                const nextDate = seasonDates.includes(requestedDate)
                    ? requestedDate
                    : data.season_defaults?.[nextSeason] || seasonDates[0] || fallbackDate;

                setDates(available);
                setScheduleSeasons(availableSeasons);
                setSeasonDefaults(data.season_defaults || {});
                setSeasonState(nextSeason);
                setAsOfState(nextDate);
                if (nextDate) sessionStorage.setItem("courtside-as-of", nextDate);
                if (nextSeason) sessionStorage.setItem("courtside-season", nextSeason);
                setSearchParams((current) => {
                    const next = new URLSearchParams(current);
                    if (nextDate) next.set("as_of", nextDate);
                    if (nextSeason) next.set("season", nextSeason);
                    return next;
                }, { replace: true });
                setLoading(false);
            })
            .catch(() => setLoading(false));
        return () => { active = false; };
    }, [requestedDate, requestedSeason, setSearchParams]);

    const seasons = scheduleSeasons;
    const seasonDates = useMemo(() => dates.filter((date) => seasonForDate(date) === season), [dates, season]);

    const setAsOf = useCallback((value) => {
        if (!value) return;
        const nextSeason = seasonForDate(value);
        sessionStorage.setItem("courtside-as-of", value);
        sessionStorage.setItem("courtside-season", nextSeason);
        setAsOfState(value);
        setSeasonState(nextSeason);
        setSearchParams((current) => {
            const next = new URLSearchParams(current);
            next.set("as_of", value);
            next.set("season", nextSeason);
            return next;
        });
    }, [setSearchParams]);

    const setSeason = useCallback((value) => {
        const nextDate = seasonDefaults[value]
            || dates.find((date) => seasonForDate(date) === value)
            || "";
        if (!nextDate) return;
        sessionStorage.setItem("courtside-season", value);
        sessionStorage.setItem("courtside-as-of", nextDate);
        setSeasonState(value);
        setAsOfState(nextDate);
        setSearchParams((current) => {
            const next = new URLSearchParams(current);
            next.set("season", value);
            next.set("as_of", nextDate);
            return next;
        });
    }, [dates, seasonDefaults, setSearchParams]);

    const value = useMemo(() => ({ asOf, dates, season, seasons, seasonDates, loading, setAsOf, setSeason }), [asOf, dates, season, seasons, seasonDates, loading, setAsOf, setSeason]);
    return <TimepointContext.Provider value={value}>{children}</TimepointContext.Provider>;
}

