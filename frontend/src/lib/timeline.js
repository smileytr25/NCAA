import {forecastGame,seasonProfiles,postseason} from "./seasonFuture.js";
import {pollStories, reportedStory} from "./seasonStories.js";
const rivalries = new Set(["Carolina|Duke", "Duke|North Carolina", "Kentucky|Louisville", "Kansas|Kansas State", "Michigan|Michigan State", "Arizona|Arizona State", "Alabama|Auburn", "Indiana|Purdue"]);
export const percent = n => Number.isFinite(n) ? (100*n).toFixed(1)+"%" : "—";

export function story(data, projection) {
    const events = pollStories(data);
    const profiles=seasonProfiles(projection);
    const runs = new Map();
    for (const {team,date,conference} of data.champions) {
        if (date <= data.as_of) events.push({date,teams:[team],kind:"Tournament",title:team+" wins the "+conference,
            why:"Conference tournament champion.",source:"Conference tournament winners",status:"Final",weight:7});
    }
    let poll = 0, published, ranks = new Map();
    for (const g of [...data.games,...data.scheduled]) {
        const {date,gameid,away_team:a,home_team:b,away_points:x,home_points:y}=g;
        const final = Number.isFinite(x) && Number.isFinite(y);
        if (final && date > data.as_of) continue;
        const teams=[a,b], box=g.box||[];
        const title=final ? a+" "+x+" · "+b+" "+y : a+" vs "+b;
        const event={date,gameid,teams,title,box,kind:"Game",weight:0,status:final?"Final":"Scheduled",
            source:g.espn_id?"ESPN final":final?"Game results · player box scores":data.live?"Season schedule":"Archived fixture",why:""};
        if (!final && date<data.as_of) {
            event.status="Result unavailable";
            event.why="Listed on the schedule. No matching final in the results feed.";
        } else if (rivalries.has([...teams].sort().join("|"))) {
            Object.assign(event,{kind:"Rivalry",why:"Rivalry matchup · "+title,weight:5});
        }
        if (final) {
            while (data.polls[poll]?.date < date) {
                const row=data.polls[poll++];
                if (published!==row.date) ranks=new Map();
                published=row.date;
                ranks.set(row.team,row.rank);
            }
            const [w,l]=x>y?[a,b]:[b,a];
            const run=runs.get(l)||0;
            runs.set(w,(runs.get(w)||0)+1);
            runs.set(l,0);
            const wr=ranks.get(w),lr=ranks.get(l);
            const star=box.find(p=>p.team===w);
            const ranked=lr!=null&&wr!=null;
            const upset=lr<=10 && (wr??26)>lr+9 && (wr||ranks.size>=25);
            const close=Math.abs(x-y)<=3;
            const big=lr<=5 || (ranked&&Math.min(wr,lr)<=10);
            const impact=star?.pts>=35 && (big||upset);
            // A high total stays discoverable but cannot, alone, stop the film.
            const kind=upset?"Upset":run>=8?"Streak":impact?"Performance":big&&ranked?"Showdown":null;
            if(kind || star?.pts>=35) {
                const why=[];
                if(lr&&(wr||ranks.size>=25))why.push("AP "+published+" · "+(wr?"No. "+wr:"Outside the top 25")+" vs No. "+lr+".");
                if(run>=8)why.push(l+" had won "+run+" straight recorded games.");
                if(star)why.push(star.player+" scored "+star.pts+" for "+w+".");
                let weight=impact?13:lr===1?14:lr<=3?11:upset||big&&close?9:run>=8||lr<=5?8:4;
                if(!kind)weight=0;
                const headline=run>=8?w+" ends "+l+"’s "+run+"-win run":w+" beats "+(lr?"No. "+lr+" ":"")+l;
                const feature={...event,kind:kind||"Performance",title:kind?headline:star.player+" scores "+star.pts,
                    why:why.join(" "),score:title,weight,star,playerNews:impact||kind==="Performance"||star?.pts>=30};
                Object.assign(feature,reportedStory(event,w,l,Math.max(x,y),Math.min(x,y),data.as_of));
                events.push(feature);
            }
            event.star=star;
        } else forecastGame(event,g,profiles,data.as_of);
        events.push(event);
    }
    events.push({date:data.as_of,title:"The season so far",kind:"Present",weight:10,status:"As of",source:"Season results",
        teams:[],why:data.games.filter(g=>g.date<=data.as_of).length+" recorded finals"+(data.games.some(g=>g.date<=data.as_of)?" through "+data.games.findLast(g=>g.date<=data.as_of).date:". The season may not have started.")+" · "+data.scheduled.length+" fixtures without finals."});
    const phase=e=>e.status==="Scheduled"?2:e.kind==="Present"?1:0;
    events.sort((a,b)=>a.date.localeCompare(b.date)||phase(a)-phase(b));
    const windows=new Map();
    for(const event of events){
        if(event.kind!=="Forecast"||!event.weight)continue;
        const window=Math.floor(Date.parse(event.date)/(14*86400000));
        if((windows.get(window)?.weight||0)<event.weight)windows.set(window,event);
    }
    for(const event of windows.values())event.featured=true;
    postseason(events,data,projection);
    return events;
}

// Give major results priority over a nearby lesser upset without suppressing
// poll releases or a second landmark result on a consecutive day.
export function chapters(events) {
    const chosen=new Set();
    const games=[];
    events.forEach((e,i)=>{
        if(e.kind==="Forecast"){
            if(e.featured||![...chosen].some(j=>events[j].kind==="Forecast"))chosen.add(i);
            return;
        }
        if (!e.weight)return;
        if(e.kind==="AP"&&[...chosen].some(j=>events[j].kind==="AP"&&events[j].date===e.date))return;
        if(e.status==="Final"&&e.gameid)games.push(i);
        else if(e.weight>=5)chosen.add(i);
    });
    const winners=[];
    for(const i of games.sort((a,b)=>events[b].weight-events[a].weight)){
        const e=events[i];
        if(e.weight<8&&e.kind!=="Rivalry")continue;
        if(e.weight<10&&winners.some(j=>events[j].star?.team===e.star?.team&&Math.abs(Date.parse(events[j].date)-Date.parse(e.date))<6*86400000))continue;
        if(winners.some(j=>events[j].gameid===e.gameid ||
            (e.weight<12 && Math.abs(Date.parse(events[j].date)-Date.parse(e.date))<3*86400000)))continue;
        winners.push(i);
        chosen.add(i);
    }
    if(events.length)chosen.add(events.length-1);
    return [...chosen].sort((a,b)=>a-b);
}
