import {useEffect, useLayoutEffect, useMemo, useRef, useState} from "react";
import {Link, useNavigate} from "react-router-dom";
import {Pause, Play, RotateCcw, Search, X, ChevronLeft, ChevronRight, Minus, Plus, Orbit} from "lucide-react";
import {ForecastPick,ForecastDate} from "./ForecastPick";
import SeasonBoards from "./SeasonBoards";
import {TeamMark} from "./ui";
import TimepointSelector from "./TimepointSelector";
import {finalRounds, projectedRecord} from "../tv/forecast";
import {chapters, percent} from "../lib/timeline";
import {conferencePath} from "../lib/seasonFuture";
import {renderSpace,roadAt,track} from "../lib/seasonSpace";
import portraits from "../data/timelinePortraits.json";

const limit=(x,lo,hi)=>Math.max(lo,Math.min(hi,x));
const EMPTY=[];
const photoCache=new Map();

// Use the exact alpha-verified ESPN files. A substituted asset or failed CORS
// check must fall back to the team's mark, even when the URL still resolves.
function verified(photo) {
    if(!photoCache.has(photo.src)){
        photoCache.set(photo.src,fetch(photo.src,{referrerPolicy:"no-referrer"}).then(async response=>{
            if(!response.ok)return null;
            const blob=await response.blob();
            const digest=await crypto.subtle.digest("SHA-256",await blob.arrayBuffer());
            const hash=Array.from(new Uint8Array(digest),b=>b.toString(16).padStart(2,"0")).join("");
            if(hash!==photo.sha256)return null;
            const src=URL.createObjectURL(blob);
            const image=new Image();
            image.src=src;
            await image.decode();
            return src;
        }).catch(()=>null));
    }
    return photoCache.get(photo.src);
}

function Emblem({event,photo,logos,champion,inspect}) {
    const [loaded,show]=useState(null);
    const src=loaded?.photo===photo?loaded?.url:null;
    useEffect(()=>{
        let active=true;
        if(photo)verified(photo).then(url=>{if(active)show({photo,url});});
        return ()=>{active=false;};
    },[photo]);
    const names=event.outlook?(champion?[champion.team]:[]):event.teams;
    return <button className="arena-emblem" onClick={inspect} aria-label="Open event details">
        <span className="arena-orbit"/>
        {src&&photo?<><img src={src} alt={photo.alt}/><span className="arena-caption">{photo.player} · ESPN portrait</span></>:
        names.length?names.slice(0,2).map(t=><TeamMark key={t} name={t} src={logos[t]} size="arena-logo"/>):
        <strong>{event.lanes?.length||event.date.slice(5).replace("-","/")}</strong>}
    </button>;
}

