import { useContext } from "react";
import { TimepointContext } from "../context/timepoint";

export function useTimepoint() {
    const value = useContext(TimepointContext);
    if (!value) throw new Error("useTimepoint must be used inside TimepointProvider");
    return value;
}
