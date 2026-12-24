import {ForecastPick} from "./ForecastPick";
import {memo,useMemo} from "react";
import {pollHistory,boardsAt} from "../lib/seasonBoards";

const formatter=new Intl.DateTimeFormat("en-US",{month:"short",day:"numeric",timeZone:"UTC"});
const stamp=day=>day?formatter.format(new Date(day)):"—";
const pct=p=>(p*100).toFixed(1)+"%";

function Delta({change,odds=false}){
    if(change==null)return <span className="board-delta">—</span>;
    const value=odds?Number((change*100).toFixed(2)):change;
    return <span className="board-delta" data-trend={Math.sign(value)}>
        {value>0?(odds?"+":"▲"):value<0?(odds?"−":"▼"):""}
        {odds?Math.abs(value).toFixed(2):value===0?"·":Math.abs(value)}
    </span>;
}

function Board({snapshot,odds=false,expand}){
    const title=odds?"Title odds":"AP Top 10";
    const leader=snapshot?.rows[0];
    const source=odds&&snapshot?Object.keys(snapshot.sources).map(key=>({kalshi:"Kalshi",odds_api:"Sportsbooks"}[key]||key)).join(" + "):"";
    return <button className={"road-board "+(odds?"odds-board":"poll-board")} aria-label={title} onClick={expand}>
        <span className="board-head"><strong>{title}</strong><time>{stamp(snapshot?.date)}</time></span>
        <span className="board-summary">{leader?"1. "+leader.team+(odds?" · "+pct(leader.probability):""):"No snapshot yet"}</span>
        <span className="board-body">
            {leader?snapshot.rows.map((row,i)=><span key={row.team} className="board-row">
                <span className="board-rank">{odds?i+1:row.rank}</span>
                <span className="board-team">{row.team}</span>
                {odds&&<strong>{pct(row.probability)}</strong>}
                <Delta change={row.change} odds={odds}/>
                {odds&&<span className="board-meter" style={{width:100*row.probability/leader.probability+"%"}}/>}
            </span>):<span className="board-empty">{odds?"No title odds captured by this date.":"No AP poll published yet."}</span>}
            {leader&&<span className="board-note">{source&&<>{source}<br/></>}
                {snapshot.previous?(odds?"Percentage points":"Rank change")+" vs "+stamp(snapshot.previous):"First snapshot"}
            </span>}
        </span>
    </button>;
}

export default memo(function SeasonBoards({data,event,wide,expand,moving}){
    const polls=useMemo(()=>pollHistory(data.polls),[data.polls]);
    const {date,poll,market}=boardsAt(event,data.as_of,polls,data.title_history);
    return <div className={"road-boards"+(wide?" boards-open":"")}>
        <Board snapshot={poll} expand={expand}/>
        <div className="board-clock"><small>{event.status==="Projected"||event.date>date?"Forecast · "+stamp(date)+" lock":"Season pulse"}</small>
            <time>{event.estimated?"≈ ":""}{stamp(event.date)}</time>
            {!moving&&event.conference&&<small>{event.conference} · {(event.roundLabel||event.kind).split(" · ").at(-1)}</small>}
            {!moving&&<ForecastPick event={event}/>}
        </div>
        <Board odds snapshot={market} expand={expand}/>
    </div>;
});
