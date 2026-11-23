// Pivot: Courtside's 2D companion. An original rubber-hose cartoon basketball
// (vintage-cartoon feel: pie-cut eyes, white gloves, big sneakers). Pure SVG with
// CSS animation (see .pv-* in index.css), so it needs no WebGL or extra bundle.
//   idle      – bouncy squash-and-stretch, blinks, waves now and then
//   working   – dribbles a tiny ball, eyes darting
//   done      – jumps and cheers with both arms up
//   concerned – droops, eyebrows tilted, foot tap
const MOUTHS = {
    idle: "M41 63 Q50 72 59 63",
    working: "M44 65 Q50 68 56 65",
    done: "M39 61 Q50 77 61 61 Z",
    concerned: "M43 68 Q50 62 57 68",
};

function Eye({ cx, mood }) {
    const brow = mood === "concerned"
        ? (cx < 50 ? `M${cx - 7} 39 L${cx + 6} 35` : `M${cx - 6} 35 L${cx + 7} 39`)
        : mood === "done" ? `M${cx - 6} 33 Q${cx} 29 ${cx + 6} 33` : null;
    if (mood === "done") return <g><path d={`M${cx - 6} 47 Q${cx} 39 ${cx + 6} 47`} fill="none" stroke="#1b1206" strokeWidth="3" strokeLinecap="round" />{brow && <path d={brow} fill="none" stroke="#1b1206" strokeWidth="2.4" strokeLinecap="round" />}</g>;
    return <g>
        <g className="pv-eye">
            <ellipse cx={cx} cy="46" rx="7" ry="9.5" fill="#fff" stroke="#1b1206" strokeWidth="2" />
            <g className="pv-pupil">
                <ellipse cx={cx + 1.5} cy="47.5" rx="3.6" ry="5.2" fill="#1b1206" />
                {/* pie-cut highlight, the classic rubber-hose eye */}
                <path d={`M${cx + 1.5} 47.5 L${cx + 3.2} 43 A5 5 0 0 1 ${cx + 4.6} 45.6 Z`} fill="#fff" />
            </g>
        </g>
        {brow && <path d={brow} fill="none" stroke="#1b1206" strokeWidth="2.4" strokeLinecap="round" />}
    </g>;
}

function Glove({ x, y }) {
    return <g transform={`translate(${x} ${y})`}>
        <circle r="6.5" fill="#fff" stroke="#1b1206" strokeWidth="2" />
        <path d="M-5 -3 h10" stroke="#1b1206" strokeWidth="1.4" strokeLinecap="round" />
    </g>;
}

export default function PivotMascot({ mood = "idle", size = 44, className = "" }) {
    const m = MOUTHS[mood] ? mood : "idle";
    return <svg viewBox="0 0 100 120" width={size} height={size * 1.2} aria-hidden="true"
        className={`pivot-mascot pv pv-${m} ${className}`} style={{ width: size, height: size * 1.2 }}>
        <ellipse className="pv-shadow" cx="50" cy="114" rx="22" ry="3.5" fill="#000" opacity="0.25" />
        <g className="pv-jump">
            {/* legs + sneakers */}
            <g className="pv-leg pv-leg-l"><path d="M41 74 Q38 90 40 104" fill="none" stroke="#1b1206" strokeWidth="3.2" strokeLinecap="round" />
                <path d="M30 104 Q30 98 40 99 Q46 100 45 105 Z" fill="#e8eef7" stroke="#1b1206" strokeWidth="2" strokeLinejoin="round" /></g>
            <g className="pv-leg pv-leg-r"><path d="M59 74 Q62 90 60 104" fill="none" stroke="#1b1206" strokeWidth="3.2" strokeLinecap="round" />
                <path d="M70 104 Q70 98 60 99 Q54 100 55 105 Z" fill="#e8eef7" stroke="#1b1206" strokeWidth="2" strokeLinejoin="round" /></g>
            {/* arms (rubber hose) */}
            <g className="pv-arm pv-arm-l"><path d="M24 56 Q12 62 12 74" fill="none" stroke="#1b1206" strokeWidth="3.2" strokeLinecap="round" /><Glove x={12} y={76} /></g>
            <g className="pv-arm pv-arm-r"><path d="M76 56 Q88 62 88 74" fill="none" stroke="#1b1206" strokeWidth="3.2" strokeLinecap="round" /><Glove x={88} y={76} /></g>
            {mood === "working" && <g className="pv-dribble"><circle cx="88" cy="96" r="5" fill="#d9772f" stroke="#1b1206" strokeWidth="1.6" /><path d="M83 96 h10 M88 91 v10" stroke="#5a2a0c" strokeWidth="1" /></g>}
            {/* body: the ball */}
            <g className="pv-body">
                <circle cx="50" cy="50" r="27" fill="#e0812f" stroke="#1b1206" strokeWidth="2.6" />
                <path d="M30 34 A27 27 0 0 1 58 24" fill="none" stroke="#fff" strokeOpacity="0.35" strokeWidth="4" strokeLinecap="round" />
                <g fill="none" stroke="#5a2a0c" strokeWidth="1.8" strokeLinecap="round" opacity="0.7">
                    <path d="M50 23 V30 M50 72 V77" /><path d="M23 50 H28 M72 50 H77" />
                    <path d="M31 30 Q40 50 31 70" /><path d="M69 30 Q60 50 69 70" />
                </g>
                <Eye cx={41} mood={m} /><Eye cx={59} mood={m} />
                <ellipse cx="33" cy="60" rx="4" ry="2.4" fill="#ff6f6f" opacity="0.45" />
                <ellipse cx="67" cy="60" rx="4" ry="2.4" fill="#ff6f6f" opacity="0.45" />
                <path d={MOUTHS[m]} fill={m === "done" ? "#7a1f1f" : "none"} stroke="#1b1206" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" />
            </g>
        </g>
    </svg>;
}
