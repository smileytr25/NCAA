import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useApi } from "./useApi";
import { useTimepoint } from "./useTimepoint";

export function useGameCalendar({ initialDate = "latest_result_date" } = {}) {
    const calendarState = useApi("/games/calendar");
    const { asOf } = useTimepoint();
    const initialDateValue = calendarState.data?.[initialDate] || calendarState.data?.latest_result_date || calendarState.data?.max_date || "";
    const [pendingOverride, setPendingOverride] = useState(null);
    const [params, setParams] = useSearchParams();
    const selectedOverride = params.get("day");
    const selectedDate = selectedOverride ?? asOf ?? initialDateValue;
    const pendingDate = pendingOverride ?? selectedDate;
    const dayState = useApi(selectedDate ? "/games/day" : null, selectedDate ? { date: selectedDate } : {}, { refreshInterval: 120000 });

    const selectDate = (date) => {
        if (date && date !== selectedDate) {
            setPendingOverride(date);
            setParams((current) => {
                const next = new URLSearchParams(current);
                next.set("day", date);
                return next;
            }, { replace: true });
        }
    };

    return {
        calendar: calendarState.data,
        pendingDate,
        selectedDate,
        setPendingDate: setPendingOverride,
        selectDate,
        day: dayState.data,
        receivedAt: dayState.receivedAt,
        refreshing: dayState.refreshing,
        refreshError: dayState.data && dayState.error,
        refresh: () => { if (calendarState.error) calendarState.refresh(); dayState.refresh(); },
        loading: (!selectedDate && calendarState.loading) || dayState.loading || (Boolean(selectedDate) && !dayState.data && !dayState.error),
        error: dayState.data ? null : dayState.error || (!selectedDate && calendarState.error),
    };
}
