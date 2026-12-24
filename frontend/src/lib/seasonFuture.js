import {pct,projectedRecord} from "../tv/forecast.js";

const rounds=["Opening round","Round of 64","Round of 32","Sweet 16","Elite Eight","Final Four","Championship"];
const shift=(date,n)=>new Date(Date.parse(date)+n*86400000).toISOString().slice(0,10);
const latest=(a,b)=>a>b?a:b;
const calendarURL="https://www.ncaa.com/news/basketball-men/article/2026-08-12/2027-selection-sunday-date-schedule-tv-times-march-madness";

// Anchor games to the opening of their round window. Forecast brackets do
// not assign game times. Other seasons get explicitly estimated windows.
export function calendar(season) {
    const year=Number(season?.slice(0,4))+1;
    if(!year)return null;
    const known=year===2027;
    const april=year+"-04-01";
    const final=shift(april,(8-new Date(april).getUTCDay())%7);
    const selection=shift(final,-22);
    return {known,selection,final,starts:[2,4,6,11,13,20,22].map(n=>shift(selection,n))};
}

function result(teams,chances,winner) {
    return teams.map((team,i)=>({team,probability:chances[i],
        outcome:winner?(winner===team?"W":"L"):"Even"}));
}

export function seasonProfiles(projection) {
    const profiles=new Map();
    for(const row of projection?.team_odds||[])profiles.set(row.team,row);
    for(const league of projection?.conference_tournaments||[]){
        for(const row of league.standings||[]){
            profiles.set(row.team,{...profiles.get(row.team),regular:row.record,conferenceRecord:row.conference_record});
        }
    }
    return profiles;
}

export function forecastGame(event,g,profiles,asOf) {
    if(g.date<asOf)return;
    const p=g.away_chance;
    const teams=event.teams;
    const rows=(g.model_teams||teams).map(t=>profiles.get(t));
    const ranges=g.forecast_date<=asOf&&g.ranges?.length===2&&g.ranges.every(r=>r.every(Number.isFinite));
    if(!Number.isFinite(p)&&!ranges)return;
    const edge=Number.isFinite(p)?p-.5:g.ranges[0][1]-g.ranges[1][1];
    const winner=edge===0?null:teams[edge>0?0:1];
    event.pick=result(teams,Number.isFinite(p)?[p,1-p]:[null,null],winner);
    event.asOf=Number.isFinite(p)?asOf:g.forecast_date;
    event.regularGame=true;
    event.prediction=winner?winner+" favored"+(Number.isFinite(g.away_margin)&&Math.abs(g.away_margin)>=.1?
        " by "+Math.abs(g.away_margin).toFixed(1):""):"Even matchup";
    if(g.method?.includes("unrated"))event.prediction+=" · Unrated opponent estimate";
    if(ranges)event.pick.forEach((team,i)=>{team.median=g.ranges[i][1];});
    event.source+=" · "+(g.method||"Archived median points");
    event.records=rows.map((row,i)=>({team:teams[i],regular:projectedRecord(row?.regular),
        conference:projectedRecord(row?.conferenceRecord),total:projectedRecord(row?.projected_record)}));
    const rivalry=event.kind==="Rivalry";
    if(!rivalry)event.kind="Forecast";
    const playoff=rows.every(r=>Number.isFinite(r?.make_field));
    const contenders=rows.every(r=>r?.seed&&r.seed<=5);
    const bubble=rows.some(r=>r?.make_field>=.35&&r.make_field<=.65);
    const league=rows[0]?.conference;
    const race=league&&rows[1]?.conference===league&&rows.every(r=>r.conference_finish>=1&&r.conference_finish<=3);
    const context=contenders?"Projected NCAA seeds · No. "+rows[0].seed+" vs No. "+rows[1].seed:rivalry?"Rivalry":bubble?"Bubble watch":"";
    event.why=playoff&&context?context+" · Field chances "+rows.map((r,i)=>teams[i]+" "+pct(r.make_field)).join(" / "):context;
    const favorite=edge>0?0:1;
    const other=1-favorite;
    const seeds=rows.map(r=>r?.seed);
    if(race){
        event.title=teams.join(" and ")+" meet in the "+league+" title race";
        event.why="Projected "+league+" finish · "+rows.map((r,i)=>teams[i]+" No. "+r.conference_finish).join(" / ");
    }else if(!contenders&&bubble&&Math.abs(edge)<.06){
        event.title="Bubble watch · "+teams.join(" vs ");
    }
    if(winner&&seeds.every(Boolean)&&seeds[other]<=4&&seeds[favorite]>=seeds[other]+4){
        event.title=winner+" favored to upset "+teams[other];
        event.why="Projected seeds · No. "+seeds[favorite]+" against No. "+seeds[other];
        event.upsetWatch=true;
    }
    if(ranges){
        event.points="Points as of "+g.forecast_date+" · Median and 10th–90th percentile · "+
            g.ranges.map(([lo,m,hi],i)=>teams[i]+" "+m.toFixed(1)+" ("+lo.toFixed(1)+"–"+hi.toFixed(1)+")").join(" / ");
    }
    event.weight=event.upsetWatch?10:contenders?9:race?8:rivalry?6:bubble&&Math.abs(edge)<.06?4:0;
}

