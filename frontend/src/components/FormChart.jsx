import { useState } from "react";
import { Link } from "react-router-dom";
import { ArrowUpRight } from "lucide-react";
import { formatDate, formatNumber } from "../lib/api";
import { Segmented } from "./ui";

const teamMetrics = [["points","Points"],["allowed","Allowed"]];
const playerMetrics = [["pts","PTS"],["trb","REB"],["ast","AST"],["mp","MIN"]];

// Use only the games already listed on this profile. Missing values are gaps.
export default function FormChart({ games = [], team }) {
    const metrics = team ? teamMetrics : playerMetrics;
    const [key,setKey] = useState(metrics[0][0]);
    const [hover,setHover] = useState(null);
    const sorted = [...games].sort((a,b)=>String(a.date).localeCompare(String(b.date)));
    const points = sorted.map(g=>{
        const away = g.away_team === team;
        const value = team ? g[(away === (key==="points") ? "away" : "home")+"_points"] : g[key];
        const opponent = team ? (away ? g.home_team : g.away_team) : g.opponent;
        return { id:g.gameid, date:g.date, opponent, value:value == null ? null : Number(value) };
    });
    const last = points.at(-1);
    const current = points.find(p=>p.id===hover) || last;
    if (points.length<2) return null;
    const max = Math.max(1,...points.map(p=>p.value || 0));
    const label = metrics.find(([name])=>name===key)[1];
    return <section className="form-chart card" aria-label={team ? "Recent results chart" : "Game log chart"}>
        <div className="form-chart-head">
            <div><span className="eyebrow">{team ? "Recent results" : "Game log"}</span>
                <Link to={"/games/"+encodeURIComponent(current.id)} className="form-readout">
                    <b>{formatNumber(current.value, key === "mp" ? 1 : 0)}</b>
                    <span>{label} vs {current.opponent}<small>{formatDate(current.date)}</small></span>
                    <ArrowUpRight size={15} aria-hidden="true"/>
                </Link>
            </div>
            <Segmented size="sm" label="Chart statistic" options={metrics} value={key} onChange={setKey}/>
        </div>
        <div className="form-bars" onMouseLeave={()=>setHover(null)} onBlur={e=>{if (!e.currentTarget.contains(e.relatedTarget)) setHover(null);}}>
            {points.map(p=><Link key={p.id} to={"/games/"+encodeURIComponent(p.id)}
                onMouseEnter={()=>setHover(p.id)} onFocus={()=>setHover(p.id)} data-active={current===p}
                aria-label={formatDate(p.date)+" vs "+p.opponent+", "+label+" "+(p.value??"—")}>
                {p.value != null && <i style={{height:(100*p.value/max)+"%"}}/>}
            </Link>)}
        </div>
        <div className="form-dates"><span>{formatDate(points[0].date)}</span><span>{formatDate(last.date)}</span></div>
    </section>;
}
