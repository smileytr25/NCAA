import { useLocation } from "react-router-dom";

function Bracket() {
    return <g transform="translate(38 10) skewX(-14)">
        {[0,1,2,3].map(i=><g key={i} transform={`translate(${i*94} 0)`}>
            {Array.from({length:8>>i},(_,j)=>{
                const step = 18*2**i;
                const y = (j+.5)*step;
                return <g key={j} transform={`translate(0 ${y})`}>
                    <rect width="60" y="-5" height="10" rx="3" fill="currentColor" fillOpacity=".1"/>
                    {i<3 && <path d={`M60 0h17v${(j%2 ? -1:1)*step/2}h17`}/>}
                </g>;
            })}
        </g>)}
        <path className="trace-highlight" pathLength="1" d="M3 45h74v9h94v-18h94v36h74"/>
        <circle cx="357" cy="72" r="8" className="art-point"/>
    </g>;
}

function Shot() {
    return <g>
        <path d="M358 18v81m-4-81v80m4-9h-20M278 90l12 48h38l12-48M280 96l26 42m-9-48 28 48m-9-48 16 29m4-29-27 48m12-48-29 48m12-48-19 31"/>
        <ellipse cx="309" cy="89" rx="32" ry="5"/>
        {[0,6,12,18].map(i=><path key={i} d={`M20 155Q169 ${-94+i} 309 80`} strokeDasharray="3 6" opacity=".6"/>)}
        <path className="trace-highlight" pathLength="1" d="M20 155Q169 -94 309 80"/>
        <g transform="translate(232 23) rotate(-25)" stroke="var(--color-accent)">
            <circle r="20" fill="var(--color-canvas)"/><path d="M-20 0h40M0-20v40M-13-15Q4 0-13 15M13-15Q-4 0 13 15"/>
        </g>
    </g>;
}

function Steps() {
    return <g transform="translate(50 20)">
        {Array.from({length:9},(_,i)=>{
            const h = 15+i*12, x = i*36;
            return <g key={i} transform={`translate(${x} ${130-h})`}>
                <path d={`M0 0v${h}l22 6 13-11V-11L13-17Z M0 0l22 6 13-17M22 6v${h}`} fill="currentColor" fillOpacity=".05"/>
                <path d="M0 0l22 6 13-17-22-6Z" stroke="var(--color-accent)" fill="var(--color-accent)" fillOpacity={.04+i*.037}/>
            </g>;
        })}
    </g>;
}

function Play() {
    return <g>
        <path d="M18 135Q58 12 181 64T370 34M122 150Q160 16 269 28" strokeDasharray="4 6"/>
        <path d="M91 70q25 86 138 42t122-54m-15 1 15-1-6 14" pathLength="1" className="trace-highlight"/>
        {[[92,70],[229,112],[274,28],[353,125]].map(([x,y])=><circle key={x} cx={x} cy={y} r="10"/>)}
        {[[162,56],[202,131],[300,88],[364,36]].map(([x,y])=><path key={x} d="M-7-7L7 7M-7 7L7-7" transform={`translate(${x} ${y})`}/>)}
    </g>;
}

const artwork = {
    "/bracketology":Bracket, "/watchlists":Play, "/matchup":Play, "/scouting":Play,
    "/stats":Steps, "/rankings":Steps, "/model-evaluation":Steps, "/players":Shot, "/today":Shot,
    // The TV and phone apps' own addresses for the same pages.
    "/forecast":Bracket, "/march-lab":Play, "/teams":Play, "/games":Shot, "/timeline":Shot,
};

export default function BannerArt() {
    const {pathname} = useLocation();
    const Art = artwork[pathname];
    if (!Art) return null;
    return <svg className="banner-art" aria-hidden="true" viewBox="0 0 420 165" fill="none" stroke="currentColor" strokeWidth="1.45" strokeLinejoin="round">
        <Art/>
    </svg>;
}
