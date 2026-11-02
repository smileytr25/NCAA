import { useState } from "react";
import { useApi } from "./useApi";
import { useTimepoint } from "./useTimepoint";

export function useGameCalendar({ initialDate = "latest_result_date" } = {}) {
    const calendarState = useApi("/games/calendar");
    const { asOf } = useTimepoint();
    const initialDateValue = calendarState.data?.[initialDate] || calendarState.data?.latest_result_date || calendarState.data?.max_date || "";
    const [pendingOverride, setPendingOverride] = useState(null);
    const [selectedOverride, setSelectedOverride] = useState(null);
    const selectedDate = selectedOverride ?? asOf ?? initialDateValue;
    const pendingDate = pendingOverride ?? selectedDate;
    const dayState = useApi(selectedDate ? "/games/day" : null, selectedDate ? { date: selectedDate } : {}, { refreshInterval: 120000 });

    const selectDate = (date) => {
        if (date && date !== selectedDate) {
            setPendingOverride(date);
            setSelectedOverride(date);
        }
    };

    return {
        calendar: calendarState.data,
        pendingDate,
        selectedDate,
        setPendingDate: setPendingOverride,
        selectDate,
        day: dayState.data,
        loading: calendarState.loading || dayState.loading || (Boolean(selectedDate) && !dayState.data && !dayState.error),
        error: calendarState.error || dayState.error,
    };
}
