import { useLayoutEffect, useRef, useState } from "react";

const ACTIVE = '[data-active="true"], [aria-current="page"]';

/**
 * Measures the active child of a container so a single highlight can
 * travel between items instead of each item switching on in place.
 * Returns the container ref and the indicator style (null until measured).
 */
export function useSlidingIndicator(key) {
    const ref = useRef(null);
    const [style, setStyle] = useState(null);
    useLayoutEffect(() => {
        const container = ref.current;
        if (!container) return undefined;
        const update = () => {
            const active = container.querySelector(ACTIVE);
            if (!active) { setStyle(null); return; }
            setStyle((current) => {
                const next = { width: `${active.offsetWidth}px`, transform: `translateX(${active.offsetLeft}px)` };
                return current && current.width === next.width && current.transform === next.transform ? current : next;
            });
        };
        update();
        if (typeof ResizeObserver === "undefined") return undefined;
        const observer = new ResizeObserver(update);
        observer.observe(container);
        for (const child of container.children) observer.observe(child);
        return () => observer.disconnect();
    }, [key]);
    return [ref, style];
}
