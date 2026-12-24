import { useSyncExternalStore } from "react";

export let snapshot = { status: null, unavailable: false };
const listeners = new Set();
const subscribe = (listener) => {
    listeners.add(listener);
    return () => listeners.delete(listener);
};
const readSnapshot = () => snapshot;
export function publish(next) {
    snapshot = next;
    for (const listener of listeners) listener();
}

export function useScoreSync() {
    return useSyncExternalStore(subscribe, readSnapshot, readSnapshot);
}