function Details({event:e,phone,model,photo,select,children}) {
    const forecast=phone?"/forecast":"/bracketology";
    return <>
        <small>{e.status} · <ForecastDate event={e}/></small>
        <h2>{e.title}</h2>
        <p>{e.score||e.prediction}</p><ForecastPick event={e}/><p>{e.why}</p>
        {e.points&&<p>{e.points}</p>}
        {e.pick&&<p>W and L are model picks. Percentages are win chances for this matchup.</p>}
        {e.estimated&&<p>Estimated timeline placement by round. Game dates have not been supplied by the model.</p>}
        {e.until&&<p>Dates refer to the round window. Matchups and advancement are projections.</p>}
        {e.records?.some(t=>t.regular||t.total)&&<>
            <h3>Expected records</h3>
            {e.records.map(t=><p key={t.team}>{t.team} · Regular season {t.regular||"—"} · Conference {t.conference||"—"} · Selection {t.total||"—"}</p>)}
            <p>Records use expected wins across the season, rounded to whole games. They can differ from a tally of individual picks.</p>
        </>}
        <p>Source · {e.source}</p>
        {e.seedList?.length>0&&<>
            <h3>Projected {e.conference||"NCAA"} seeds</h3>
            <ol className="road-seeds">{e.seedList.map(t=><li key={t.team}>
                <b>#{t.seed}</b><Link to={"/teams/"+encodeURIComponent(t.team)}>{t.team}</Link>
                <span>{t.region||projectedRecord(t.conference_record)}</span>
            </li>)}</ol>
        </>}
        <div className="arena-links">
            {e.gameid&&!e.source.startsWith("Archived fixture")&&<Link to={"/games/"+encodeURIComponent(e.gameid)}>Game details ↗</Link>}
            {!e.outlook&&e.teams.map(team=><Link key={team} to={"/teams/"+encodeURIComponent(team)}>{team} ↗</Link>)}
            {["AP","NET"].includes(e.kind)&&<Link to={"/rankings?source="+e.kind.toLowerCase()}>Rankings ↗</Link>}
            <Link to={forecast}>Season Forecast & bracket ↗</Link>
            {e.coverage&&<a href={e.coverage.url} target="_blank" rel="noreferrer">{e.coverage.label} ↗</a>}
            {photo&&<a href={photo.src} target="_blank" rel="noreferrer">Portrait · ESPN ↗</a>}
        </div>
        {e.related?.map((id,i)=><button key={id} onClick={()=>select(id)}>Related game {i+1} →</button>)}
        {e.outlook&&model&&children}
        {e.box?.map(p=><div className="arena-player" key={p.team+p.player}>
            {phone?p.player:<Link to={"/players/"+encodeURIComponent(p.player)+"?team="+encodeURIComponent(p.team)}>{p.player} ↗</Link>}
            <span>{p.team} · {p.pts??"—"} pts</span></div>)}
    </>;
}

