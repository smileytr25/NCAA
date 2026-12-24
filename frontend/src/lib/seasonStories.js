// Extra reporting is keyed to the actual score, date, participants and box line.
// A corrected or missing result falls back to the general season rules.
const reporting = [
    ["2026-11-02","UCLA","Arizona",84,75,"Trent Perry",21,
        "UCLA shakes up the top five","No. 22 UCLA opened by beating No. 5 Arizona. Perry added five assists to his game-high 21.",
        "UCLA Athletics","https://uclabruins.com/news/2026/11/2/no-22-ucla-captures-season-opening-win-over-no-5-arizona-84-75"],
    ["2026-11-17","Illinois","Duke",99,78,"Andrej Stojakovic",46,
        "46 at Cameron","Stojakovic set the scoring record for a visiting player at Cameron Indoor Stadium. No. 10 Illinois beat No. 5 Duke by 21.",
        "Illinois Athletics","https://fightingillini.com/news/2026/11/17/mens-basketball-stojakovic-coleman-lead-no-10-illini-to-99-78-road-win-over-no-5-duke"],
    ["2026-11-18","Houston","Florida",86,76,"Dedan Thomas Jr.",30,
        "Houston takes down No. 1","Thomas scored 30 against the team that had led every AP poll this season. No. 8 Houston won by ten.",
        "Houston game center","https://uhcougars.com/game-center/16830"],
    ["2026-12-02","Kentucky","Virginia",76,73,"Milan Momcilovic",26,
        "Kentucky stops No. 2","Unranked Kentucky handed Virginia its first loss in ten recorded games. Momcilovic accounted for 26 of the Wildcats’ 76 points.",
        "Kentucky game gallery","https://ukathletics.com/news/2026/12/03/kentucky-virginia-mens-basketball-photo-gallery/","2026-12-03"],
];

export function reportedStory(event,winner,loser,high,low,asOf) {
    for (const [date,w,l,x,y,player,pts,title,why,label,url,published=date] of reporting) {
        if (date!==event.date || published>asOf || winner!==w || loser!==l || high!==x || low!==y) continue;
        if (event.box.some(p=>p.team===w && p.player===player && p.pts===pts))
            return {title,why,coverage:{label,url},weight:15};
    }
}

// Use only the games in hand when a poll appeared. No backdating a later rise.
export function pollStories(data) {
    const events=[];
    const polls=new Map();
    for (const {date,team,rank} of data.polls) {
        if (date>data.as_of)continue;
        if (!polls.has(date))polls.set(date,new Map());
        polls.get(date).set(team,rank);
    }
    const add=(date,kind,team,title,why,weight,extra={})=>events.push({
        date,kind,teams:[team],status:"Published",source:kind==="AP"?"AP Top 25 · recorded results":"NCAA NET rankings",
        title,why,weight,...extra,
    });
    let previous=new Map(),since;
    for (const [date,table] of polls) {
        const week=data.games.filter(g=>g.date>=since&&g.date<date);
        for (const [team,rank] of table) {
            const old=previous.get(team);
            const takeover=rank===1 && old!==1;
            if (!takeover && !(old && ((old-rank>=10&&rank<=10)||(old<=3&&rank>=10))))continue;
            const opponents=[];
            for (const g of week) {
                const home=g.home_team===team;
                if(!home&&g.away_team!==team)continue;
                const other=home?g.away_team:g.home_team;
                const won=home===(g.home_points>g.away_points);
                if ((previous.has(other)||!won)&&won===(old>rank)) opponents.push({other,game:g});
            }
            const change=old?"No. "+old+" → No. "+rank:"No. "+rank;
            const summary=opponents.length?(old>rank?(opponents.length===1?"Win over ":"Wins over "):(opponents.length===1?"Loss to ":"Losses to "))+
                new Intl.ListFormat("en").format(opponents.map(x=>(previous.has(x.other)?"No. "+previous.get(x.other)+" ":"")+x.other))+" since the previous poll.":"";
            const title=takeover?team+(since?" moves to No. 1":" at No. 1"):team+(old>rank?" climbs to ":" falls to ")+"No. "+rank;
            add(date,"AP",team,title,since?change+". "+summary:"First available AP poll. "+[...table].filter(([,n])=>n>=2&&n<=4).map(([t,n])=>"No. "+n+" "+t).join(" · "),takeover?14:9,
                {related:opponents.map(x=>x.game.gameid),star:opponents.flatMap(x=>x.game.box||[]).filter(p=>p.team===team).sort((a,b)=>b.pts-a.pts)[0]});
        }
        since=date;
        previous=table;
    }
    let leader;
    for(const {date,team,rank} of data.net){
        if(date>data.as_of||rank!==1||leader===team)continue;
        const ap=[...polls].filter(([day])=>day<=date).at(-1)?.[1];
        const first=ap&&[...ap].find(([,n])=>n===1)?.[0];
        const comparison=first&&first!==team&&ap.has(team)?" The AP has "+first+" first and "+team+" at No. "+ap.get(team)+".":"";
        const rankedWins=data.games.filter(g=>g.date<date&&(g.home_team===team||g.away_team===team)).filter(g=>{
            const opponent=g.home_team===team?g.away_team:g.home_team;
            const rank=[...polls].filter(([day])=>day<g.date).at(-1)?.[1].get(opponent);
            return rank<=20&&(g.home_points>g.away_points)===(g.home_team===team);
        });
        const wins=rankedWins.slice(-2).map(g=>(g.home_team===team?g.away_team:g.home_team)+" by "+Math.abs(g.away_points-g.home_points));
        add(date,"NET",team,team+" leads the NET",(leader?"Replaces "+leader+" at No. 1.":"First available NET release.")+comparison+
            (wins.length?" Ranked wins include "+wins.join(" and ")+".":""),13,
            {related:rankedWins.map(g=>g.gameid),star:rankedWins.flatMap(g=>g.box||[]).filter(p=>p.team===team).sort((a,b)=>b.pts-a.pts)[0]});
        leader=team;
    }
    return events;
}
