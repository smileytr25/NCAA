import { useEffect, useRef } from "react";

// Orthographic sphere. Rotate the surface coordinates while the arena lights stay fixed.
const surface = `
precision highp float;
varying vec2 uv;
uniform vec2 turn;
mat2 rotation(float a) { return mat2(cos(a),-sin(a),sin(a),cos(a)); }
void main(){
    float radius=length(uv);
    if(radius>=1.) discard;
    vec3 n=vec3(uv,sqrt(1.-radius*radius));
    vec3 p=n;
    p.xy=rotation(.54+turn.y)*p.xy;
    p.xz=rotation(.3+turn.x)*p.xz;
    p.yz=rotation(-.24+turn.y)*p.yz;
    float channel=min(min(abs(p.x),abs(p.y)),abs(abs(p.x)-.56-.59*p.y*p.y));
    // Stagger the rows of leather bumps along each latitude.
    vec2 grid=vec2(atan(p.x,p.z)*75.,asin(clamp(p.y,-1.,1.))*83.);
    grid.x+=.5*mod(floor(grid.y),2.);
    vec2 cell=fract(grid)-.5;
    float pebble=1.-smoothstep(.23,.53,length(cell));
    float grain=fract(sin(dot(floor(grid),vec2(45.23,9.21)))*4137.);
    float light=max(0.,dot(n,normalize(vec3(-.59,.77,.32))));
    float edge=pow(1.-n.z,2.);
    float blue=pow(max(0.,dot(n,normalize(vec3(.86,-.47,.08)))),5.);
    float leather=.64+.37*pebble+.18*grain+.36*pebble*cell.y;
    vec3 color=vec3(1.,.285,.058)*(.12+1.04*light+.28*n.z);
    color+=vec3(.54,.53,.43)*pow(light,8.);
    color+=vec3(.22,.5,.97)*blue;
    color*=leather*smoothstep(.014,.026,channel);
    color+=vec3(.018,.022,.034)+vec3(1.,.37,.08)*.23*exp(-abs(channel-.027)*450.);
    color+=mix(vec3(.3,.68,1.),vec3(1.,.45,.09),smoothstep(-.5,.3,n.y-n.x))*edge*1.8;
    gl_FragColor=vec4(color,1.);
}`;

function sphere(canvas) {
    const gl = canvas.getContext("webgl", { alpha: true, antialias: false });
    if (!gl) return;
    const program = gl.createProgram();
    function attach(type, source) {
        const shader = gl.createShader(type);
        gl.shaderSource(shader, source);
        gl.compileShader(shader);
        gl.attachShader(program, shader);
        gl.deleteShader(shader);
    }
    attach(gl.VERTEX_SHADER, "attribute vec2 pos; varying vec2 uv; void main(){ uv=pos; gl_Position=vec4(pos,0.,1.); }");
    attach(gl.FRAGMENT_SHADER, surface);
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
        gl.deleteProgram(program);
        return;
    }
    gl.useProgram(program);
    const buffer = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1,-1,3,-1,-1,3]), gl.STATIC_DRAW);
    const pos = gl.getAttribLocation(program, "pos");
    gl.enableVertexAttribArray(pos);
    gl.vertexAttribPointer(pos, 2, gl.FLOAT, false, 0, 0);
    const turn = gl.getUniformLocation(program, "turn");
    return {
        draw(x,y) {
            gl.uniform2f(turn,x,y);
            gl.drawArrays(gl.TRIANGLES, 0, 3);
        },
        dispose() {
            gl.deleteBuffer(buffer);
            gl.deleteProgram(program);
        }
    };
}

export default function CourtHero() {
    const ref = useRef(null);
    useEffect(() => {
        const canvas = ref.current;
        const hero = canvas.closest("section");
        const ball = sphere(canvas);
        if (!ball) return;
        canvas.dataset.ready = "true";
        const motion = matchMedia("(prefers-reduced-motion: reduce)");
        let x = 0, y = 0, frame;
        function aim(a,b) {
            cancelAnimationFrame(frame);
            if (motion.matches) return;
            function roll() {
                x += (a-x)*.09;
                y += (b-y)*.09;
                ball.draw(x,y);
                if (Math.abs(a-x)+Math.abs(b-y) > .001) frame = requestAnimationFrame(roll);
            }
            frame = requestAnimationFrame(roll);
        }
        function track(e) {
            const box = hero.getBoundingClientRect();
            aim((.72-(e.clientX-box.left)/box.width)*1.6, ((e.clientY-box.top)/box.height-.5)*.6);
        }
        const reset = () => aim(0,0);
        ball.draw(0,0);
        hero.addEventListener("pointermove",track);
        hero.addEventListener("pointerleave",reset);
        return () => {
            cancelAnimationFrame(frame);
            hero.removeEventListener("pointermove",track);
            hero.removeEventListener("pointerleave",reset);
            ball.dispose();
        };
    }, []);
    return <div className="arena" aria-hidden="true">
        <svg viewBox="0 0 760 540" fill="none">
            <defs>
                <linearGradient id="trail"><stop stopColor="#ff6420" stopOpacity="0"/><stop offset=".48" stopColor="#ff792e"/><stop offset="1" stopColor="#fff2c3"/></linearGradient>
                <pattern id="dust" width="97" height="83" patternUnits="userSpaceOnUse">
                    <circle cx="24" cy="25" r="1.1" fill="#ffb073"/><circle cx="67" cy="70" r=".8" fill="#fff"/>
                </pattern>
            </defs>
            <circle cx="380" cy="267" r="300" fill="url(#dust)" opacity=".55"/>
            <g stroke="url(#trail)">
                {[195,210,240].map(r=><circle key={r} cx="380" cy="261" r={r} opacity=".36" strokeDasharray={r===210?"1 6":"340 50 90 240"} strokeWidth={r===210?9:1}/>)}
                <g transform="rotate(-22 380 260)">
                    {[69,84,115].map(r=><ellipse key={r} cx="380" cy="260" rx={245+r} ry={r} opacity=".6"/>)}
                    <circle cx="709" cy="260" r="4" fill="#fff"/>
                </g>
            </g>
            <g stroke="#81caff" opacity=".52">
                {[1,2,3,4].map(i=><ellipse key={i} cx="380" cy="469" rx={80+i*i*10} ry={8+i*i} strokeDasharray={i===3?"2 5":"none"}/>)}
            </g>
        </svg>
        <div className="game-ball">
            <canvas ref={ref} width="800" height="800"/>
            <svg className="ball-seams" viewBox="0 0 100 100" fill="none" stroke="#230f0b" strokeWidth="1.8">
                <path transform="rotate(-32 50 50)" d="M0 50Q47 37 100 50 M44 0Q27 50 44 100 M15 14Q34 50 15 86 M82 10Q36 50 82 90"/>
            </svg>
        </div>
    </div>;
}
