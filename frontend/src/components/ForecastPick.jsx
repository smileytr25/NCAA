import {pct} from "../tv/forecast";

export function ForecastPick({event}) {
    if(!event.pick)return null;
    return <div className="road-picks" aria-label="Projected game result">
        {event.pick.map((t,i)=><div key={t.team}>
            <b data-outcome={t.outcome}>{t.outcome}</b>
            <span>{t.seed!=null&&<i className="pick-seed">#{t.seed} </i>}{t.team}</span>
            {Number.isFinite(t.median)&&<span className="pick-pts">{t.median.toFixed(1)} pts</span>}
            <strong>{pct(t.probability)}</strong>
            {event.records?.[i].regular&&<span className="pick-record">Reg. {event.records[i].regular}</span>}
        </div>)}
    </div>;
}

export function ForecastDate({event:e}) {
    return <><span className="forecast-stamp">{e.estimated?"Est. ":""}{e.date}{e.until&&e.until!==e.date?"–"+e.until.slice(8):""}</span>
        {e.asOf&&<span className="forecast-stamp"> · Forecast as of {e.asOf}</span>}</>;
}