function tournamentGame(game,base,league) {
    const teams=game.teams.map(t=>t.team);
    const winner=game.winner?.team;
    const win=game.teams.find(t=>t.team===winner);
    const loss=game.teams.find(t=>t.team!==winner);
    const upset=Boolean(win?.seed&&loss?.seed&&win.seed>loss.seed);
    const cinderella=!league&&win?.seed>=10&&game.round>=2;
    const label=league?league+" · "+game.round_name:rounds[game.round];
    let title=teams.join(" vs ");
    if(win&&loss){
        title=upset?winner+" upsets No. "+loss.seed+" "+loss.team:winner+" advances past "+loss.team;
        if(!league&&game.round===4)title=winner+" punches a ticket to the Final Four";
        if(!league&&game.round===5)title=winner+" reaches the title game";
        if(!league&&game.round===6)title=winner+" wins the national title";
        if(cinderella&&game.round<4)title="Cinderella run · No. "+win.seed+" "+winner+" reaches the "+rounds[game.round+1];
    }
    const pick=result(teams,game.teams.map(t=>t.win_prob),winner);
    pick.forEach((row,i)=>{row.seed=game.teams[i].seed;});
    return {...base,teams,round:game.round,roundLabel:label,title,pick,upset,cinderella,
        why:[label,!league&&game.region,upset&&"Seed upset",cinderella&&"Double-digit seed"].filter(Boolean).join(" · "),
        weight:!league&&(game.round>=4||cinderella)?8:0};
}

// These are standings projections at the regular-season boundary. No
// game-by-game clinch date can be inferred from expected win totals.
function regularTitles(leagues,start,base) {
    return leagues.flatMap((c,lane)=>{
        const first=c.standings?.find(t=>t.finish===1);
        if(!first?.conference_record)return [];
        const next=c.standings.find(t=>t.finish===2);
        const record=projectedRecord(first.conference_record);
        if(!record)return [];
        const tied=next&&record===projectedRecord(next.conference_record);
        return [{...base,kind:"Regular season",conference:c.conference,lane,date:start,estimated:true,
            regularTitle:true,weight:7,teams:[first.team],
            title:first.team+(tied?" tops the "+c.conference+" forecast":" wins the "+c.conference+" regular-season title"),
            why:"Projected league record "+record+(next?.conference_record?" · "+next.team+" second at "+projectedRecord(next.conference_record):"")+".",
            source:"Season Forecast · expected conference standings"}];
    });
}