export default function SeasonFlight({events:all,data,phone,model,children,forecastState}) {
    const [playing,play]=useState(()=>data.games.length>0&&!matchMedia("(prefers-reduced-motion: reduce)").matches);
    const [speed,changeSpeed]=useState(1);
    const [moving,travel]=useState(false);
    const [group,showGroup]=useState(0);
    const [route,setRoute]=useState(null);
    const events=useMemo(()=>conferencePath(all,route),[all,route]);
    const dialog=useRef(),surface=useRef(),drag=useRef(),hits=useRef([]);
    const navigate=useNavigate();
    const stops=useMemo(()=>chapters(events),[events]);
    const path=useMemo(()=>track(events,stops),[events,stops]);
    const last=events.length-1;

    const [panel,open]=useState("");
    const [index,seek]=useState(0);
    const [exactTeam, setExactTeam] = useState("");
    const teamChoices = useMemo(() => [...new Set(events.flatMap(event => event.teams))].sort(), [events]);
    const [term,search]=useState(""),[filter,choose]=useState("All");
    const [hover,point]=useState(null),[hidden,hide]=useState(false);
    const camera=useRef({cursor:0,time:0,angle:0,zoom:1,pitch:0,hover:null});
    const draw=useRef(null);
    const e=events[index];
    const logos=useMemo(()=>{
        const map={...data.logos};
        for(const row of [...(model?.team_odds||[]),...(model?.field||[]),...(model?.conference_tournaments||[]).flatMap(c=>c.standings||[])])
            if(row.logo_url)map[row.team]=row.logo_url;
        return map;
    },[model,data]);
    const photos=useMemo(()=>events.map(event=>data.season===portraits.season&&event.star&&event.playerNews?
        portraits.photos.find(p=>p.available<=data.as_of&&p.team===event.star.team&&p.player===event.star.player):null),[events,data]);
    const {champion}=finalRounds(model?.games);
    const leader=model?.team_odds?.find(t=>t.team===champion?.team);
    const future=events.findIndex(x=>x.status==="Scheduled"||x.status==="Projected");
    const nextDay=e.regularGame?events.findIndex((x,i)=>i>index&&x.date>e.date):-1;
    const fork=events.findIndex(x=>x.junction==="split");
    const merge=events.findIndex(x=>x.junction==="merge");
    const leagues=events[fork]?.lanes??EMPTY;
    const atFork=index===fork&&!moving;
    const signs=leagues.slice(group,group+3);
    const present=events.findIndex(x=>x.kind==="Present");
    const options=useMemo(()=>["All","Chapters",...new Set(events.flatMap(x=>[x.kind,x.status]))],[events]);
    const matches=useMemo(()=>{
        const q=term.trim().toLowerCase();
        return events.flatMap((x,i)=>{
            if(filter!=="All"&&x.kind!==filter&&x.status!==filter&&!(filter==="Chapters"&&stops.includes(i)))return [];
            if(exactTeam && !x.teams.includes(exactTeam)) return [];
            if(filter==="Conference tournament"&&leagues.includes(term))return x.conference===term?[i]:[];
            return !q||x.conference?.toLowerCase().includes(q)||x.title.toLowerCase().includes(q)||x.teams.some(t=>t.toLowerCase().includes(q))||
                x.box?.some(p=>p.player.toLowerCase().includes(q))?[i]:[];
        });
    },[events,filter,term,stops,leagues,exactTeam]);
    const [every,setEvery]=useState(false);
    const [page,paginate]=useState(0);
    const itinerary=useMemo(()=>events.flatMap((x,i)=>
        (every&&x.pick)||x.lane!=null||stops.includes(i)?[i]:[]),[events,every,stops]);
    const filtered=filter!=="All"||term.trim()!==""||Boolean(exactTeam);
    function resetFilter(){setExactTeam("");search("");choose("All");paginate(0);}
    useLayoutEffect(()=>{
        camera.current.matches=filtered?new Set(matches):null;
        camera.current.route=route;
        camera.current.group=group;
        draw.current?.();
    },[filtered,matches,route,group]);
    useLayoutEffect(()=>{
        const node=dialog.current;
        node.showModal();
        const old=document.body.style.overflow;
        document.body.style.overflow="hidden";
        return ()=>{node.close();document.body.style.overflow=old;};
    },[]);
    useEffect(()=>{
        for(const i of stops)if(photos[i])verified(photos[i]);
    },[photos,stops]);
    useLayoutEffect(()=>{
        const canvas=surface.current,accent=getComputedStyle(canvas).color;
        draw.current=()=>{hits.current=renderSpace(canvas,events,path,camera.current,accent);};
        draw.current();
        const resize=new ResizeObserver(()=>draw.current?.());
        resize.observe(canvas);
        return ()=>{resize.disconnect();draw.current=null;};
    },[events,path]);
    // Keep the flight clock outside React. A pause, speed change or open
    // panel must preserve the exact camera position between two chapters.
    useLayoutEffect(()=>{
        if(!playing||panel||atFork)return;
        const cam=camera.current;
        let request,previous=performance.now();
        function tick(now){
            const delta=Math.max(0,Math.min(100,now-previous))*speed;
            previous=now;
            cam.time+=delta;
            const leg=cam.leg;
            if(!leg){
                cam.hold=(cam.hold||0)+delta;
                const destination=itinerary.find(i=>i>index);
                if(cam.hold>=(e.lane!=null||e.pick?3200:4800)){
                    if(destination==null){
                        play(false);
                        if(e.outlook)open("Details");
                        return;
                    }
                    cam.leg={start:cam.cursor,destination,elapsed:0};
                    cam.destination=destination;
                    travel(true);point(null);cam.hover=null;
                }
            }else{
                leg.elapsed+=delta;
                const progress=Math.min(1,leg.elapsed/(leg.destination-leg.start>12?2100:1250));
                const t=progress*progress*(3-2*progress);
                cam.cursor=leg.start+t*(leg.destination-leg.start);
                cam.fold=Math.min(1,progress*6,(1-progress)*6);
                if(progress===1){
                    cam.leg=null;cam.hold=0;
                    travel(false);seek(leg.destination);
                    draw.current();
                    return;
                }
                seek(Math.round(cam.cursor));
            }
            draw.current();
            request=requestAnimationFrame(tick);
        }
        request=requestAnimationFrame(tick);
        return ()=>cancelAnimationFrame(request);
    },[playing,panel,atFork,speed,index,e,itinerary]);
    function stop(){
        play(false);travel(false);
        Object.assign(camera.current,{leg:null,fold:0,hold:0});
    }
    function toggle(){
        if(atFork){open("Conference roads");return;}
        if(!playing){
            if(index===last&&!moving)jump(0);
            resetFilter();hide(false);
        }
        play(!playing);
    }
    function jump(target){
        stop();
        const i=limit(target,0,last);
        Object.assign(camera.current,{cursor:i,hover:null});
        point(null);open("");hide(false);
        seek(i);draw.current();
    }
    // Reclaim keyboard focus when a modal panel or a junction sign
    // unmounts. Focusing the canvas before removing inert has no effect.
    useLayoutEffect(()=>{
        if(!panel){
            surface.current.focus({preventScroll:true});
            draw.current?.();
        }
    },[panel,atFork,route]);
    function takeRoad(name){
        const selectedPath=conferencePath(all,name);
        const first=selectedPath.findIndex(g=>g.lane!=null);
        if(first<0)return;
        const resume=playing&&atFork;
        stop();play(resume);
        resetFilter();setRoute(name);
        showGroup(Math.floor(leagues.indexOf(name)/3)*3);
        Object.assign(camera.current,{angle:0,pitch:0,zoom:1,cursor:first,hover:null});
        open("");hide(false);point(null);seek(first);
        draw.current?.();
    }
    function skipTo(i){resetFilter();jump(i);}
    function inspect(){open("Details");}
    function dateStep(direction){
        if(direction>0&&atFork){open("Conference roads");return;}
        const day=direction>0?events.find(x=>x.date>e.date):events.findLast(x=>x.date<e.date);
        if(day)skipTo(events.indexOf(direction>0?day:events.find(x=>x.date===day.date)));
    }
    function turnRoads(direction){
        const pages=Math.ceil(leagues.length/3);
        showGroup(3*((group/3+direction+pages)%pages));
    }
    function zoom(factor){
        camera.current.zoom=limit(camera.current.zoom*factor,.45,2.4);draw.current();
    }
    function pick(v){
        const {left,top}=surface.current.getBoundingClientRect();
        let best=Infinity,hit=null;
        for(const {i,x,y,r} of hits.current){
            const d=Math.hypot(v.clientX-left-x,v.clientY-top-y);
            if(d<Math.max(11,r+5)&&d<best){best=d;hit=i;}
        }
        return hit;
    }
    function move(v){
        const m=camera.current,d=drag.current;
        if(!d){
            const i=pick(v);
            if(m.hover!==i){m.hover=i;point(i);draw.current();}
            return;
        }
        const dx=v.clientX-d.x,dy=v.clientY-d.y;
        if(Math.hypot(dx,dy)<5)return;
        d.moved=true;
        if(d.orbit){
            m.angle=d.angle+dx*.006;
            m.pitch=limit(d.pitch+dy*.75,-80,160);
        }else{
            m.cursor=limit(d.cursor-dx/(5*m.zoom),0,last);
            m.pitch=limit(d.pitch+dy*.6,-80,160);
            seek(Math.round(m.cursor));
        }
        draw.current();
    }
    const [orbit,setOrbit]=useState(false);
    const close=()=>panel?open(""):navigate(phone?"/":"/today");
    function step(direction){
        if(direction>0&&atFork){open("Conference roads");return;}
        const choices=filtered?matches:itinerary;
        jump(direction>0?choices.find(i=>i>index)??choices.at(-1)??index:
            choices.findLast(i=>i<index)??choices[0]??index);
    }
    const title=e.outlook&&champion?champion.team+" projected to win it all":e.title;
    const brief=e.outlook&&leader?"Projected record "+(projectedRecord(leader.projected_record)||"—")+" · "+percent(leader.champion)+" title chance":e.why;
    const selected=hover==null?null:events[hover];
    return <dialog className="season-arena" ref={dialog} aria-label="Season Timeline" onCancel={v=>{v.preventDefault();close();}}
        onKeyDown={v=>{
            if(panel||v.altKey||v.ctrlKey||v.metaKey||v.target.tagName==="SELECT")return;
            if(atFork&&["1","2","3"].includes(v.key)&&signs[v.key-1]){
                v.preventDefault();takeRoad(signs[v.key-1]);return;
            }
            function advance(dir){
                if(atFork&&dir>0){open("Conference roads");return;}
                if(v.shiftKey)dateStep(dir);
                else if(filtered)step(dir);
                else jump(index+dir);
            }
            const actions={ArrowLeft:()=>advance(-1),ArrowRight:()=>advance(1),
                PageUp:()=>dateStep(-1),PageDown:()=>dateStep(1),
                "[":()=>step(-1),"]":()=>step(1),
                Home:()=>skipTo(0),End:()=>skipTo(last),
                p:()=>skipTo(present),f:()=>future>=0&&skipTo(future),
                c:()=>fork>=0&&skipTo(fork),k:toggle,"?":()=>open("Keyboard controls"),
                ArrowUp:()=>{camera.current.angle+=.18;draw.current();},
                ArrowDown:()=>{camera.current.angle-=.18;draw.current();},
                "+":()=>zoom(1.2),"-":()=>zoom(.83)};
            if(v.target.tagName!=="BUTTON")actions[" "]=toggle;
            if(v.target.tagName==="CANVAS")actions.Enter=()=>atFork?open("Conference roads"):inspect();
            if(Object.hasOwn(actions,v.key)){v.preventDefault();actions[v.key]();}
        }}>
        <canvas inert={Boolean(panel)} ref={surface} tabIndex={0} aria-label="Timeline. Left and right step events. Shift with arrows steps dates. Space toggles flight. Question mark for shortcuts."
            onWheel={v=>zoom(Math.exp(-v.deltaY*.001))}
            onPointerDown={v=>{
                if(atFork){
                    const bounds=v.currentTarget.getBoundingClientRect();
                    const slot=roadAt((v.clientX-bounds.left)/bounds.width,(v.clientY-bounds.top)/bounds.height,signs.length);
                    if(slot>=0)takeRoad(signs[slot]);
                    return;
                }
                stop();
                const m=camera.current;
                v.currentTarget.setPointerCapture(v.pointerId);
                drag.current={...m,x:v.clientX,y:v.clientY,orbit:orbit||v.shiftKey};

            }} onPointerMove={move} onPointerLeave={()=>{point(null);camera.current.hover=null;draw.current();}}
            onPointerCancel={()=>{drag.current=null;}}
            onPointerUp={v=>{
                if(drag.current&&!drag.current.moved){
                    const i=pick(v);
                    if(i!=null)jump(i);
                }
                drag.current=null;
            }}/>
        <header inert={Boolean(panel)}>
            <div className={filtered?"minimize-brand":""}><small>Courtside / {phone?data.as_of:data.season}</small><b>Season Timeline</b></div>
            {!phone&&<button onClick={()=>{open("Season and cutoff");}}>Through {data.as_of}</button>}
            {filtered&&<button aria-label="Clear filter" onClick={resetFilter}>{matches.length} <X size={12}/></button>}
            {fork>=0&&<button className="roads-menu" onClick={()=>{open("Conference roads");}}>{route||"Roads · "+leagues.length}</button>}
            <button onClick={()=>{open("Explore");}}><Search size={16}/> Explore</button>
            <button aria-label="Exit timeline" onClick={()=>navigate(phone?"/":"/today")}><X size={18}/></button>
        </header>
        {atFork&&<section className="road-fork" inert={Boolean(panel)} aria-label="Choose a conference">
            <small>Projected tournaments · As of {e.asOf}</small>
            <h2>Choose your road</h2>
            <div className="fork-pages">
                <button aria-label="Previous roads" onClick={()=>turnRoads(-1)}>←</button>
                <button onClick={()=>open("Conference roads")}>All {leagues.length} conferences</button>
                <button aria-label="Next roads" onClick={()=>turnRoads(1)}>→</button>
            </div>
            <div className="fork-signs">{signs.map((name,i)=>
                <button key={name} onClick={()=>takeRoad(name)}>
                    <small>{i+1} · Road {group+i+1}</small>{name}
                </button>)}</div>
            {merge>=0&&<button className="fork-skip" onClick={()=>skipTo(merge)}>Skip to March Madness →</button>}
        </section>}
        {!panel&&!atFork&&<SeasonBoards moving={moving} data={data} event={e} wide={hidden}
            expand={()=>{hide(!hidden);}}/>}
        {!atFork&&!moving&&!hidden&&<section className={"arena-shot"+(e.pick?" has-pick":"")} inert={Boolean(panel)} key={route+":"+index}>
            <article>
                <small>{e.conference||(e.kind==="Forecast"?"Game":e.kind)} · {e.status} <ForecastDate event={e}/></small>
                <h2>{title}</h2>
                {(e.score||e.prediction)&&<strong>{e.score||"Prediction · "+e.prediction}</strong>}
                {e.status==="Scheduled"&&!e.pick&&<p>No forecast available for this game at this cutoff.</p>}
                <ForecastPick event={e}/>
                <p>{brief}</p>
                {e.junction==="split"&&<button onClick={()=>open("Conference roads")}>Choose a road</button>}
                <button onClick={inspect}>{e.outlook?"Explore projected bracket":e.seedList?.length?"See projected seeds":"Inside this moment"} <ChevronRight size={15}/></button>
            </article>
            <Emblem event={e} photo={photos[index]} logos={logos} champion={champion} inspect={inspect}/>
        </section>}
        {!atFork&&!moving&&selected&&<div className="arena-hover">{selected.date} · {selected.status} / {selected.title}</div>}
        {data.live&&data.scheduled.length>0&&!data.timeline_version&&<div className="feed-warning" role="alert">Older timeline feed. Restart the API to load game predictions.</div>}
        <footer inert={Boolean(panel)}>
            <div className="arena-camera">
                <button aria-pressed={orbit} onClick={()=>setOrbit(!orbit)}><Orbit size={16}/>{orbit?"Orbit":"Pan"}</button>
                <button onClick={()=>zoom(.8)} aria-label="Zoom out"><Minus size={14}/></button>
                <button onClick={()=>zoom(1.25)} aria-label="Zoom in"><Plus size={14}/></button>
                <button onClick={()=>{play(false);hide(!hidden);}}>{hidden?"Show story":"Hide story"}</button>
                <button onClick={()=>open("Keyboard controls")} aria-label="Keyboard controls">?</button>
                <span>← → Event · Shift + ← → Date · [ ] Chapter</span>
            </div>
            <div className="arena-progress">
                <time>{e.estimated?"Est. ":""}{e.date}</time>
                <input type="range" min="0" max={last} aria-label="Season progress" value={index} onChange={v=>jump(+v.target.value)}/>
                <span>{index+1} / {events.length}</span>
            </div>
            <div className="arena-controls">
                <button onClick={toggle}>{playing&&!atFork?<Pause size={15}/>:<Play size={15}/>}{atFork?"Choose":playing?"Pause":"Auto"}</button>
                <button aria-label="Replay" onClick={()=>{resetFilter();jump(0);play(true);}}><RotateCcw size={14}/></button>
                <button aria-label="Flight speed" onClick={()=>changeSpeed(speed===4?.5:speed*2)}>{speed}×</button>
                {e.pick&&e.lane==null&&<button aria-pressed={every} onClick={()=>setEvery(!every)}>{every?"Every game":"Highlights"}</button>}
                <button onClick={()=>step(-1)} aria-label="Previous chapter"><ChevronLeft size={16}/></button>
                <button onClick={()=>step(1)} aria-label="Next chapter"><ChevronRight size={16}/></button>
                {e.regularGame&&nextDay>=0&&<button onClick={()=>skipTo(nextDay)}>Next date</button>}
                <button onClick={()=>skipTo(present)}>Present</button>
                {future>=0&&<button onClick={()=>skipTo(future)}>Future</button>}
                {model&&<button onClick={()=>{skipTo(last);open("Details");}}>Outlook</button>}
                <span>{e.conference||(playing?"Auto":"Free roam")}</span>
            </div>
        </footer>
        {panel&&<aside aria-label={panel}>
            <div className="arena-close"><b>{panel}</b><button autoFocus onClick={()=>open("")} aria-label="Close panel"><X size={18}/></button></div>
            {panel==="Keyboard controls"?<>
                <p>← / → &nbsp; Previous or next event</p>
                <p>Shift + ← / → or Page Up / Down &nbsp; Change dates</p>
                <p>[ / ] &nbsp; Previous or next chapter</p>
                <p>Space on the road or K &nbsp; Pause or resume</p>
                <p>P &nbsp; Present · F &nbsp; Future · C &nbsp; Conference split</p>
                <p>1 / 2 / 3 &nbsp; Choose a visible conference road</p>
                <p>Home / End &nbsp; Season start or end</p>
                <p>↑ / ↓ &nbsp; Orbit · + / − &nbsp; Zoom</p>
                <p>Enter on the road &nbsp; Details · Esc &nbsp; Close</p>
            </>:panel==="Conference roads"?<>
                <p>Projected as of {model?.cutoff_date} · Select a league to follow its tournament. Conference dates are estimated by round. Teams listed lead the projected standings.</p>
                <button onClick={()=>skipTo(fork)}>Road split</button>
                {merge>=0&&<button onClick={()=>skipTo(merge)}>March Madness →</button>}
                <div className="road-grid">{leagues.map((name,lane)=>{
                    const standing=all.find(g=>g.lane===lane&&g.regularTitle);
                    return <button key={name} aria-pressed={name===route} onClick={()=>{
                        takeRoad(name);
                    }}><small>{lane+1} / {name}</small>{standing?.teams[0]||"Follow league"}</button>;
                })}</div>
            </>:panel==="Season and cutoff"?<TimepointSelector/>:panel==="Explore"?<>
                <input type="search" placeholder="Team or player" aria-label="Team or player" value={term} onChange={v=>{search(v.target.value);paginate(0);}}/>
                <select aria-label="Exact team" value={exactTeam} onChange={event => { setExactTeam(event.target.value); paginate(0); }}>
                    <option value="">All teams</option>{teamChoices.map(team => <option key={team}>{team}</option>)}
                </select>
                <select aria-label="Event filter" value={filter} onChange={v=>{choose(v.target.value);paginate(0);}}>{options.map(k=><option key={k}>{k}</option>)}</select>
                <input type="date" aria-label="Jump to date" onChange={v=>{
                    if(!v.target.value)return;
                    const i=events.findIndex(x=>x.date>=v.target.value);
                    jump(i<0?last:i);
                }}/>
                {filtered&&<button onClick={resetFilter}>Clear filters</button>}
                {fork>=0&&<button onClick={()=>open("Conference roads")}>Conference roads</button>}
                {events.some(x=>x.regularGame)&&<button onClick={()=>{resetFilter();choose("Scheduled");}}>Game predictions</button>}
                {merge>=0&&<button onClick={()=>skipTo(merge)}>March Madness</button>}
                <p>{matches.length} events · {data.live?"Current schedule":"Only archived forecasts shown"}</p>
                {forecastState}
                <div className="arena-key">● Final&emsp;<b>◆ Highlight</b>&emsp;<span>● Scheduled</span>&emsp;<em>● Projected</em></div>
                {matches.slice(0,40+page*40).map(i=><button className="arena-result" key={i} onClick={()=>jump(i)}>
                    <small>{events[i].date} · {events[i].status} / {events[i].conference||events[i].kind}</small>{events[i].title}{events[i].prediction&&" · "+events[i].prediction}
                    {events[i].pick&&<ForecastPick event={events[i]}/>}</button>)}
                {matches.length>40+page*40&&<button onClick={()=>paginate(page+1)}>More events</button>}
            </>:<Details event={e} photo={photos[index]} phone={phone} model={model}
                select={id=>jump(events.findIndex(x=>x.gameid===id))}>{children}</Details>}
        </aside>}
    </dialog>;
}
