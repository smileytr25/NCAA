import {useMemo, useState} from "react";
import {Link} from "react-router-dom";
import {PageShell} from "../components/ui";
import SeasonFlight from "../components/SeasonFlight";

import {useTimepoint} from "../hooks/useTimepoint";
import {useApi} from "../hooks/useApi";
import {readBracket} from "../lib/bracketBoard";
import {finalRounds, projectedRecord} from "../tv/forecast";
import {percent, story} from "../lib/timeline";
import "./timeline.css";

function Outlook({model}) {
    const [team,setTeam]=useState("");
    const rows=model.team_odds||model.field||[];
    const {semis,final,champion}=finalRounds(model.games);
    return <>
        {final&&<div className="film-tree">
            {[...semis,final].map(g=><div key={g.id}>
                <small>{g===final?"Projected final":"Projected semifinal"}</small>
                {g.teams.map(t=><p key={t.team}>{t.seed&&"#"+t.seed+" "}{t.team} · {percent(t.win_prob)}</p>)}
            </div>)}
            <div><small>Projected winner</small><h3>{champion?.team||"—"}</h3></div>
        </div>}
        <div className="film-table">
        <h2>Projected bracket · {model.cutoff_date}</h2>
        <p>Expected record rounded to whole games · Missing estimates shown as —</p>
        <select aria-label="Filter projected records by team" value={team} onChange={event=>setTeam(event.target.value)}><option value="">All teams</option>{rows.map(row=>row.team).sort().map(name=><option key={name}>{name}</option>)}</select>
        <table><thead><tr>{["Team","Record","Field","Title"].map(k=><th key={k}>{k}</th>)}</tr></thead>
            <tbody>{rows.filter(t=>!team || t.team === team).map(t=><tr key={t.team}>
                <td><Link to={"/teams/"+encodeURIComponent(t.team)}>{t.seed && "#"+t.seed+" "}{t.team}</Link></td>
                <td>{projectedRecord(t.projected_record)||"—"}</td><td>{percent(t.make_field)}</td><td>{percent(t.champion)}</td>
            </tr>)}</tbody></table>
        </div></>;
}

function Film({data,model,phone,forecastState}) {
    const events=useMemo(()=>story(data,model),[data,model]);
    return <SeasonFlight events={events} data={data} model={model} phone={phone} forecastState={forecastState}>
        {model&&<Outlook model={model}/>}
    </SeasonFlight>;
}

export default function SeasonTimeline({phone=false}) {
    const {season,asOf}=useTimepoint();
    const feed=useApi("/timeline",{timeline_version:2});
    const data=feed.data?.season===season&&feed.data.as_of===asOf?feed.data:null;
    const bracket=useApi(data?.live?"/bracket/tournament":null,{},{readResponse:readBracket});
    const p=data?.live?bracket.data?.projection:data?.archive;
    const model=p?.season===season&&p.cutoff_date<=asOf&&(!p.through_date||p.through_date<=asOf)?p:null;
    const Shell=phone?"div":PageShell;
    return <Shell><section className="film">
        <small>Courtside / {season} · Through {asOf}</small>
        <h1>Season Timeline</h1>
        {feed.loading?<p role="status">Loading season…</p>:!data?<p role="alert">{feed.error||"No snapshot for this date."} <button onClick={feed.refresh}>Retry</button></p>:<>
            {!data.games.length&&<p>No finals recorded by this date. The season may not have started.</p>}
            <p>{data.games.length.toLocaleString()} recorded finals · {data.live ? "Stored box scores plus ESPN finals after the latest box-score date." : "Historical replay uses stored box scores. Schedules and projections are limited to what was archived by the selected date."}</p>
            <Film key={season+asOf} data={data} model={model} phone={phone}
                forecastState={!model&&<p role="status">{bracket.loading?"Loading forecast…":"No verified projection for this lock."} {bracket.error&&<button onClick={bracket.refresh}>Retry</button>}</p>}/>
        </>}
    </section></Shell>;
}
