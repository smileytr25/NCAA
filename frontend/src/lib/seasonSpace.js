// World units along the arena floor. Keep a minimum runway between chapters,
// even when two consecutive box scores share a date.
export function track(events, stops) {
    const positions = new Float64Array(events.length);
    let previous=0;
    for(const end of stops){
        const step=12+1500/Math.max(1,end-previous);
        for(let i=previous+1;i<=end;i++)positions[i]=positions[i-1]+step;
        previous=end;
    }
    const fork=events.findIndex(e=>e.junction==="split");
    const join=events.findIndex(e=>e.junction==="merge");
    if(fork>=0&&join>fork){
        positions.roads={start:positions[fork],end:positions[join],names:events[fork].lanes};
    }
    return positions;
}

// The fork opens and closes along world depth, independent of camera speed.
export function laneOffset(roads,depth,lane){
    if(!roads||lane==null)return 0;
    const spread=Math.max(0,Math.min(1,(depth-roads.start)/950,(roads.end-depth)/950));
    return (lane-(roads.names.length-1)/2)*42*spread*spread*(3-2*spread);
}

// Normalized junction geometry shared by pointer picking and canvas drawing.
function forkEdge(n,count,t,side){
    const spread=t*t*(3-2*t);
    const lane=(n+.5)/count-.5;
    const x=.5+lane*(.28+.63*spread);
    const radius=(.14/count)*(1-spread)+.08*spread;
    return [x+side*radius,.82-.36*t];
}

export function roadAt(x,y,count){
    const t=(.82-y)/.36;
    if(t<0||t>1)return -1;
    for(let i=0;i<count;i++){
        if(x>=forkEdge(i,count,t,-1)[0]&&x<=forkEdge(i,count,t,1)[0])return i;
    }
    return -1;
}

const TAU=2*Math.PI;
const wave=z=>260*Math.sin(z/830)+100*Math.cos(z/470);
const tint=e=>e.status==="Projected"?"#c1a3ff":e.status==="Scheduled"?"#54ddff":e.status==="Result unavailable"?"#8e9bad":"#a4c9ed";
const seed=n=>{
    const v=Math.sin(n*12.9898+77.233)*43758.5453;
    return v-Math.floor(v);
};
const crowd=Array.from({length:1900},(_,i)=>[seed(i),seed(i+2090),seed(i+4000),seed(i+6040)]);

