import { useEffect, useRef } from "react";

export default function CursorTrail({ color }) {
    const ref = useRef(null);
    useEffect(() => {
        if (!color || window.matchMedia("(prefers-reduced-motion: reduce)").matches || !window.matchMedia("(pointer: fine)").matches) return;
        const canvas = ref.current, ctx = canvas.getContext("2d");
        const dpr = window.devicePixelRatio || 1;
        const resize = () => { canvas.width = innerWidth * dpr; canvas.height = innerHeight * dpr; ctx.setTransform(dpr, 0, 0, dpr, 0, 0); };
        resize();
        const points = [];
        const LIFE = 380, WIDTH = 9;
        let target = null, head = null;
        const move = (e) => { target = { x: e.clientX, y: e.clientY }; if (!head) head = { ...target }; };
        const smooth = (pts) => {
            const out = [pts[0]];
            for (let i = 1; i < pts.length; i++) out.push({ x: (pts[i - 1].x + pts[i].x) / 2, y: (pts[i - 1].y + pts[i].y) / 2 });
            out.push(pts[pts.length - 1]);
            return out;
        };
        let raf;
        const draw = (now) => {
            ctx.clearRect(0, 0, innerWidth, innerHeight);
            if (head && target) {
                head.x += (target.x - head.x) * 0.35; head.y += (target.y - head.y) * 0.35;
                const last = points[points.length - 1];
                if (!last || Math.hypot(head.x - last.x, head.y - last.y) > 0.5) points.push({ x: head.x, y: head.y, t: now });
            }
            while (points.length && now - points[0].t > LIFE) points.shift();
            if (points.length < 3) { raf = requestAnimationFrame(draw); return; }
            const pts = smooth(points), n = pts.length;
            const left = [], right = [];
            for (let i = 0; i < n; i++) {
                const a = pts[Math.max(i - 1, 0)], b = pts[Math.min(i + 1, n - 1)];
                let dx = b.x - a.x, dy = b.y - a.y; const len = Math.hypot(dx, dy) || 1; dx /= len; dy /= len;
                const k = i / (n - 1);
                const w = (WIDTH / 2) * Math.pow(k, 1.2);
                left.push({ x: pts[i].x - dy * w, y: pts[i].y + dx * w });
                right.push({ x: pts[i].x + dy * w, y: pts[i].y - dx * w });
            }
            const edge = (list, move) => {
                for (let i = 1; i < list.length - 1; i++) {
                    const mx = (list[i].x + list[i + 1].x) / 2, my = (list[i].y + list[i + 1].y) / 2;
                    ctx.quadraticCurveTo(list[i].x, list[i].y, mx, my);
                }
                ctx.lineTo(list[list.length - 1].x, list[list.length - 1].y);
            };
            ctx.beginPath();
            ctx.moveTo(left[0].x, left[0].y);
            edge(left);
            ctx.arc(pts[n - 1].x, pts[n - 1].y, WIDTH / 2, Math.atan2(left[n - 1].y - pts[n - 1].y, left[n - 1].x - pts[n - 1].x), Math.atan2(right[n - 1].y - pts[n - 1].y, right[n - 1].x - pts[n - 1].x), false);
            const rev = right.slice().reverse();
            ctx.lineTo(rev[0].x, rev[0].y);
            edge(rev);
            ctx.closePath();
            const g = ctx.createLinearGradient(pts[0].x, pts[0].y, pts[n - 1].x, pts[n - 1].y);
            g.addColorStop(0, "transparent"); g.addColorStop(1, color);
            ctx.fillStyle = g;
            ctx.fill();
            raf = requestAnimationFrame(draw);
        };
        raf = requestAnimationFrame(draw);
        addEventListener("mousemove", move, { passive: true });
        addEventListener("resize", resize);
        return () => { cancelAnimationFrame(raf); removeEventListener("mousemove", move); removeEventListener("resize", resize); };
    }, [color]);
    if (!color) return null;
    return <canvas ref={ref} aria-hidden="true" style={{ position: "fixed", inset: 0, width: "100vw", height: "100vh", pointerEvents: "none", zIndex: 9999 }} />;
}
