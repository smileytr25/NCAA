// A stack of offset ellipses forms a slowly precessing wireframe.
export default function PivotSignal({ busy }) {
    return <div className="pivot-signal" aria-hidden="true" data-busy={busy}>
        <svg viewBox="-200 -76 400 152" fill="none">
            <defs>
                <linearGradient id="spectrum" x1="0" y1="0" x2="1" y2="1">
                    <stop stopColor="#6af6ff"/><stop offset=".5" stopColor="#879bff"/>
                    <stop offset="1" stopColor="var(--color-accent)"/>
                </linearGradient>
            </defs>
            <g stroke="url(#spectrum)" opacity=".5">
                {Array.from({length:14},(_,i)=><path key={i} d={`M-205 0 Q-135 ${-40+i*6} -75 0 T75 0 T205 0`}/>)}
            </g>
            <g stroke="url(#spectrum)" className="pivot-core">
                {Array.from({length:32},(_,i)=><ellipse key={i} cx="11" rx="47" ry="29" transform={`rotate(${i*11.25})`}/>)}
            </g>
        </svg>
    </div>;
}
