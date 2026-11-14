import { useEffect, useRef, useState } from "react";
import PivotMascot from "./PivotMascot";
import { usePivotOutfit } from "./wardrobe/outfit";

const SIZE = 68;          // Rendered mascot size in px (3D canvas).
const RIDE_SIZE = 104;    // Wider canvas when Pivot is riding something.
const MARGIN = 12;        // Keep clear of the viewport edges.
const RANGE = 140;        // How far left of the bottom-right corner he may wander, in px.
const SPEED = { idle: 34, working: 60, done: 48, concerned: 0 }; // px per second.

function prefersReducedMotion() {
    return typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
}

/**
 * Pivot, minimized: paces back and forth (hops, waddles, marches, rides…) in
 * the bottom-right corner, within RANGE px of the edge. He never leaves that patch, pauses while hovered or focused so it is easy to click,
 * and sits still in the corner when the user prefers reduced motion.
 */
export default function RoamingPivot({ mood, label, onOpen }) {
    const laneRef = useRef(null);
    const state = useRef({ x: null, direction: -1, restUntil: 0, nextRest: 0, last: 0, held: false });
    const [resting, setResting] = useState(false);
    const [facing, setFacing] = useState(-1);
    const [still] = useState(prefersReducedMotion);
    const { outfit } = usePivotOutfit();
    const size = outfit?.motion === "ride" ? RIDE_SIZE : SIZE;
    const sizeRef = useRef(size);
    useEffect(() => { sizeRef.current = size; }, [size]);

    useEffect(() => {
        if (still) return undefined;
        const s = state.current;
        let frame = 0;
        // A short patrol in the bottom-right corner, never across the whole screen.
        const bounds = () => { const max = Math.max(MARGIN, window.innerWidth - sizeRef.current - MARGIN); return [Math.max(MARGIN, max - RANGE), max]; };
        const place = () => { if (laneRef.current) laneRef.current.style.transform = `translate3d(${s.x}px,0,0)`; };
        const tick = (time) => {
            const [min, max] = bounds();
            if (s.x == null) { s.x = max; s.nextRest = time + 5000; }
            const elapsed = s.last ? Math.min(64, time - s.last) / 1000 : 0;
            s.last = time;
            const speed = SPEED[mood] ?? SPEED.idle;
            const isResting = s.held || time < s.restUntil || speed === 0;
            if (!isResting) {
                s.x += s.direction * speed * elapsed;
                if (s.x <= min || s.x >= max) {
                    s.x = Math.min(max, Math.max(min, s.x));
                    s.direction *= -1;
                    setFacing(s.direction);
                }
                // Idle wandering: occasional short breathers, more often than while working.
                if (time > s.nextRest) {
                    const pause = mood === "working" ? 900 : 1600 + Math.random() * 2600;
                    s.restUntil = time + pause;
                    s.nextRest = s.restUntil + (mood === "working" ? 7000 : 4000 + Math.random() * 7000);
                    if (Math.random() < .35) { s.direction *= -1; setFacing(s.direction); }
                }
            }
            s.x = Math.min(max, Math.max(min, s.x));
            setResting((previous) => (previous === isResting ? previous : isResting));
            place();
            frame = requestAnimationFrame(tick);
        };
        frame = requestAnimationFrame(tick);
        const resize = () => { const [min, max] = bounds(); s.x = Math.min(max, Math.max(min, s.x ?? max)); place(); };
        window.addEventListener("resize", resize);
        return () => { cancelAnimationFrame(frame); window.removeEventListener("resize", resize); s.last = 0; };
    }, [mood, still]);

    const hold = (value) => { state.current.held = value; };
    return <div ref={laneRef} className={`pivot-lane ${still ? "pivot-lane-still" : ""}`} aria-live="off">
        <button type="button" onClick={onOpen} aria-label={label}
            onMouseEnter={() => hold(true)} onMouseLeave={() => hold(false)} onFocus={() => hold(true)} onBlur={() => hold(false)}
            className="pivot-roamer group relative block rounded-2xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent" style={{ width: size, height: size }}>
            <PivotMascot mood={mood} size={size} outfit={outfit} moving={!still && !resting} facing={facing} />
            {mood !== "idle" && <span aria-hidden="true" className={`absolute right-1 top-1 h-2.5 w-2.5 rounded-full ring-2 ring-canvas ${mood === "working" ? "animate-pulse bg-accent" : mood === "done" ? "bg-positive" : "bg-negative"}`} />}
            <span className="pointer-events-none absolute bottom-full left-1/2 mb-1 -translate-x-1/2 whitespace-nowrap rounded-md bg-raised px-2 py-1 text-[11.5px] text-slate-200 opacity-0 shadow ring-1 ring-line transition-opacity group-hover:opacity-100 group-focus-visible:opacity-100">
                {mood === "working" ? "Working on it…" : mood === "done" ? "Your report is ready" : mood === "concerned" ? "Something went wrong" : outfit ? `Pivot, ${outfit.nickname} edition` : "Ask Pivot about a game"}
            </span>
        </button>
    </div>;
}
