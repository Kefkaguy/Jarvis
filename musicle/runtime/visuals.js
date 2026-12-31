// Jarvis visuals: a particle sphere with a core, two orbits and a little drifting dust, computed on the GPU.
const Visuals=(()=>{
const TAU=Math.PI*2
// Points per layer: shell, core, orbits, dust.
const LAYERS=[7200,1100,1500,380],N=LAYERS.reduce((a,b)=>a+b)

const VERTEX=`#version 300 es
layout(location=0) in vec3 aDir;
layout(location=1) in vec4 aRnd;
layout(location=2) in float aLayer;
uniform float uTime,uScale,uDpr,uYaw,uPitch,uListen,uThink,uSpeak,uPlay,uLevel,uBoot,uDim,uDust;
uniform vec2 uRes,uCenter;
uniform vec3 uColA,uColB;
out vec4 vColor;
const float TAU=6.2831853;

float wave(vec3 p,float t){return (sin(p.x*2.1+t)+sin(p.y*2.4-t*1.2)+sin(p.z*2.7+t*.8))/3.;}

void main(){
 float t=uTime;
 if(aLayer>2.5){
  // Dust drifts slowly upward across the whole window.
  vec2 p=fract(aRnd.xy+vec2(sin(t*.07+aRnd.w*6.28)*.012,-t*.006*(.4+aRnd.z)));
  gl_Position=vec4(p.x*2.-1.,1.-p.y*2.,0.,1.);
  gl_PointSize=uDpr*(1.+aRnd.z*aRnd.z*2.4);
  float twinkle=.65+.35*sin(t*(.4+aRnd.w)+aRnd.x*30.);
  vColor=vec4(mix(uColA,uColB,aRnd.w),(.1+.3*aRnd.z)*twinkle*uDust);
  return;
 }
 vec3 d=aDir,p;
 float drift=wave(d*1.6,t*.7),alpha,size;
 float voice=uLevel*max(uListen,uSpeak);
 if(aLayer<.5){
  float r=1.+.045*drift+.006*sin(t*1.3);
  r+=uListen*uLevel*.26*wave(d*2.8,t*3.5);
  r+=uSpeak*uLevel*.13*sin(d.y*7.-t*9.);
  r+=uPlay*.022*sin(d.y*4.-t*2.2);
  p=d*r;size=2.1;alpha=0.;
 }else if(aLayer<1.5){
  float r=(.08+.3*pow(aRnd.x,.7))*(1.+.2*wave(d*3.,t*1.8))+voice*.16+.015*sin(t*1.6);
  float c=cos(t*.6),s=sin(t*.6);
  p=vec3(d.x*c+d.z*s,d.y,d.z*c-d.x*s)*r;size=1.8;alpha=.5;
 }else{
  float ring=step(.5,aRnd.x);
  float a=aRnd.y*TAU+t*(ring>.5?-.16:.22)*(1.+uThink*3.+uPlay*.5);
  float r=1.3+ring*.13+(aRnd.z-.5)*.045;
  p=vec3(cos(a)*r,(aRnd.w-.5)*.03+voice*.07*sin(a*7.+t*8.),sin(a)*r);
  float tilt=ring>.5?-.62:.42,c=cos(tilt),s=sin(tilt);
  p=vec3(p.x*c-p.y*s,p.x*s+p.y*c,p.z);
  p=vec3(p.x,p.y*.955-p.z*.296,p.y*.296+p.z*.955);
  float comet=pow(fract(a/TAU+(ring>.5?t*.05:-t*.06)),4.);
  size=1.3+comet*1.3+step(.985,aRnd.w)*2.;alpha=.16+.66*comet;
 }
 float c=cos(uYaw),s=sin(uYaw);p=vec3(p.x*c+p.z*s,p.y,p.z*c-p.x*s);
 c=cos(uPitch),s=sin(uPitch);p=vec3(p.x,p.y*c-p.z*s,p.y*s+p.z*c);
 float lens=3.6/(3.6+p.z);
 float front=clamp(.66-p.z*.45,.14,1.);
 // While planning, a soft highlight travels around it.
 vec3 q=normalize(vec3(sin(t*2.4),.35*sin(t*1.1),cos(t*2.4)));
 float sweep=uThink*pow(max(0.,dot(d,q)),5.);
 vec3 color=mix(uColA,uColB,smoothstep(-.8,.9,d.y+.25*drift));
 if(aLayer<.5){
  // Brighter toward the silhouette, so it reads as a glass sphere rather than a cloud.
  float rim=pow(1.-abs(normalize(p).z),1.7);
  color=mix(color,vec3(1),min(1.,sweep*.55+rim*.12));
  alpha=(.27+.75*rim)*front+sweep*.6+voice*.18;
  // A few brighter points give it sparkle.
  if(aRnd.z>.988){size*=1.9;alpha+=.3*front;color=mix(color,vec3(1),.5);}
 }else{
  color=mix(color,vec3(1),aLayer<1.5?.35:.2);
  alpha*=front+.2;
 }
 float born=1.-pow(1.-clamp(uBoot*1.4-aRnd.w*.4,0.,1.),3.);
 vec2 px=uCenter+p.xy*lens*uScale*(1.+(1.-born)*.3);
 gl_Position=vec4(px.x/uRes.x*2.-1.,1.-px.y/uRes.y*2.,0.,1.);
 gl_PointSize=max(1.2,uDpr*lens*(size+sweep*1.4)*clamp(uScale/160.,.8,1.5));
 vColor=vec4(color,alpha*born*uDim);
}`

const FRAGMENT=`#version 300 es
precision mediump float;
in vec4 vColor;out vec4 colour;
void main(){
 float a=vColor.a*smoothstep(.5,.18,length(gl_PointCoord-.5));
 colour=vec4(vColor.rgb*a,a);
}`

// Evenly spread directions, with random values and a layer number for every point.
function particles(){
 let seed=7;const random=()=>(seed=seed*16807%2147483647)/2147483647
 const dir=new Float32Array(3*N),rnd=new Float32Array(4*N),layer=new Float32Array(N)
 let at=0
 LAYERS.forEach((count,k)=>{
  for(let i=0;i<count;i++,at++){
   const y=1-2*(i+.5)/count,r=Math.sqrt(1-y*y),a=i*2.399963
   dir.set([Math.cos(a)*r,y,Math.sin(a)*r],3*at)
   rnd.set([random(),random(),random(),random()],4*at)
   layer[at]=k
  }
 })
 return{dir,rnd,layer}
}

function createField(host){
 let canvas=host,gl=canvas.getContext('webgl2',{alpha:true,antialias:false,powerPreference:'low-power'})
 let uniforms={},flat=null
 const data=particles()
 function build(){
  const program=gl.createProgram()
  for(const [type,source] of [[gl.VERTEX_SHADER,VERTEX],[gl.FRAGMENT_SHADER,FRAGMENT]]){
   const shader=gl.createShader(type);gl.shaderSource(shader,source);gl.compileShader(shader)
   if(!gl.getShaderParameter(shader,gl.COMPILE_STATUS))throw new Error(gl.getShaderInfoLog(shader))
   gl.attachShader(program,shader)
  }
  gl.linkProgram(program)
  if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw new Error(gl.getProgramInfoLog(program))
  gl.useProgram(program)
  ;[[data.dir,3],[data.rnd,4],[data.layer,1]].forEach(([values,size],i)=>{
   gl.bindBuffer(gl.ARRAY_BUFFER,gl.createBuffer());gl.bufferData(gl.ARRAY_BUFFER,values,gl.STATIC_DRAW)
   gl.enableVertexAttribArray(i);gl.vertexAttribPointer(i,size,gl.FLOAT,false,0,0)
  })
  uniforms={}
  for(let i=0;i<gl.getProgramParameter(program,gl.ACTIVE_UNIFORMS);i++){
   const name=gl.getActiveUniform(program,i).name
   uniforms[name]=gl.getUniformLocation(program,name)
  }
  gl.enable(gl.BLEND);gl.blendFunc(gl.ONE,gl.ONE)
 }
 // A small 2D sphere for machines without WebGL.
 function downgrade(){
  const next=canvas.cloneNode(false);canvas.replaceWith(next);canvas=next;gl=null;flat=canvas.getContext('2d')
 }
 if(gl)try{build()}catch(error){console.warn(error);downgrade()}
 else flat=canvas.getContext('2d')
 let lost=0
 canvas.addEventListener('webglcontextlost',e=>{e.preventDefault();lost=setTimeout(downgrade,2500)})
 canvas.addEventListener('webglcontextrestored',()=>{clearTimeout(lost);build()})
 return{
  get renderer(){return gl?'webgl2':'canvas'},
  draw(f){
   const w=Math.round(f.width*f.dpr),h=Math.round(f.height*f.dpr)
   if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h}
   if(!gl){
    flat.clearRect(0,0,w,h)
    if(f.dim<.01)return
    flat.fillStyle='rgb('+f.colorA.map(v=>v*255|0)+')'
    const c=Math.cos(f.yaw),s=Math.sin(f.yaw)
    for(let i=0;i<LAYERS[0];i+=4){
     const x=data.dir[3*i],y=data.dir[3*i+1],z=data.dir[3*i+2]
     flat.globalAlpha=(.3+.4*Math.max(0,x*s-z*c))*f.dim
     flat.fillRect((f.center[0]+(x*c+z*s)*f.scale)*f.dpr,(f.center[1]+y*f.scale)*f.dpr,2,2)
    }
    return
   }
   gl.viewport(0,0,w,h);gl.clear(gl.COLOR_BUFFER_BIT)
   for(const [name,v] of Object.entries({uTime:f.time,uScale:f.scale,uDpr:f.dpr,uYaw:f.yaw,uPitch:f.pitch,
    uListen:f.listen,uThink:f.think,uSpeak:f.speak,uPlay:f.play,uLevel:f.level,uBoot:f.boot,uDim:f.dim,uDust:f.dust}))
    if(uniforms[name]!==undefined)gl.uniform1f(uniforms[name],v)
   gl.uniform2fv(uniforms.uRes,[f.width,f.height]);gl.uniform2fv(uniforms.uCenter,f.center)
   gl.uniform3fv(uniforms.uColA,f.colorA);gl.uniform3fv(uniforms.uColB,f.colorB)
   // Without the sphere only the dust is drawn.
   if(f.dim<.01)gl.drawArrays(gl.POINTS,N-LAYERS[3],LAYERS[3]);else gl.drawArrays(gl.POINTS,0,N)
  }
 }
}

// A soft glow, one hairline that follows the real voice level, and an arc while something loads.
function drawHalo(g,{x,y,r,time,rgb,history,voice,busy,level,alpha}){
 if(alpha<.01)return
 const ink=a=>'rgba('+rgb+','+(a*alpha)+')'
 const glow=g.createRadialGradient(x,y,0,x,y,r*1.9)
 glow.addColorStop(0,ink(.13+level*.12));glow.addColorStop(.45,ink(.05+level*.04));glow.addColorStop(1,ink(0))
 g.fillStyle=glow;g.beginPath();g.arc(x,y,r*1.9,0,TAU);g.fill()
 g.beginPath()
 const steps=240
 for(let i=0;i<=steps;i++){
  const a=i/steps*TAU,at=(1+Math.cos(a))/2*(history.length-1),low=Math.floor(at)
  const heard=history[low]+(history[Math.min(history.length-1,low+1)]-history[low])*(at-low)
  const out=r*1.32+voice*heard*r*.14*(.6+.4*Math.sin(a*8+time*4))
  g[i?'lineTo':'moveTo'](x+Math.cos(a)*out,y+Math.sin(a)*out)
 }
 g.lineWidth=1.25;g.strokeStyle=ink(.1+voice*.35);g.stroke()
 if(busy>.02){
  const from=time*3.2
  g.beginPath();g.arc(x,y,r*1.32,from,from+1.1);g.lineWidth=2;g.lineCap='round';g.strokeStyle=ink(.85*busy);g.stroke();g.lineCap='butt'
 }
}

return{createField,drawHalo}
})()
