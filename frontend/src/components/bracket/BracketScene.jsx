import { useEffect, useRef, useState } from "react";
import { Maximize, Minimize, Minus, Move, Orbit, Plus, RotateCcw, Trophy, X } from "lucide-react";
import { Select, TeamMark } from "../ui";
import { FINAL_FOUR } from "../../lib/bracketBoard";
import BracketMatchup from "./BracketMatchup";

const STEP = 316, DEPTH = 80, HEIGHT = 864;
const initial = { yaw: -11, pitch: 8, zoom: 1, x: 0, y: 0 };
const limit = (n, max) => Math.max(-max, Math.min(max, n));
const at = (x,y,z) => ({ transform: `translate3d(${x}px,${y}px,${z}px)` });

function columnsFor(data, region, bracket, rounds, openingName) {
    const final = region === FINAL_FOUR;
    const games = (round) => data.games.filter(g => g.round === round && (final || g.region === region)).sort((a,b) => a.slot-b.slot);
    if (final) return [
        ["National semifinal", games(5)], ["National championship", games(6)], ["Projected champion", [null]],
    ];
    const columns = rounds.map(([round,label]) => [label, games(round)]);
    if (bracket.hasOpening) columns.unshift([openingName, bracket.firstRound.map(g => bracket.feeds.get(g.id))]);
    return columns;
}

// The rails run through the same 3D coordinate system as the game cards.
function Rail({ offset, active }) {
    const gap = STEP - 256;
    const half = Math.hypot(gap, DEPTH)/2;
    const slope = `rotateY(${-Math.atan2(DEPTH, gap)}rad)`;
    return <div className="rail" data-lit={active} aria-hidden="true">
        <i style={{ width:half, transform:"translateX(128px) "+slope }}/>
        <i style={{ width:2, height:Math.abs(offset), ...at(STEP/2,Math.min(0,offset),DEPTH/2) }}/>
        <i style={{ width:half, transform:at(STEP/2,offset,DEPTH/2).transform+" "+slope }}/>
    </div>;
}

function Tree({ columns, champion, selected, select, height }) {
    const team = selected?.winner?.team;
    return columns.map(([label,games],i) => {
        const x = (i-(columns.length-1)/2)*STEP;
        const z = (i-(columns.length-1)/2)*DEPTH;
        const next = columns[i+1]?.[1];
        return <div key={label} className="tree-round" style={at(x,0,z)}>
            <div className="round-name" style={at(0,-height/2-26,0)}>{label}</div>
            {games.map((game,j) => {
                const y = height*((j+.5)/games.length-.5);
                if (!game) return label === "Projected champion" && <div className="champion" key="winner">
                    <Trophy aria-hidden="true" size={35}/>
                    {champion ? <><TeamMark name={champion.team} src={champion.logo_url} size="h-16 w-16"/>
                        <strong>{champion.team}</strong>No. {champion.seed} seed</> : "To be decided"}
                </div>;
                const target = next && next[next.length === games.length ? j : Math.floor(j/2)];
                const offset = next && next.length !== games.length ? (j%2 ? -1 : 1)*height/(2*games.length) : 0;
                const lit = Boolean(team && game.teams.some(t => t.team === team));
                return <div className="tree-game" key={game.id} style={at(0,y,0)}>
                    {next && (target || columns[i+1][0] === "Projected champion") && <Rail offset={offset} active={lit && game.winner?.team === team}/>}
                    <div className="tree-node" data-lit={lit}>
                        <BracketMatchup game={game} projected compact />
                        <button type="button" aria-label={game.teams.map(t=>t.team).join(" vs ")+", "+label}
                            aria-pressed={game === selected} onClick={()=>select(game === selected ? null : game.id)} />
                    </div>
                </div>;
            })}
        </div>;
    });
}

