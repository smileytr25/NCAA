// A score on a seven-segment display, in the shapes of the app icon (desktop/make_icon.swift). Lit segments take the
// text color; the rest of each digit stays faintly visible, as on a gym scoreboard. Without a value nothing is lit.
const across = (y) => `M-19.5 ${y}l5.5 -5.5h28l5.5 5.5 -5.5 5.5h-28z`;
const down = (x, y) => `M${x} ${y}l5.5 5.5v19l-5.5 5.5 -5.5 -5.5v-19z`;
const SEGMENTS = [across(-33), down(21, -31.5), down(21, 1.5), across(33), down(-21, 1.5), down(-21, -31.5), across(0)];
// Top, upper right, lower right, bottom, lower left, upper left, middle.
const LIT = { 0: "1111110", 1: "0110000", 2: "1101101", 3: "1111001", 4: "0110011", 5: "1011011", 6: "1011111", 7: "1110000", 8: "1111111", 9: "1111011" };

export default function ScoreDigits({ value, places = 2, className = "" }) {
    const digits = String(value ?? "").padStart(places, " ").split("");
    return <span className={`score-digits ${className}`}>
        {value != null && <span className="sr-only">{value}</span>}
        <svg viewBox={`0 -39 ${digits.length * 62 + 8} 78`} aria-hidden="true">
            {digits.map((digit, place) => <g key={place} transform={`translate(${35 + place * 62} 0) skewX(-10)`}>
                {SEGMENTS.map((path, index) => LIT[digit]?.[index] === "1"
                    ? <path key={index} d={path} fill="currentColor" />
                    : <path key={index} d={path} fill="#fff" opacity=".09" />)}
            </g>)}
        </svg>
    </span>;
}
