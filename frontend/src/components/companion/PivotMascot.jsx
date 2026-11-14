import { useEffect, useRef, useState } from "react";
import PivotFlat from "./PivotFlat";

// Pivot in 3D. The model is a glTF binary (pivot3d/pivot.glb, built by
// scripts/build-pivot-model.mjs) and three.js loads on demand, so the main
// bundle stays small. Falls back to the flat SVG without WebGL.
let stagePromise = null;
const loadStage = () => (stagePromise ||= import("./pivot3d/stage.js"));

function prefersReducedMotion() {
    return typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
}

export default function PivotMascot({ mood = "idle", size = 44, className = "", outfit = null, moving = false, facing = -1, pose }) {
    const canvasRef = useRef(null);
    const viewRef = useRef(null);
    const [flat, setFlat] = useState(false);
    const [still] = useState(prefersReducedMotion);
    const latest = useRef(null);
    useEffect(() => { latest.current = { mood, size, outfit, moving, facing, still, pose }; });

    useEffect(() => {
        let disposed = false;
        loadStage().then(({ PivotView, webglAvailable }) => {
            if (disposed || !canvasRef.current) return;
            if (!webglAvailable()) { setFlat(true); return; }
            viewRef.current = new PivotView(canvasRef.current, { ...latest.current, onError: () => setFlat(true) });
        }).catch(() => setFlat(true));
        return () => { disposed = true; viewRef.current?.dispose(); viewRef.current = null; };
    }, []);

    useEffect(() => { viewRef.current?.update({ mood, size, outfit, moving, facing, pose }); }, [mood, size, outfit, moving, facing, pose]);

    if (flat) return <PivotFlat mood={mood} size={size} className={className} />;
    return <canvas ref={canvasRef} width={size} height={size} aria-hidden="true" className={`pivot-mascot ${className}`} style={{ width: size, height: size }} />;
}
