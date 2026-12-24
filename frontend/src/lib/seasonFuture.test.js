import test from "node:test";
import assert from "node:assert/strict";
import {story,chapters} from "./timeline.js";
import {track,laneOffset,roadAt} from "./seasonSpace.js";
import {calendar,conferencePath} from "./seasonFuture.js";


const data={season:"2026-27",as_of:"2026-12-12",games:[],scheduled:[
    {date:"2027-02-05",away_team:"A",home_team:"B",away_chance:.65,method:"Season model"}],
    net:[],polls:[],champions:[]};
const matchup={teams:[{team:"A",win_prob:.63},{team:"B",win_prob:.37}],winner:{team:"B"},round:1,round_name:"Championship"};
const projection={cutoff_date:data.as_of,field:[],games:[{...matchup,round:6}],
    conference_tournaments:Array.from({length:32},(_,i)=>({conference:"Conference "+i,champion:"B",
        standings:[{team:"A",record:[21.6,9.4]}],games:[matchup]}))};

test("fixture picks are separate from expected records and game status",()=>{
    const game=story(data,projection).find(e=>e.status==="Scheduled");
    assert.deepEqual(game.pick.map(t=>t.outcome),["W","L"]);
    assert.equal(game.records[0].regular,"22–9");
    assert.equal(game.date,"2027-02-05");
    assert.equal(game.asOf,data.as_of);
});

test("conference roads diverge, retain bracket upsets and return for the NCAA field",()=>{
    const events=story(data,projection);
    const road=track(events,chapters(events)).roads;
    assert.equal(road.names.length,32);
    const offset=(depth)=>new Set(road.names.map((_,i)=>laneOffset(road,depth,i)));
    assert.equal(offset(road.start).size,1);
    assert.equal(offset((road.start+road.end)/2).size,32);
    assert.equal(offset(road.end).size,1);
    assert.equal(events.filter(e=>e.championship).length,32);
    const final=events.find(e=>e.championship);
    assert.equal(final.estimated,true);
    assert.equal(final.pick[1].outcome,"W");
    assert.equal(final.pick[1].probability,.37);
    assert.equal(events.find(e=>e.junction==="merge").date,"2027-03-14");
    assert.equal(events.at(-1).date,"2027-04-05");
    assert.ok(events.every((e,i)=>!i||e.date>=events[i-1].date));
    assert.equal(calendar("2027-28").known,false);
});

test("an empty projection creates no phantom road or matchup",()=>{
    const events=story({...data,scheduled:[]},null);
    assert.deepEqual(events.map(e=>e.kind),["Present"]);
    assert.equal(track(events,[0]).roads,undefined);
});

const seeded={...matchup,teams:matchup.teams.map((t,i)=>({...t,seed:i?12:1}))};
const bracket={...projection,conference_tournaments:projection.conference_tournaments.map(c=>({...c,
    standings:[{team:"A",finish:1,conference_record:[17,3]},{team:"B",finish:2,conference_record:[14,6]}],
    games:[{...seeded,teams:[seeded.teams[0],{...seeded.teams[1],seed:5}]}]})),
    games:[1,2,4,5,6].map(round=>({...seeded,round}))};

test("selecting a road isolates the league title and local seeds, then restores national seeds",()=>{
    const events=story(data,bracket);
    assert.ok(!conferencePath(events,null).some(e=>e.lane!=null));
    const path=conferencePath(events,"Conference 2");
    const [title,final]=path.filter(e=>e.lane!=null);
    assert.equal(title.title,"A wins the Conference 2 regular-season title");
    assert.equal(title.status,"Projected");
    assert.equal(title.asOf,data.as_of);
    assert.equal(final.title,"B wins the Conference 2 tournament");
    assert.equal(final.pick[1].seed,5);
    assert.equal(final.upset,true);
    const games=path.filter(e=>e.kind==="Bracket"&&e.pick);
    assert.equal(games[0].pick[1].seed,12);
    assert.match(games[0].title,/upsets No. 1/);
    assert.match(games[1].title,/Cinderella.*Sweet 16/);
    assert.match(games[2].title,/Final Four/);
    assert.match(games[3].title,/title game/);
    assert.match(games[4].title,/national title/);
});

test("a tie in rounded league standings is not an outright title",()=>{
    const c=bracket.conference_tournaments[0];
    const standings=c.standings.map(row=>({...row,conference_record:[17,3]}));
    const events=story(data,{...bracket,conference_tournaments:[{...c,standings}]});
    assert.doesNotMatch(events.find(g=>g.regularTitle).title,/wins/);
});

test("a saved points range does not replace the season probability or leak after the cutoff",()=>{
    const game={...data.scheduled[0],away_margin:4.3,ranges:[[65,71,79],[61,66,70]]};
    const at=forecast_date=>story({...data,scheduled:[{...game,forecast_date}]},null).find(e=>e.regularGame);
    assert.equal(at(data.as_of).prediction,"A favored by 4.3");
    assert.equal(at(data.as_of).pick[0].median,71);
    assert.equal(at("2026-12-14").pick[0].median,undefined);
});

test("fork signs and the surfaces beneath them select the same road across viewport sizes",()=>{
    for(const count of [1,2,3]){
        for(let i=0;i<count;i++){
            const center=.045+.91*(i+.5)/count;
            assert.equal(roadAt(center,.5,count),i);
            assert.equal(roadAt(center,.56,count),i);
        }
        assert.equal(roadAt(.5,.39,count),-1);
        assert.equal(roadAt(.01,.77,count),-1);
    }
});

test("assigned NCAA sites place games in date order within a round",()=>{
    const games=["19","18"].map(day=>({...matchup,site:{date:"2027-03-"+day,city:"City",venue:"Arena"}}));
    const picks=story(data,{...projection,games}).filter(g=>g.kind==="Bracket"&&g.pick);
    assert.deepEqual(picks.map(g=>g.date),["2027-03-18","2027-03-19"]);
    assert.match(picks[0].why,/City · Arena/);
    assert.equal(picks[0].date,picks[0].until);
});