export default function BracketScene({ data, region, bracket, rounds, openingName, options, onRegionChange }) {
    const [camera, setCamera] = useState(initial);
    const [pan, setPan] = useState(false);
    const [fit, setFit] = useState(.7);
    const [full, setFull] = useState(false);
    const [selection, setSelection] = useState(null);
    const id = selection?.region === region ? selection.id : null;
    const select = gameId => setSelection({ region, id: gameId });
    const stage = useRef(null);
    const scene = useRef(null);
    const gesture = useRef(null);
    const columns = columnsFor(data, region, bracket, rounds, openingName);
    const width = columns.length*STEP;
    const final = region === FINAL_FOUR;
    const height = final ? 550 : HEIGHT;
    const selected = id == null ? null : columns.flatMap(c=>c[1]).find(g=>g?.id === id);
    useEffect(() => {
        const observer = new ResizeObserver(([{ contentRect: box }]) => {
            setFit(Math.min(box.width/(width+60), box.height/(height+172)));
        });
        observer.observe(stage.current);
        return () => observer.disconnect();
    }, [width,height]);
    useEffect(() => {
        if (!full) return;
        const before = document.body.style.overflow;
        document.body.style.overflow = "hidden";
        const root = scene.current;
        stage.current.focus({ preventScroll:true });
        const escape = e => {
            if (e.key === "Escape") {
                setFull(false);
                root.querySelector("[aria-label='Exit expanded view']")?.focus({ preventScroll:true });
            }
            if (e.key !== "Tab") return;
            const controls = root.querySelectorAll("button,select,[tabindex='0']");
            const first = controls[0], last = controls[controls.length-1];
            if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
            if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
        };
        window.addEventListener("keydown",escape);
        return () => {
            document.body.style.overflow = before;
            window.removeEventListener("keydown",escape);
        };
    }, [full]);

    function move(start,dx,dy,slide) {
        setCamera(slide ? {...start,x:limit(start.x+dx,width*fit*start.zoom/2),y:limit(start.y+dy,HEIGHT*fit*start.zoom/2)}
            : {...start,yaw:limit(start.yaw+dx*.15,40),pitch:limit(start.pitch-dy*.13,26)});
    }
    function drag(e) {
        const g = gesture.current;
        if (!g || g.pointer !== e.pointerId || !e.buttons) return;
        const dx=e.clientX-g.x, dy=e.clientY-g.y;
        if (Math.hypot(dx,dy)<4 && !g.moved) return;
        g.moved=true;
        e.currentTarget.setPointerCapture(e.pointerId);
        move(g.start,dx,dy,g.slide);
    }
    function zoom(factor) {
        setCamera(c=>({...c,zoom:Math.max(.65,Math.min(2.6,c.zoom*factor))}));
    }
    function keys(e) {
        const step = {ArrowLeft:[-60,0],ArrowRight:[60,0],ArrowUp:[0,-60],ArrowDown:[0,60]}[e.key];
        if (step) move(camera,...step,pan || e.shiftKey);
        else if (e.key === "+" || e.key === "=") zoom(1.2);
        else if (e.key === "-") zoom(1/1.2);
        else if (e.key === "Home") setCamera(initial);
        else if (e.key === "Escape") select(null);
        else return;
        e.preventDefault();
    }
    const {x,y,yaw,pitch,zoom:scale} = camera;
    return <div className="bracket-scene" ref={scene} data-full={full} role={full ? "dialog" : "region"}
        aria-modal={full || undefined} aria-label="Tournament forecast">
        <div className="scene-tools">
            {full && <Select aria-label="Change bracket region" size="sm" value={region}
                onChange={e=>{onRegionChange(e.target.value); setCamera(initial);}}>
                {options.map(name=><option key={name}>{name}</option>)}
            </Select>}
            <strong>{region}{region !== FINAL_FOUR && " region"}</strong>
            <span className="text-xs text-slate-400">Drag to {pan ? "pan" : "rotate"} · Select a matchup</span>
            {[[Orbit,"Rotate",()=>setPan(false),!pan],[Move,"Pan",()=>setPan(true),pan],[Minus,"Zoom out",()=>zoom(1/1.2)],
                [Plus,"Zoom in",()=>zoom(1.2)],[RotateCcw,"Reset camera",()=>setCamera(initial)],
                [full?Minimize:Maximize,full?"Exit expanded view":"Expand bracket",()=>setFull(!full)]].map(([Icon,label,action,pressed])=>
                <button className="icon-btn" type="button" key={Icon === Minimize ? "Expand bracket" : label} title={label} aria-label={label} aria-pressed={pressed} onClick={action}><Icon size={17}/></button>)}
        </div>
        <div className="scene-stage" ref={stage} tabIndex={0} role="group" aria-label="3D bracket. Arrow keys rotate, Shift and arrows pan, plus and minus zoom, Home resets."
            onKeyDown={keys} onPointerMove={drag}
            onPointerDown={e=>{ gesture.current={pointer:e.pointerId,x:e.clientX,y:e.clientY,start:camera,slide:pan || e.shiftKey}; }}
            onPointerCancel={()=>{gesture.current=null;}}
            onClickCapture={e=>{ if (e.detail && gesture.current?.moved) e.stopPropagation(); gesture.current=null; }}>
            <div className="scene-world" key={region} style={{transform:`translate(${x}px,${y}px) scale3d(${scale*fit},${scale*fit},${scale*fit}) rotateX(${pitch}deg) rotateY(${yaw}deg)`}}>
                <Tree height={height} columns={columns} champion={data.champion} selected={selected} select={select}/>
            </div>
        </div>
        {selected && <aside className="match-inspector">
            <button type="button" className="icon-btn" aria-label="Close matchup" onClick={()=>select(null)}><X size={16}/></button>
            <BracketMatchup game={selected} projected/>
        </aside>}
    </div>;
}
