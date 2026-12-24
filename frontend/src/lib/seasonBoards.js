// Build changes against the whole poll before taking the first ten. A move
// from No. 11 is different from an entry with no prior rank.
export function pollHistory(polls) {
    const days=new Map();
    for(const row of polls){
        if(!days.has(row.date))days.set(row.date,[]);
        days.get(row.date).push(row);
    }
    let prior=new Map(),previous=null;
    return [...days.keys()].sort().map(date=>{
        const full=days.get(date);
        const rows=full.filter(r=>r.rank<=10).sort((a,b)=>a.rank-b.rank).map(({team,rank})=>({
            team,rank,change:prior.has(team)?prior.get(team)-rank:null,
        }));
        const snapshot={date,previous,rows};
        previous=date;
        prior=new Map(full.map(r=>[r.team,r.rank]));
        return snapshot;
    });
}

export function boardsAt(event,cutoff,polls,markets=[]) {
    const date=event.status==="Projected"||event.date>cutoff?cutoff:event.date;
    return {date,poll:polls.findLast(p=>p.date<=date),market:markets.findLast(m=>m.date<=date)};
}