export function postseason(events,data,projection) {
    if(!projection)return;
    const cal=calendar(data.season);
    const base={status:"Projected",asOf:projection.cutoff_date,source:"Season Forecast · tournament model"};
    const last=events.at(-1)?.date||data.as_of;
    const leagues=(projection.conference_tournaments||[]).filter(c=>!c.champion_recorded&&c.games?.some(g=>!g.played));
    const national=(projection.games||[]).filter(g=>!g.played);
    if(cal&&leagues.length&&last<=cal.selection){
        const start=latest(last,shift(cal.selection,-8));
        const lanes=leagues.map(c=>c.conference);
        const split={...base,kind:"Conference tournaments",date:start,estimated:true,
            title:lanes.length+" roads to March",weight:10,teams:[],lanes,junction:"split",
            why:"Each road follows one conference bracket. Select a league to see its path to an automatic bid."};
        events.push(split);
        const slate=regularTitles(leagues,start,base);
        for(const [lane,c] of leagues.entries()){
            const count=Math.max(...c.games.map(g=>g.round));
            for(const g of c.games){
                if(g.played)continue;
                const game=tournamentGame(g,base,c.conference);
                const date=latest(start,shift(cal.selection,g.round-count-1));
                Object.assign(game,{lane,conference:c.conference,estimated:true,date,kind:"Conference tournament"});
                const winner=g.winner?.team||c.champion;
                if(g.round===count&&winner&&game.teams.includes(winner)){
                    game.championship=true;
                    game.title=winner+" wins the "+c.conference+" tournament";
                    game.why=(game.upset?"Seed upset · ":"")+"Automatic bid for "+winner;
                    game.weight=8;
                }
                slate.push(game);
            }
        }
        slate.sort((a,b)=>a.date.localeCompare(b.date)||(a.round??0)-(b.round??0)||a.lane-b.lane);
        // Use the tournament field, not national bracket seeds.
        for(const [lane,c] of leagues.entries()){
            const entry=slate.find(g=>g.lane===lane);
            if(entry)entry.seedList=(c.standings||[]).filter(t=>t.seed);
        }
        events.push(...slate);
    }
    if(cal&&national.length&&last<=cal.selection){
        const top=projection.field?.filter(t=>t.seed===1).map(t=>t.team)||[];
        events.push({...base,kind:"Selection Sunday",date:cal.selection,junction:"merge",teams:top,seedList:projection.field?.filter(t=>t.seed),
            title:"One road to the title",weight:10,estimated:!cal.known,
            why:top.length?"Projected No. 1 seeds · "+top.join(", "):"The projected national field comes together."});
    }
    const featured=new Set();
    for(const g of [...national].sort((a,b)=>a.round-b.round||(a.site?.date||"").localeCompare(b.site?.date||""))){
        const game=tournamentGame(g,base);
        const date=g.site?.date||cal?.starts[g.round]||last;
        if(date<last)continue;
        if(g.site)game.why+=" · "+g.site.city+" · "+g.site.venue;
        const end=!g.site&&g.round<5?shift(date,1):date;
        Object.assign(game,{date,until:end,kind:"Bracket",estimated:!cal?.known});
        if(g.round<5&&g.upset&&!featured.has(g.round)){
            game.weight=6;featured.add(g.round);
        }
        if(cal?.known)game.coverage={label:"NCAA round dates",url:calendarURL};
        events.push(game);
    }
    events.push({...base,date:events.at(-1)?.date||last,estimated:!cal?.known,kind:"Bracket",
        teams:(projection.team_odds||projection.field||[]).map(t=>t.team),title:"The road to March",weight:10,
        why:"Projected field and season records. Probabilities reflect model uncertainty.",outlook:true});
}

// The fork has no mixed-conference itinerary. Selecting a league rebuilds the
// same coordinate axis for drag, scrub, search, keyboard and pointer picking.
export function conferencePath(events, league) {
    return events.filter(e=>e.lane==null||e.conference===league);
}