export function renderSpace(canvas, events, path, camera, accent) {
    const w=canvas.clientWidth,h=canvas.clientHeight,dpr=Math.min(2,globalThis.devicePixelRatio||1);
    if(canvas.width!==Math.round(w*dpr)||canvas.height!==Math.round(h*dpr)){
        canvas.width=Math.round(w*dpr);
        canvas.height=Math.round(h*dpr);
    }
    const c=canvas.getContext("2d");
    c.setTransform(dpr,0,0,dpr,0,0);
    const {cursor,angle,zoom,pitch,time,hover}=camera;
    const index=Math.floor(cursor), active=Math.round(cursor);
    const z=path[index]+((path[index+1]??path[index])-path[index])*(cursor-index);
    const roads=path.roads;
    const chosen=roads?.names.indexOf(camera.route)??-1;
    const bank=angle+.18*Math.sin(z/1800+time*.00016);
    const cos=Math.cos(bank),sin=Math.sin(bank);
    const f=Math.min(w*1.18,h*1.06), distance=840/zoom;
    const eye=155+pitch+24*Math.cos(time*.00028);
    const cx=w*.5,cy=h*(w<h?.62:.54);
    function project(x,y,depth){
        const dx=x-wave(z),dz=depth-z;
        const d=distance+cos*dz+sin*dx;
        if(d<65)return null;
        const scale=f/d;
        return [cx+(cos*dx-sin*dz)*scale,cy+(eye-y)*scale,scale];
    }
    function line(a,b,color,width,alpha=1){
        if(!a||!b)return;
        c.globalAlpha=alpha;
        c.strokeStyle=color;
        c.lineWidth=width;
        c.beginPath();c.moveTo(a[0],a[1]);c.lineTo(b[0],b[1]);c.stroke();
    }
    function dot(x,y,r,color,alpha){
        c.fillStyle=color;c.globalAlpha=alpha;
        c.beginPath();c.arc(x,y,r,0,TAU);c.fill();
    }
    const night=c.createLinearGradient(0,0,0,h);
    for(const [stop,color] of [[0,"#01040c"],[.24,"#101e36"],[.51,"#304d72"],[.61,"#132239"],[1,"#030711"]]){
        night.addColorStop(stop,color);
    }
    c.fillStyle=night;c.fillRect(0,0,w,h);
    // Two decks of arena lights, suspended trusses and volumetric beams.
    for(let j=0;j<11;j++){
        const x=((j+.5)*1.5/11-bank*.23-z/80000)*w;
        const xx=((x%(w*1.5)+w*1.5)%(w*1.5))-w*.25;
        const y=h*(.14+.1*Math.cos((xx/w-.5)*3.9));
        const beam=c.createLinearGradient(0,y,0,h*.64);
        beam.addColorStop(0,"#80beff42");beam.addColorStop(1,"#78c4ff00");
        c.fillStyle=beam;c.globalAlpha=.43;
        c.beginPath();c.moveTo(xx-16,y);c.lineTo(xx+16,y);c.lineTo(xx+w*.2,h*.68);c.lineTo(xx-w*.08,h*.68);c.fill();
        const flare=c.createRadialGradient(xx,y,0,xx,y,w*.082);
        flare.addColorStop(0,"#cceaffab");flare.addColorStop(.25,"#438bff42");flare.addColorStop(1,"#1f6ad000");
        c.fillStyle=flare;c.globalAlpha=.86;c.fillRect(xx-w*.09,y-w*.09,w*.18,w*.18);
        for(let k=-4;k<=4;k++)for(let l=0;l<3;l++)dot(xx+k*w*.004,y+l*4,1.4,"#eefaff",.85);
    }
    for(let j=0;j<crowd.length;j++){
        const [row,v,r,glow]=crowd[j];
        const u=(row+2+Math.sin(bank)*.13-z%36000/36000)%1;
        dot(w*u,h*(.39+v*.16-.12*(u-.5)**2),.4+r,j%9?"#a9d3ff":accent,.08+.43*glow);
    }
    for(let j=0;j<190;j++){
        const depth=(j*377-z%4900+4900)%4900;
        const a=project(wave(z)+(seed(j)-.5)*2300,seed(j*9)*690,depth+z-450);
        if(a)dot(a[0],a[1],Math.min(2,a[2]),"#d7f0ff",.5);
    }
    // Project the runway and its luminous edges through the same lens as the pins.
    if(events[active]?.junction==="split"&&!camera.leg){
        // Face the junction head-on. Each labeled road fills the same
        // horizontal slot as its button and widens toward the viewer.
        const count=Math.min(3,roads?.names.length-camera.group||3);

        const colors=["#59dbff","#ffb260","#88f4c7"];
        for(let n=0;n<count;n++){
            function edge(t,side){
                const [x,y]=forkEdge(n,count,t,side);
                return [w*x,h*y];
            }
            c.beginPath();
            for(let i=0;i<=50;i++)c.lineTo(...edge(i/50,-1));
            for(let i=50;i>=0;i--)c.lineTo(...edge(i/50,1));
            c.globalAlpha=1;c.fillStyle="#10243d";c.fill();
            for(let i=0;i<50;i++){
                const t=i/50;
                for(const side of [-1,1]){
                    line(edge(t,side),edge(t+.02,side),colors[n],10,.13);
                    line(edge(t,side),edge(t+.02,side),colors[n],2,.95);
                }
                if(i%6<3)line(edge(t,0),edge(t+.02,0),"white",2,.6);
            }
        }
        c.globalAlpha=1;
        return [];
    }
    const widthAt=depth=>{
        if(!roads||chosen>=0)return 1;
        const outside=Math.max(roads.start-depth,depth-roads.end,0);
        return Math.min(1,outside/560);
    };
    const base=Math.floor(z/100)*100;
    const roadColors=["#5fcbff","#ab99ff","#ffb05e","#55ebcd","#ed82bd"];
    for(let k=65;k>=-23;k--){
        const d=base+k*100, fade=Math.max(0,1-Math.abs(d-z)/6700);
        const at=(x,offset=0)=>project(wave(d+offset)+x,0,d+offset);
        if(roads&&d+50>roads.start&&d+50<roads.end){
            line(at(-1400),at(1400),"#7fafd9",1,fade*.13);
            // Show a fan at the junction. A chosen road occupies the full
            // runway, with the other brackets absent from both draw and hit tests.
            const count=chosen>=0?1:Math.min(3,roads.names.length);
            for(let n=0;n<count;n++){
                const lane=count===1?(roads.names.length-1)/2:n*(roads.names.length-1)/(count-1);
                const x=laneOffset(roads,d,lane),next=laneOffset(roads,d+100,lane);
                const radius=chosen>=0?190:Math.min(110,roads.names.length*4);
                const color=roadColors[(chosen>=0?chosen:n)%roadColors.length];
                const slab=[at(x-radius),at(x+radius),at(next+radius,100),at(next-radius,100)];
                if(!slab.every(Boolean))continue;
                c.globalAlpha=fade*.93;c.fillStyle="#10243d";
                c.beginPath();slab.forEach(([sx,sy])=>c.lineTo(sx,sy));c.fill();
                c.globalAlpha=fade*.16;c.fillStyle=color;c.fill();
                for(const side of [-radius,radius]){
                    const a=at(x+side),b=at(next+side,100);
                    line(a,b,color,13,fade*.2);
                    line(a,b,color,3,fade);
                }
                if(k%2===0)line(at(x),at(next,100),"white",2,fade*.6);
            }
            continue;
        }
        const width=widthAt(d), endWidth=widthAt(d+100);
        const slab=[at(-190*width),at(190*width),at(190*endWidth,100),at(-190*endWidth,100)];
        if(slab.every(Boolean)){
            c.globalAlpha=fade*.72;c.fillStyle=k%2?"#182a44":"#192f4a";
            c.beginPath();slab.forEach(([x,y])=>c.lineTo(x,y));c.fill();
        }
        line(at(-1400),at(1400),"#7fafd9",1,fade*.13);
        for(const x of [-800,-600,-400,-210,-190,0,190,210,400,600,800]){
            const side=Math.abs(x)===190;
            const left=at(x*width),right=at(x*endWidth,100);
            if(side)line(left,right,accent,10,fade*.14);
            line(left,right,side?accent:"#a4d7ff",side?2:1,fade*(side?.92:x===0?.55:.18));
        }
        if(k%3===0)line(at(-14),at(14),"white",2,fade*.8);
    }
    const fold=camera.fold||0;
    const pins=[];
    for(let i=0;i<events.length;i++){
        if(fold===1&&i!==camera.destination)continue;
        if(camera.matches&&!camera.matches.has(i)&&i!==active)continue;
        const depth=path[i];
        if(Math.abs(depth-z)>6500&&i!==active)continue;
        const e=events[i], selected=i===(fold?camera.destination:active),major=e.weight>0;
        const x=wave(depth)+(e.junction?0:e.lane!=null?(i%2?100:-100):
            (i%2?1:-1)*(major?190:60+seed(i)*220));
        const p=project(x,0,depth);
        const lift=selected?1:1-fold;
        const tip=project(x,lift*(major?100+seed(i)*60:20+seed(i)*65),depth);
        if(!p||!tip||p[0]<-90||p[0]>w+90)continue;
        pins.push({i,e,p,tip,selected,major});
    }
    pins.sort((a,b)=>a.tip[2]-b.tip[2]);
    const hits=[];
    for(const {i,e,p,tip,selected,major} of pins){
        const [x,y,s]=tip;
        const focus=selected||hover===i;
        const color=focus?"#fff":major&&e.status!=="Projected"&&e.status!=="Scheduled"?accent:tint(e);
        const r=focus?16:Math.min(18,Math.max(major?4:1.6,s*(major?12:3.3)));
        const alpha=focus?1:(1-fold)*Math.min(.98,s*(major?2:1.45));
        line(p,tip,color,focus?2.5:major?1.8:1,alpha);
        dot(x,p[1],r*.52,color,alpha*.43);
        dot(x,y,r*2.3,color,alpha*.1);
        if(major||focus){
            c.save();c.translate(x,y);c.rotate(Math.PI/4);
            c.globalAlpha=alpha;c.fillStyle="#071222";c.strokeStyle=color;c.lineWidth=2;
            c.beginPath();c.roundRect(-r,-r,2*r,2*r,r*.34);c.fill();c.stroke();
            c.restore();
            if(r>8){
                // Basketball seams on the pin face, and a reflection on the floor.
                dot(x,y,r*.72,selected?accent:color,alpha);
                c.beginPath();
                c.ellipse(x,p[1],r*1.8,r*.4,0,0,TAU);
                c.strokeStyle=color;c.globalAlpha=.52*alpha;c.lineWidth=1;c.stroke();
                c.save();c.translate(x,y);c.rotate(-.36);
                line([-r*.7,0],[r*.7,0],"#131a25",1.5,alpha);
                line([0,-r*.7],[0,r*.7],"#131a25",1.5,alpha);
                for(const side of [-1,1]){
                    c.beginPath();c.moveTo(side*r*.47,-r*.55);
                    c.quadraticCurveTo(side*r*.1,0,side*r*.47,r*.55);c.stroke();
                }
                c.restore();
            }else dot(x,y,r*.49,selected?accent:color,alpha);
            if(focus||s>.68){
                c.font="bold 11px monospace";
                const label=(e.junction==="split"?"FORK":e.junction==="merge"?"NCAA":e.conference||e.kind).toUpperCase()+"  "+e.date.slice(5).replace("-","/");
                const width=c.measureText(label).width+16;
                c.fillStyle="#061122";c.globalAlpha=alpha;
                c.fillRect(x-width/2,y-r-31,width,20);
                c.fillStyle=color;c.fillText(label,x-width/2+8,y-r-17);
            }
        }else dot(x,y,r,color,alpha);
        hits.push({i,x,y,r});
    }
    c.globalAlpha=1;
    return hits;
}
