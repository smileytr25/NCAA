import test from "node:test";
import assert from "node:assert/strict";
import {story,chapters} from "./timeline.js";

const game={date:"2026-11-11",gameid:"a",away_team:"A",home_team:"B",away_points:80,home_points:75,
    box:[{team:"A",player:"Jane",pts:40}]};
const data={as_of:game.date,games:[game],scheduled:[],champions:[],net:[],polls:[]};

test("same-day and later polls cannot create an upset",()=>{
    const poll={date:game.date,team:"B",rank:1};
    const events=story({...data,polls:[poll,{...poll,team:"C",date:"2026-11-12"}]});
    assert.deepEqual(events.map(e=>e.kind),["AP","Performance","Game","Present"]);
    assert.equal(story({...data,polls:[{...poll,date:"2026-11-10"},{team:"A",rank:21,date:"2026-11-10"}]}).some(e=>e.kind==="Upset"),true);
    assert.deepEqual(story({...data,as_of:"2026-10-01"}).map(e=>e.kind),["Present"]);
});

test("same-day scheduled games follow present and bracket closes playback",()=>{
    const events=story({...data,scheduled:[{date:game.date,away_team:"C",home_team:"D"}]},
        {cutoff_date:game.date,field:[],games:[]});
    assert.deepEqual(events.slice(-3).map(e=>e.status),["As of","Scheduled","Projected"]);
    assert.equal(chapters(events).at(-1),events.length-1);
});

test("a scoring total alone stays off the documentary itinerary",()=>{
    const events=story(data);
    assert.equal(events[0].kind,"Performance");
    assert.deepEqual(chapters(events).map(i=>events[i].kind),["Present"]);
});

test("reported features require the correct player, score, date and opponent",()=>{
    const duke={...game,date:"2026-11-17",away_team:"Illinois",home_team:"Duke",away_points:99,home_points:78,
        box:[{team:"Illinois",player:"Andrej Stojakovic",pts:46}]};
    const input={...data,as_of:duke.date,games:[duke],polls:[{date:"2026-11-16",team:"Duke",rank:5}]};
    assert.equal(story(input).some(e=>e.title==="46 at Cameron"),true);
    assert.equal(story({...input,games:[{...duke,away_points:98}]}).some(e=>e.coverage),false);
    assert.equal(story({...input,as_of:"2026-11-16"}).some(e=>e.coverage),false);
});

test("poll analysis never cites games played after publication",()=>{
    const events=story({...data,polls:[{team:"A",rank:14,date:"2026-11-02"},{team:"B",rank:2,date:"2026-11-02"},
        {team:"A",rank:1,date:"2026-11-10"}]});
    assert.deepEqual(events.find(e=>e.kind==="AP").related,[]);
});
