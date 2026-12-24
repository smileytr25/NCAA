import test from "node:test";
import assert from "node:assert/strict";
import {boardsAt,pollHistory} from "./seasonBoards.js";
import {renderSpace,track} from "./seasonSpace.js";

test("AP top ten uses full preceding poll and updates in both directions",()=>{
    const polls=pollHistory([{team:"A",rank:18,date:"2026-11-02"},{team:"B",rank:1,date:"2026-11-02"},
        {team:"A",rank:8,date:"2026-11-09"}]);
    const at=date=>boardsAt({date},"2026-11-20",polls).poll;
    assert.equal(at("2026-11-09").rows[0].change,10);
    assert.deepEqual(at("2026-11-08").rows.map(r=>r.team),["B"]);
    assert.equal(at("2026-10-25"),undefined);
});

test("no odds before capture and no future changes past lock",()=>{
    const markets=[{date:"2026-11-29"},{date:"2026-12-03"}];
    const at=(date,status)=>boardsAt({date,status},"2026-12-01",[],markets).market;
    assert.equal(at("2026-11-28"),undefined);
    assert.equal(at("2027-01-01","Scheduled"),markets[0]);
    assert.equal(at("2026-11-15","Projected"),markets[0]);
});

test("only the destination pin remains during flight, stopping restores the field",()=>{
    const events=Array.from({length:12},()=>({date:"2026-12-10",kind:"Game",status:"Final"}));
    const path=track(events,[0,11]);
    const ctx=new Proxy({createLinearGradient:()=>({addColorStop(){}}),createRadialGradient:()=>({addColorStop(){}}),measureText:()=>({width:50})},
        {get:(target,key)=>target[key]??(()=>{})});
    const canvas={clientWidth:1280,clientHeight:800,getContext:()=>ctx};
    const camera={cursor:5,angle:0,pitch:0,time:0,zoom:1,destination:11};
    const draw=fold=>renderSpace(canvas,events,path,{...camera,fold},"#ff8800");
    assert.deepEqual(draw(1).map(p=>p.i),[11]);
    assert.ok(draw(0).length>1);
});
