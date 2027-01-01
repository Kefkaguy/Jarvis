// @ts-nocheck three comes without types here, like in scene.ts
// The Mindspace: a space to fly through. What they think and what Jarvis remembers are orbs of light around a golden middle. Near to a thing it unfolds into what it is, and a model stands there as a model.
import * as THREE from 'three'
import { TransformControls } from 'three/examples/jsm/controls/TransformControls.js'
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js'
import { CSS3DObject, CSS3DRenderer } from 'three/examples/jsm/renderers/CSS3DRenderer.js'
import { thingOf } from './scene'

const V = THREE.Vector3, UP = new V(0, 1, 0), FINE = 2, UNIT = .0115 / FINE        // one pixel of a card in the space. Cards are drawn twice as large as needed, so that letters stay sharp close by
const NOISE = `float h(vec3 p){p=fract(p*.3183+.1);p*=17.;return fract(p.x*p.y*p.z*(p.x+p.y+p.z));}
float n(vec3 x){vec3 i=floor(x),f=fract(x);f=f*f*(3.-2.*f);return mix(mix(mix(h(i),h(i+vec3(1,0,0)),f.x),mix(h(i+vec3(0,1,0)),h(i+vec3(1,1,0)),f.x),f.y),mix(mix(h(i+vec3(0,0,1)),h(i+vec3(1,0,1)),f.x),mix(h(i+vec3(0,1,1)),h(i+vec3(1,1,1)),f.x),f.y),f.z);}
float fbm(vec3 p){float a=.5,s=0.;for(int i=0;i<6;i++){s+=a*n(p);p=p*2.03+7.1;a*=.5;}return s;}`
const hash = (s: string) => { let h = 2166136261; for (let i = 0; i < s.length; i++) h = Math.imul(h ^ s.charCodeAt(i), 16777619); return (h >>> 0) / 4294967296 }
const ease = (t: number) => t < .5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2
/** How the space can look: two colours of its clouds, the middle, the outer dust, and how much cloud there is. */
export const LOOKS: Record<string, string[] | any[]> = { gold: ['#1b3f8f', '#0f6f9c', '#ffc46b', '#63d4ff', .55], nebula: ['#3429a0', '#b0503c', '#ffe3c0', '#8fc4ff', 1], sea: ['#0a4f6b', '#0d8a7c', '#9ff5e0', '#3fa9d8', .8], ember: ['#6b1d12', '#b5521a', '#ffd08a', '#ff8a5c', .8], calm: ['#101522', '#151b2a', '#dfe8f2', '#8fa3b8', .25] }

/** The sky is painted once into a cube and costs nothing afterwards. */
function sky(renderer: any, look: any[]) {
  const scene = new THREE.Scene(), target = new THREE.WebGLCubeRenderTarget(1024, { type: THREE.HalfFloatType }), mat = new THREE.ShaderMaterial({
    side: THREE.BackSide, depthWrite: false, uniforms: { one: { value: new THREE.Color(look[0]) }, two: { value: new THREE.Color(look[1]) }, much: { value: look[4] } }, vertexShader: 'varying vec3 d;void main(){d=position;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',
    fragmentShader: `varying vec3 d;uniform vec3 one,two;uniform float much;${NOISE}
void main(){vec3 p=normalize(d);float band=exp(-pow(p.y*2.3+.25*sin(p.x*3.)+.18*sin(p.z*4.),2.)*1.5),w=fbm(p*2.2+fbm(p*1.7)*1.6),c=pow(smoothstep(.3,.92,fbm(p*3.1+4.+w)),1.5);
vec3 col=vec3(.012,.018,.03)+much*band*(mix(one,two,smoothstep(.35,.7,w))*c*1.15+two*pow(c,2.4)*.4);col*=1.-.5*smoothstep(.5,.72,fbm(p*5.+9.))*band;
float s=0.;for(int i=0;i<3;i++){float k=90.+70.*float(i);vec3 q=p*k,g=floor(q);float r=h(g);if(r>.987){float l=length(fract(q)-.5);s+=smoothstep(.34,.0,l)*(.25+.75*h(g+3.))*(.4+.6*band);}}
col+=s*vec3(.82,.9,1.)*.8;col=pow(max(col,0.),vec3(1.9))*1.3+(h(p*913.)-.5)*.0011;gl_FragColor=vec4(max(col,0.),1.);}` })
  const ball = new THREE.Mesh(new THREE.SphereGeometry(10, 48, 32), mat), eye = new THREE.CubeCamera(.1, 50, target)
  scene.add(ball); eye.update(renderer, scene); mat.dispose(); ball.geometry.dispose()
  return target
}
const GLOW = {       // the light within an orb, and around it
  vertexShader: `attribute float size,seed,glow,part;attribute vec3 tint;varying vec3 c;varying float g,pa;uniform float time,high;
void main(){vec4 m=modelViewMatrix*vec4(position,1.);float d=max(.1,-m.z);c=tint;pa=part;g=glow*(.9+.1*sin(time*(1.+seed)+seed*40.))*(1.-.6*clamp((d-150.)/170.,0.,1.));gl_Position=projectionMatrix*m;gl_PointSize=clamp(size*high/d,2.5,520.);}`,
  fragmentShader: `varying vec3 c;varying float g,pa;void main(){vec2 p=gl_PointCoord*2.-1.;float r=length(p);if(r>1.)discard;float core=smoothstep(.1,.02,r),halo=pow(max(0.,1.-r),3.4);vec3 col=mix(c,vec3(1.),core*.85)*(core*.9+halo*.42);float al=clamp((core+halo*.3)*g,0.,1.);
if(pa>=0.){float q=fract(atan(p.x,p.y)/6.28319+1.),ring=smoothstep(.018,.004,abs(r-.56));col+=ring*(q<pa?c*1.3:vec3(.15));al=max(al,ring*.9*g);}gl_FragColor=vec4(col*g,al);}`,
}
const ORB = {        // glass with something moving inside: bright at its edge, clear in its middle
  vertexShader: `attribute vec3 tint;attribute vec4 how;varying vec3 nn,vv,pp,c;varying vec4 w;void main(){vec4 m=modelViewMatrix*instanceMatrix*vec4(position,1.);nn=normalize(mat3(modelViewMatrix)*mat3(instanceMatrix)*normal);vv=normalize(-m.xyz);pp=position;c=tint;w=how;gl_Position=projectionMatrix*m;}`,
  fragmentShader: `varying vec3 nn,vv,pp,c;varying vec4 w;uniform float time;${NOISE}
void main(){float f=1.-max(0.,dot(normalize(nn),normalize(vv))),rim=pow(f,2.6),s=w.x;vec3 q=pp*(3.2+2.*fract(s*7.))+vec3(s*31.,time*.11,-time*.07);float cloud=smoothstep(.4,.85,fbm(q*.9)*1.15),spark=0.;vec3 gr=pp*13.+s*60.,ce=floor(gr);float hh=h(ce);if(hh>.8){vec3 ce2=vec3(h(ce+1.7),h(ce+5.3),h(ce+9.1))*.5+.25;spark=smoothstep(.24,.0,length(fract(gr)-ce2))*(.45+.55*sin(time*2.2+hh*90.));}float light=smoothstep(.82,1.,dot(normalize(nn),normalize(vec3(-.45,.75,.5))));
vec3 col=c*(rim*1.35+cloud*.42+.07)+mix(c,vec3(1.),.6)*(spark*.8+light*.55+pow(f,7.)*.9);float a=clamp(rim*.95+cloud*.34+spark*.6+light*.4+.2,0.,1.)*w.y;gl_FragColor=vec4(col*w.y*(.85+.5*w.z),a*.86);}`,
}
const LINE = {
  vertexShader: 'attribute float t,seed,lit;attribute vec4 tint;varying float u,s,l,f;varying vec4 c;void main(){u=t;s=seed;l=lit;c=tint;vec4 m=modelViewMatrix*vec4(position,1.);f=clamp(1.-(-m.z-30.)/170.,.14,1.);gl_Position=projectionMatrix*m;}',
  fragmentShader: 'varying float u,s,l,f;varying vec4 c;uniform float time;void main(){float v=.16+step(1.5,l)*.55,p=fract(time*v+s),d=abs(u-p),w=smoothstep(.07,0.,min(d,1.-d)),e=.35+.65*sin(u*3.1416),k=min(l,1.);float a=max(0.,.12+.34*k+w*(.3+.6*k))*e*f*c.a;gl_FragColor=vec4(mix(c.rgb,vec3(1.),w*.6)*a*1.4,a);}',
}
// Each kind has a form of its own, so that it is known from afar without reading.
const FORMS: Record<string, string> = { idea: 'gem', decision: 'cube', task: 'dart', tasks: 'dart', timeline: 'dart', website: 'gem', whiteboard: 'cube', document: 'cube', folder: 'cube', code: 'cube', widget: 'cube', chart: 'cube' }
const MASS: Record<string, number> = { project: 1.15, goal: .95, aim: .7, memory: .34, day: .4, talk: .3, task: .4, decision: .42 }

export function world(host: HTMLElement, o: any) {
  const canvas = document.createElement('canvas'), names = document.createElement('div'), css = new CSS3DRenderer(); css.domElement.className = 'g-cards'; canvas.className = 'g-sky'; names.className = 'g-names'; host.append(css.domElement, canvas, names)
  const renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true, powerPreference: 'high-performance' }), scene = new THREE.Scene(), cards = new THREE.Scene(), camera = new THREE.PerspectiveCamera(58, 1, .05, 2400)
  renderer.setPixelRatio(Math.min(1.75, devicePixelRatio)); renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = 1.15; renderer.setClearColor(0, 0); renderer.localClippingEnabled = true
  const pm = new THREE.PMREMGenerator(renderer), env = pm.fromScene(new RoomEnvironment(), .04); scene.environment = env.texture; scene.environmentIntensity = .55; pm.dispose()      // metal needs something to mirror, or it stays black
  const sun = new THREE.DirectionalLight('#fff4e0', 2.4), fill = new THREE.DirectionalLight('#7cc8ff', 1.1); sun.position.set(5, 9, 6); fill.position.set(-6, 2, -5); scene.add(sun, fill, new THREE.HemisphereLight('#dfeaff', '#232733', .7))
  const ion = new THREE.Color(o.ion), cards_ = { type: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor, blendSrcAlpha: THREE.OneFactor, blendDstAlpha: THREE.OneMinusSrcAlphaFactor }, blend = { transparent: true, depthWrite: false, blending: cards_.type, blendSrc: cards_.blendSrc, blendDst: cards_.blendDst, blendSrcAlpha: cards_.blendSrcAlpha, blendDstAlpha: cards_.blendDstAlpha }
  camera.rotation.order = 'YXZ'
  const clock = { value: 0 }, high = { value: 800 }, mood = { show: .4 }

  // --- the sky, and the golden middle around which everything turns
  let made: any = null, heart: any = null
  function dress(name: string) {
    const look = LOOKS[name] ?? LOOKS.gold; made?.dispose(); made = sky(renderer, look); scene.background = made.texture
    if (heart) { scene.remove(heart); heart.traverse((x: any) => { x.geometry?.dispose(); x.material?.dispose() }) }
    heart = new THREE.Group(); const gold = new THREE.Color(look[2]), outer = new THREE.Color(look[3]), N = o.calm ? 9000 : 26000, p = new Float32Array(N * 3), c = new Float32Array(N * 3), s = new Float32Array(N)
    for (let i = 0; i < N; i++) { const near = i < N * .4, r = near ? 1.5 + 20 * Math.random() ** 1.7 : 8 + 118 * Math.random() ** 1.3, arm = i % 4 * 1.5708, a = arm + Math.log(1 + r * .55) * 2.35 + (Math.random() - .5) * (near ? .8 : .42 + 6 / r), y = (Math.random() + Math.random() - 1) * (near ? 2.6 * Math.exp(-r * .12) + .5 : 1.2 + r * .035); p.set([Math.cos(a) * r, y - 9, Math.sin(a) * r], i * 3); const k = gold.clone().lerp(outer, Math.min(1, Math.max(0, (r - 12) / 46))).lerp(new THREE.Color('#fff'), Math.random() * .3); c.set([k.r, k.g, k.b], i * 3); s[i] = near ? .3 + Math.random() * .8 : .25 + Math.random() * .9 }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(p, 3)); g.setAttribute('tint', new THREE.BufferAttribute(c, 3)); g.setAttribute('size', new THREE.BufferAttribute(s, 1))
    const dust = new THREE.Points(g, new THREE.ShaderMaterial({ transparent: true, depthWrite: false, premultipliedAlpha: true, blending: THREE.AdditiveBlending, uniforms: { high, show: { value: 0 } }, vertexShader: 'attribute float size;attribute vec3 tint;varying vec3 c;varying float f;uniform float high;void main(){c=tint;vec4 m=modelViewMatrix*vec4(position,1.);float d=-m.z;f=smoothstep(.6,5.,d)*(1.-smoothstep(150.,300.,d));gl_Position=projectionMatrix*m;gl_PointSize=clamp(size*high*.14/max(.5,d),1.3,11.);}', fragmentShader: 'varying vec3 c;varying float f;uniform float show;void main(){float r=length(gl_PointCoord-.5)*2.;gl_FragColor=vec4(c*pow(max(0.,1.-r),1.7)*.8*f*show,0.);}' }))
    // The strands: long threads that follow the arms, as if everything were spun around the middle
    const q: number[] = [], t: number[] = [], L = o.calm ? 50 : 120; for (let i = 0; i < L; i++) { const arm = i % 4 * 1.5708 + (Math.random() - .5) * .75, from = 2 + Math.random() * 12, to = from + 14 + Math.random() * 46, off = (Math.random() - .5) * 3.4, sway = Math.random() * 6.3, M = 46; for (let j = 0; j < M; j++) for (const k of [j / M, (j + 1) / M]) { const r = from + (to - from) * k, a = arm + Math.log(1 + r * .55) * 2.35; q.push(Math.cos(a) * r + Math.sin(k * 5 + sway) * .5, off * (1 + k) + Math.sin(k * 7 + sway) * .5 - 9, Math.sin(a) * r + Math.cos(k * 6 + sway) * .5); const e = Math.sin(k * 3.1416) * (.03 + .09 * Math.random() ** 2 * (1 - r / 90) + .05 * (i % 9 === 0 ? 1 : 0)), x = gold.clone().lerp(outer, Math.max(0, (r - 20) / 60)); t.push(x.r * e, x.g * e, x.b * e) } }
    const lg = new THREE.BufferGeometry(); lg.setAttribute('position', new THREE.Float32BufferAttribute(q, 3)); lg.setAttribute('color', new THREE.Float32BufferAttribute(t, 3)); const strands = new THREE.LineSegments(lg, new THREE.LineBasicMaterial({ vertexColors: true, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, toneMapped: false }))
    const sunny = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.ShaderMaterial({ transparent: true, depthWrite: false, premultipliedAlpha: true, blending: THREE.AdditiveBlending, uniforms: { c: { value: gold }, show: { value: 0 }, time: clock }, vertexShader: 'varying vec2 u;void main(){u=uv*2.-1.;vec4 m=modelViewMatrix*vec4(0.,0.,0.,1.);m.xy+=position.xy*46.;gl_Position=projectionMatrix*m;}', fragmentShader: 'varying vec2 u;uniform vec3 c;uniform float show,time;void main(){float r=length(u);float a=pow(max(0.,1.-r),4.)*.85+.16/(1.+r*r*220.)*(1.+.06*sin(time*.9));a*=smoothstep(1.,.7,r);gl_FragColor=vec4(mix(c,vec3(1.),smoothstep(.16,0.,r)*.8)*a*show,0.);}' })); sunny.position.y = -9
    heart.add(dust, strands, sunny); heart.userData = { dust, strands, sunny }; heart.renderOrder = 0; scene.add(heart)
  }
  dress(o.look)
  // The floor of the free workspace
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(400, 400), new THREE.ShaderMaterial({ transparent: true, depthWrite: false, premultipliedAlpha: true, side: THREE.DoubleSide, uniforms: { c: { value: ion }, show: { value: 0 } }, vertexShader: 'varying vec3 p;void main(){vec4 w=modelMatrix*vec4(position,1.);p=w.xyz;gl_Position=projectionMatrix*viewMatrix*w;}', fragmentShader: 'varying vec3 p;uniform vec3 c;uniform float show;float g(vec2 q,float s){vec2 a=abs(fract(q/s-.5)-.5)/fwidth(q/s);return 1.-min(min(a.x,a.y),1.);}void main(){float d=length(p.xz-cameraPosition.xz),a=(g(p.xz,1.)*.16+g(p.xz,5.)*.34)*exp(-d*.035)*show;gl_FragColor=vec4(c*a,a*.6);}' })); floor.rotation.x = -Math.PI / 2; floor.position.y = -4; floor.renderOrder = 1; scene.add(floor)

  // --- what stands there
  const glowMat = new THREE.ShaderMaterial({ ...GLOW, ...blend, uniforms: { time: clock, high } }), lineMat = new THREE.ShaderMaterial({ ...LINE, ...blend, uniforms: { time: clock } }), orbMat = new THREE.ShaderMaterial({ ...ORB, ...blend, uniforms: { time: clock } })
  const glows = new THREE.Points(new THREE.BufferGeometry(), glowMat), lines = new THREE.LineSegments(new THREE.BufferGeometry(), lineMat); glows.frustumCulled = lines.frustumCulled = false; glows.renderOrder = 4; lines.renderOrder = 2; scene.add(lines, glows)
  const SHAPES: Record<string, any> = { ball: new THREE.IcosahedronGeometry(1, 11), gem: new THREE.OctahedronGeometry(1.18, 0), cube: new THREE.BoxGeometry(1.35, 1.35, 1.35), dart: new THREE.TetrahedronGeometry(1.3, 0) }, orbs: Record<string, any> = {}
  const hollow = new THREE.MeshBasicMaterial({ color: 0, transparent: true, side: THREE.DoubleSide, toneMapped: false, blending: THREE.CustomBlending, blendSrc: THREE.ZeroFactor, blendDst: THREE.ConstantAlphaFactor, blendAlpha: .1, blendSrcAlpha: THREE.ZeroFactor, blendDstAlpha: THREE.ConstantAlphaFactor })      // the card behind the canvas is seen through this, with a breath of the sky over it like on glass
  let nodes: any[] = [], links: any[] = [], by = new Map<string, any>(), chosen: string[] = [], over = '', alive = true, first = true, mode = '', joining = '', filter = (_: any) => true, place = { what: 'galaxy', id: '' }
  const line = new THREE.Line(new THREE.BufferGeometry().setFromPoints([new V(), new V()]), new THREE.LineBasicMaterial({ color: ion, transparent: true, opacity: .8 })); line.visible = false; line.frustumCulled = false; scene.add(line)

  function spread(list: any[], edges: any[]) {       // what he remembers has no place of its own, so it gets one that stays the same every time
    const places = list.filter(n => n.kind === 'project'), spot = new Map<string, any>()
    places.forEach((p, i) => { const r = 27 + 15 * Math.sqrt(i), a = i % 4 * 1.5708 + Math.log(1 + r * .55) * 2.35 + .25; spot.set(p.id, new V(Math.cos(a) * r, (hash(p.id) - .5) * 9, Math.sin(a) * r)) })
    const home = new Map<string, string>(); for (const e of edges) { if (spot.has(e.b) && !spot.has(e.a)) home.set(e.a, e.b); if (spot.has(e.a) && !spot.has(e.b)) home.set(e.b, e.a) }
    const count = new Map<string, number>(), days = list.filter(n => n.kind === 'day').sort((a, b) => b.when - a.when), talks = list.filter(n => n.kind === 'talk')
    for (const n of list) {
      if (spot.has(n.id)) continue
      const at = home.get(n.id), h = hash(n.id), key = at ?? (n.kind === 'day' || n.kind === 'talk' ? n.kind : 'loose'), k = count.get(key) ?? 0; count.set(key, k + 1)
      if (at) { const r = 4.6 + 1.5 * Math.sqrt(k), a = k * 2.39996, y = 1 - 2 * ((k * .618) % 1); spot.set(n.id, spot.get(at).clone().add(new V(Math.cos(a) * Math.sqrt(1 - y * y) * r, y * r * .75, Math.sin(a) * Math.sqrt(1 - y * y) * r))) }
      else if (n.kind === 'day') { const i = days.indexOf(n), a = -1.2 + i * .1; spot.set(n.id, new V(Math.cos(a) * (84 + i * .25), 9 + Math.sin(i * .5) * 2, Math.sin(a) * (84 + i * .25))) }
      else if (n.kind === 'talk') { const i = talks.indexOf(n), a = i * 2.39996; spot.set(n.id, new V(Math.cos(a) * 102, (h - .5) * 46, Math.sin(a) * 102)) }
      else { const a = k * 2.39996 + 2, r = 14 + 3.3 * Math.sqrt(k); spot.set(n.id, new V(Math.cos(a) * r, (h - .3) * (10 + r * .1), Math.sin(a) * r)) }
    }
    return spot
  }
  function set(list: any[], edges: any[]) {
    const old = by, spot = spread(list.filter(n => !n.own), edges); by = new Map(); let fresh = 0
    nodes = list.map(n => {
      const was = old.get(n.id), at = n.at?.length ? new V(n.at[0], n.at[1], n.at[2]) : spot.get(n.id) ?? was?.pos.clone() ?? new V(Math.cos(fresh * 1.1) * 9, 1 + (fresh++ % 3), Math.sin(fresh * 1.1) * 9)
      const r = was ?? { hop: 0, pos: at.clone(), rot: new THREE.Euler(), scale: 1, open: 0, born: first ? -hash(n.id) * 1.2 : 0, card: null, model: null, dim: 0 }
      const look = JSON.stringify([n.title, n.body, n.colour, n.data, n.kind]); if (was && was.look !== look && was.card) o.redraw(n)
      if (was && n.kind === 'goal' && (n.data?.progress ?? 0) >= 100 && (was.data?.progress ?? 0) < 100) wave(was.pos, n.hex, 9)
      if (was && was.model && was.data?.asset !== n.data?.asset) fold(was)
      Object.assign(r, n, { look, home: at, colour3: new THREE.Color(n.hex), turn: n.at?.length === 7 ? n.at.slice(3, 6) : [0, 0, 0], big: n.at?.length === 7 ? n.at[6] : 1, hold: n.own && n.kind === 'model' && !!(n.data.asset || n.data.model), form: n.own && n.kind === 'model' ? '' : FORMS[n.kind] ?? 'ball', mass: MASS[n.kind] ?? .62 })
      if (!r.away) r.goal = at.clone()
      if (was && was.model) paintModel(r)
      if (!was && !first) gather(at, n.hex)
      by.set(n.id, r); old.delete(n.id); return r
    })
    old.forEach(n => { wave(n.pos, n.hex, 2.5); fold(n) })
    const had = new Set(links.map(l => l.a + l.b)); links = edges.filter(e => by.has(e.a) && by.has(e.b)).map(e => ({ ...e, seed: hash(e.a + e.b), fresh: !first && e.own && !had.has(e.a + e.b) ? 2.6 : 0 })); first = false
    chosen = chosen.filter(i => by.has(i)); build(); if (place.what === 'focus') around(place.id); aim()
  }
  function build() {
    const n = nodes.length, geo = new THREE.BufferGeometry(); for (const [k, w] of [['position', 3], ['tint', 3], ['size', 1], ['seed', 1], ['glow', 1], ['part', 1]] as any) geo.setAttribute(k, new THREE.BufferAttribute(new Float32Array(n * w), w)); glows.geometry.dispose(); glows.geometry = geo
    const S = 16, g2 = new THREE.BufferGeometry(); for (const [k, w] of [['position', 3], ['tint', 4], ['t', 1], ['seed', 1], ['lit', 1]] as any) g2.setAttribute(k, new THREE.BufferAttribute(new Float32Array(links.length * S * 2 * w), w)); lines.geometry.dispose(); lines.geometry = g2
    for (const k of Object.keys(SHAPES)) {
      const mine = nodes.filter(x => x.form === k); if (orbs[k]) { scene.remove(orbs[k]); orbs[k].geometry.dispose(); orbs[k].dispose(); delete orbs[k] } if (!mine.length) continue
      const g = SHAPES[k].clone(); g.setAttribute('tint', new THREE.InstancedBufferAttribute(new Float32Array(mine.length * 3), 3)); g.setAttribute('how', new THREE.InstancedBufferAttribute(new Float32Array(mine.length * 4), 4)); const m = new THREE.InstancedMesh(g, orbMat, mine.length); m.frustumCulled = false; m.renderOrder = 3; m.userData.mine = mine; orbs[k] = m; scene.add(m)
    }
  }
  const near = () => { const s = new Set(chosen); if (over) s.add(over); const out = new Set(s); for (const l of links) { if (s.has(l.a)) out.add(l.b); if (s.has(l.b)) out.add(l.a) } return out }
  const A = new V(), B = new V(), C = new V(), D = new V(), M = new V(), Q = new THREE.Quaternion(), X = new THREE.Matrix4(), E = new THREE.Euler(), GOLD = new THREE.Color('#ffcf87')
  const shown = (n: any) => n.fits !== false && (place.what === 'galaxy' || place.what === 'build' ? place.what === 'galaxy' || n.own : n.member)
  function paint(dt: number) {
    const g = glows.geometry.attributes, close_ = near(), some = chosen.length > 0 || !!over; if (!g.position || !g.size) return
    nodes.forEach((n, i) => {
      const pop = ease(Math.min(1, Math.max(0, n.born) / .9)), want = !shown(n) ? place.what === 'galaxy' ? .1 : 0 : some && place.what === 'galaxy' && chosen.length && !close_.has(n.id) ? .38 : 1, c = n.colour3, lit = close_.has(n.id); n.dim += (want - n.dim) * (o.calm ? 1 : Math.min(1, dt * 4.5)); n.pop = pop
      const r = n.mass * Math.min(2.4, Math.max(.6, n.big)); g.position.setXYZ(i, n.pos.x, n.pos.y, n.pos.z); g.tint.setXYZ(i, c.r, c.g, c.b); g.size.setX(i, r * 5.2 * pop * (lit ? 1.2 : 1)); g.seed.setX(i, hash(n.id)); g.glow.setX(i, n.dim * pop * (1 - (n.hold ? .9 : 1) * n.open)); g.part.setX(i, n.kind === 'goal' && n.open < .4 ? (n.data?.progress ?? 0) / 100 : -1)
    })
    for (const k of ['position', 'tint', 'size', 'seed', 'glow', 'part']) g[k].needsUpdate = true
    for (const k in orbs) {
      const m = orbs[k], a = m.geometry.attributes; m.userData.mine.forEach((n: any, i: number) => { const s = n.mass * Math.min(2.4, Math.max(.6, n.big)) * n.pop * (1 - n.open) * (close_.has(n.id) ? 1.16 : 1) * (n.dim < .04 ? 0 : 1), h = hash(n.id) * 6; E.set(k === 'ball' ? 0 : .5 + h, clock.value * (k === 'ball' ? .05 : .3) + h, k === 'ball' ? 0 : .3); X.compose(n.pos, Q.setFromEuler(E), A.setScalar(Math.max(.0001, s))); m.setMatrixAt(i, X); a.tint.setXYZ(i, n.colour3.r, n.colour3.g, n.colour3.b); a.how.setXYZW(i, h / 6, n.dim, chosen.includes(n.id) ? 1 : over === n.id ? .6 : 0, 0) }); m.instanceMatrix.needsUpdate = a.tint.needsUpdate = a.how.needsUpdate = true
    }
    const l = lines.geometry.attributes, S = 16; let v = 0; if (!l.position) return
    for (const e of links) {
      const a = by.get(e.a), b = by.get(e.b); e.fresh = Math.max(0, e.fresh - dt); const lit = e.fresh > 0 ? 2 : chosen.includes(e.a) || chosen.includes(e.b) || over === e.a || over === e.b ? 1 : e.own ? .5 : 0, d = a.pos.distanceTo(b.pos), shy = (e.own || lit >= 1 ? 1 : Math.max(.1, 1 - d / 60)) * Math.min(a.dim, b.dim) * Math.min(a.pop, b.pop)
      M.copy(a.pos).add(b.pos).multiplyScalar(.5); M.y += d * .16 * (e.seed - .3); M.x += d * .2 * (e.seed - .5); M.z += d * .2 * (.5 - ((e.seed * 7) % 1)); const warm = e.own || lit >= 1 ? 0 : .65
      for (let i = 0; i < S; i++) for (const t of [i / S, (i + 1) / S]) { const u = 1 - t; l.position.setXYZ(v, u * u * a.pos.x + 2 * u * t * M.x + t * t * b.pos.x, u * u * a.pos.y + 2 * u * t * M.y + t * t * b.pos.y, u * u * a.pos.z + 2 * u * t * M.z + t * t * b.pos.z); const mix = (p: number, q: number, k: number) => (p * u + q * t) * (1 - warm) + k * warm; l.tint.setXYZW(v, mix(a.colour3.r, b.colour3.r, GOLD.r), mix(a.colour3.g, b.colour3.g, GOLD.g), mix(a.colour3.b, b.colour3.b, GOLD.b), shy); l.t.setX(v, t); l.seed.setX(v, e.seed); l.lit.setX(v, lit); v++ }
    }
    for (const k of ['position', 'tint', 't', 'seed', 'lit']) l[k].needsUpdate = true
  }

  // --- sparks: what comes into being gathers out of the dust, what is reached sends a ring through the space
  const BITS = 900, bits = { at: new Float32Array(BITS * 3), from: new Float32Array(BITS * 3), to: new Float32Array(BITS * 3), c: new Float32Array(BITS * 3), t: new Float32Array(BITS).fill(9), long: new Float32Array(BITS).fill(1), next: 0 }, bitGeo = new THREE.BufferGeometry(); bitGeo.setAttribute('position', new THREE.BufferAttribute(bits.at, 3)); bitGeo.setAttribute('tint', new THREE.BufferAttribute(bits.c, 3)); bitGeo.setAttribute('a', new THREE.BufferAttribute(new Float32Array(BITS), 1))
  const sparks = new THREE.Points(bitGeo, new THREE.ShaderMaterial({ transparent: true, depthWrite: false, premultipliedAlpha: true, blending: THREE.AdditiveBlending, uniforms: { high }, vertexShader: 'attribute float a;attribute vec3 tint;varying vec3 c;varying float f;uniform float high;void main(){c=tint;f=a;vec4 m=modelViewMatrix*vec4(position,1.);gl_Position=projectionMatrix*m;gl_PointSize=a<=0.?0.:clamp(high*.09/max(.3,-m.z),2.,16.);}', fragmentShader: 'varying vec3 c;varying float f;void main(){float r=length(gl_PointCoord-.5)*2.;gl_FragColor=vec4(mix(c,vec3(1.),.4)*pow(max(0.,1.-r),1.6)*f*1.3,0.);}' })); sparks.frustumCulled = false; sparks.renderOrder = 5; scene.add(sparks); let sparking = 0
  function gather(at: any, hex: string, many = 130, out = false) { if (o.calm) return; const c = new THREE.Color(hex); for (let i = 0; i < many; i++) { const k = bits.next = (bits.next + 1) % BITS, r = 1.5 + Math.random() * 5; A.randomDirection().multiplyScalar(r).add(at); B.randomDirection().multiplyScalar(.25).add(at); (out ? B : A).toArray(bits.from, k * 3); (out ? A : B).toArray(bits.to, k * 3); c.toArray(bits.c, k * 3); bits.t[k] = -Math.random() * .35; bits.long[k] = .7 + Math.random() * .6 } bitGeo.attributes.tint.needsUpdate = true; sparking = 2.2 }
  const rings: any[] = []; function wave(at: any, hex: string, far = 5) { if (o.calm) return; const m = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), new THREE.ShaderMaterial({ transparent: true, depthWrite: false, premultipliedAlpha: true, side: THREE.DoubleSide, blending: THREE.AdditiveBlending, uniforms: { c: { value: new THREE.Color(hex) }, t: { value: 0 } }, vertexShader: 'varying vec2 u;void main(){u=uv*2.-1.;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}', fragmentShader: 'varying vec2 u;uniform vec3 c;uniform float t;void main(){float r=length(u),w=smoothstep(.12,0.,abs(r-t*.9))*(1.-t);gl_FragColor=vec4(c*w*1.4,0.);}' })); m.position.copy(at); m.scale.setScalar(far); m.renderOrder = 5; scene.add(m); rings.push({ m, t: 0 }); gather(at, hex, 90, true) }
  function glitter(dt: number) {
    for (let i = rings.length - 1; i >= 0; i--) { const r = rings[i]; r.t += dt * .75; r.m.quaternion.copy(camera.quaternion); r.m.material.uniforms.t.value = 1 - (1 - Math.min(1, r.t)) ** 2; if (r.t >= 1) { scene.remove(r.m); r.m.geometry.dispose(); r.m.material.dispose(); rings.splice(i, 1) } }
    if (sparking <= 0) return; sparking -= dt; const a = bitGeo.attributes.a; for (let k = 0; k < BITS; k++) { if (bits.t[k] > bits.long[k]) { a.array[k] = 0; continue } bits.t[k] += dt; const t = Math.min(1, Math.max(0, bits.t[k] / bits.long[k])), e = t * t * (3 - 2 * t); for (let j = 0; j < 3; j++) bits.at[k * 3 + j] = bits.from[k * 3 + j] + (bits.to[k * 3 + j] - bits.from[k * 3 + j]) * e; a.array[k] = bits.t[k] < 0 ? 0 : Math.sin(t * Math.PI) } a.needsUpdate = bitGeo.attributes.position.needsUpdate = true
  }

  // --- things that unfold
  const WIDE: Record<string, number> = { tasks: 340, timeline: 380, image: 460, document: 430, folder: 320, website: 360, video: 560, audio: 340, chart: 560, whiteboard: 620, code: 520, widget: 440, model: 440 }
  /** Its own colours, or all of them drawn towards the one that was chosen for it. */
  function paintModel(n: any) { if (!n.model || n.model.userData.waiting) return; n.model.traverse((x: any) => { if (!x.isMesh || x === n.edge) return; for (const m of Array.isArray(x.material) ? x.material : [x.material]) { if (!m.color) continue; const own = m.userData.own ??= m.color.clone(); m.color.copy(own); if (n.colour) { m.color.lerp(n.colour3, .86).multiplyScalar(.6); } } }) }
  const holo = new THREE.MeshBasicMaterial({ color: ion, wireframe: true, transparent: true, opacity: .28, toneMapped: false, depthWrite: false })
  function unfold(n: any) {
    if (n.hold) {
      // While the model is on its way a hologram keeps its place
      const wait = new THREE.Group(), cage = new THREE.Mesh(new THREE.IcosahedronGeometry(.5, 1), holo), disc = new THREE.Mesh(new THREE.RingGeometry(.52, .54, 64), new THREE.MeshBasicMaterial({ color: ion, side: THREE.DoubleSide, transparent: true, opacity: .8, toneMapped: false })); cage.position.y = disc.position.y = .5; disc.rotation.x = Math.PI / 2; wait.add(cage, disc); wait.userData = { id: n.id, cage, disc, waiting: true }; n.model = wait; scene.add(wait); const wanted = n.data.asset ?? n.data.model
      o.model(n.data).then(thingOf).then((t: any) => {
        if (!alive || by.get(n.id) !== n || n.model !== wait || (n.data.asset ?? n.data.model) !== wanted) return; scene.remove(wait); t.userData.id = n.id; n.model = t; n.arrive = o.calm ? 1 : 0; n.plane = new THREE.Plane(new V(0, -1, 0), 0); t.traverse((x: any) => { if (x.isMesh) { x.frustumCulled = false; for (const m of Array.isArray(x.material) ? x.material : [x.material]) { m.clippingPlanes = [n.plane]; m.envMapIntensity = 1 } } })
        if (t.userData.clips?.length && !o.calm) { n.mixer = new THREE.AnimationMixer(t.userData.root); n.mixer.clipAction(t.userData.clips.find((c: any) => /idle|walk|fly|survey/i.test(c.name)) ?? t.userData.clips[0]).play() } const edge = new THREE.Mesh(new THREE.RingGeometry(.62, .66, 72), disc.material.clone()); edge.rotation.x = Math.PI / 2; t.add(edge); n.edge = edge; scene.add(t); paintModel(n); gather(n.pos, n.hex, 160); o.sound?.('arrive', n.pos)
      }).catch((p: any) => { if (by.get(n.id) === n) { n.lost = true; scene.remove(wait); n.model = null; n.hold = false; o.missing?.(n.id, p) } }); return
    }
    const box = document.createElement('div'); box.className = 'g-card k-' + n.kind; box.style.width = (WIDE[n.kind] ?? 330) * FINE + 'px'; box.dataset.id = n.id; const inner = document.createElement('div'); inner.style.zoom = String(FINE); box.append(inner)
    const obj = new CSS3DObject(box), hole = new THREE.Mesh(new THREE.BufferGeometry(), hollow); hole.renderOrder = 1; hole.userData.id = n.id; cards.add(obj); scene.add(hole); n.card = { box, inner, obj, hole, w: 0, h: 0 }
    const size = () => { const w = box.offsetWidth, h = box.offsetHeight; if (!w || !n.card || w === n.card.w && h === n.card.h) return; n.card.w = w; n.card.h = h; const r = 20 * FINE * UNIT, x = w * UNIT / 2, y = h * UNIT / 2, s = new THREE.Shape(); s.moveTo(-x + r, -y); s.lineTo(x - r, -y); s.quadraticCurveTo(x, -y, x, -y + r); s.lineTo(x, y - r); s.quadraticCurveTo(x, y, x - r, y); s.lineTo(-x + r, y); s.quadraticCurveTo(-x, y, -x, y - r); s.lineTo(-x, -y + r); s.quadraticCurveTo(-x, -y, -x + r, -y); hole.geometry.dispose(); hole.geometry = new THREE.ShapeGeometry(s, 8) }
    n.card.eye = new ResizeObserver(size); n.card.eye.observe(box); o.card(n, inner); size()
  }
  function fold(n: any) {
    if (n.card) { n.card.eye.disconnect(); o.uncard(n.id, n.card.inner); cards.remove(n.card.obj); n.card.box.remove(); scene.remove(n.card.hole); n.card.hole.geometry.dispose(); n.card = null }
    if (n.model) { scene.remove(n.model); n.mixer?.stopAllAction(); n.mixer = null; n.model.traverse((x: any) => { if (x.material === holo) return x.geometry?.dispose(); x.geometry?.dispose(); (Array.isArray(x.material) ? x.material : x.material ? [x.material] : []).forEach((m: any) => { for (const k of ['map', 'normalMap', 'roughnessMap', 'metalnessMap', 'emissiveMap', 'aoMap']) m[k]?.dispose(); m.dispose() }) }); n.model = null }
  }
  /** Only what is near is there as itself, and never more than a handful, so that a thousand things cost no more than twenty. */
  let asked = 0
  function unfolding(dt: number, now: number) {
    if (now - asked > 160) {
      asked = now; camera.getWorldDirection(D); const wide = place.what === 'build' ? 2.4 : 1
      const list = nodes.filter(n => shown(n) && (n.own || place.what === 'focus')).map(n => ({ n, d: n.pos.distanceTo(camera.position) / Math.max(.6, n.big) / (n.hold ? 2 : 1) * (A.copy(n.pos).sub(camera.position).dot(D) < -2 ? 3 : 1) * (chosen.includes(n.id) ? .5 : 1) })).sort((a, b) => a.d - b.d)
      for (const n of nodes) n.want = false; list.forEach((x, i) => { x.n.want = i < 18 && x.d < (x.n.open ? 29 : 25) * wide })
    }
    for (const n of nodes) {
      const want = n.want ? 1 : 0; if (!want && !n.open && !n.card && !n.model) continue
      if (want && !n.card && !n.model && !n.lost) unfold(n)
      if (n.open !== want) n.open = o.calm ? want : want ? Math.min(1, n.open + dt * 2.2) : Math.max(0, n.open - dt * 3.2)
      if (!n.open && !want) { fold(n); continue }
      const s = (1 - (1 - n.open) ** 3) * (n.open < 1 && want ? 1 + .12 * Math.sin(n.open * Math.PI) : 1)
      if (n.card) { const k = Math.max(.0001, s * n.scale); for (const x of [n.card.obj, n.card.hole]) { x.position.copy(n.pos); if (n.own && place.what !== 'focus') x.rotation.copy(n.rot); else x.quaternion.slerp(camera.quaternion, o.calm ? 1 : Math.min(1, dt * 3)) } n.card.obj.scale.setScalar(k * UNIT); n.card.hole.scale.setScalar(k); n.card.obj.visible = n.card.hole.visible = n.open > .01; n.card.box.classList.toggle('on', chosen.includes(n.id)) }
      if (n.model) {
        const size = n.scale * 3, m = n.model; m.position.copy(n.pos); m.position.y += (o.calm || place.what === 'build' ? 0 : Math.sin(now * .0009 + hash(n.id) * 9) * .06) - size / 2; m.rotation.copy(n.rot); m.scale.setScalar(Math.max(.0001, s * size))
        if (m.userData.waiting) { m.userData.cage.rotation.y += dt * .9; m.userData.cage.rotation.x += dt * .3; m.userData.disc.position.y = .5 + .42 * Math.sin(now * .0024) }
        else if (n.arrive < 1) { n.arrive = Math.min(1, n.arrive + dt / 1.7); const y = m.position.y + size * (1.06 * ease(n.arrive) - .03); n.plane.constant = y; if (n.edge) { n.edge.position.y = 1.06 * ease(n.arrive) - .03; n.edge.material.opacity = 1 - n.arrive } if (n.arrive >= 1) { m.traverse((x: any) => { if (x.isMesh) for (const q of Array.isArray(x.material) ? x.material : [x.material]) { q.clippingPlanes = null; q.needsUpdate = true } }); m.remove(n.edge); n.edge = null } }
        n.mixer?.update(dt)
      }
    }
  }

  // --- flying. Near to things it goes slowly, far out quickly, so that one speed fits everywhere
  const keys = new Set<string>(), speed = new V(), turn = { yaw: 0, pitch: 0, toYaw: 0, toPitch: 0 }; let trip: any = null, push = new V(), walking = false, quick = 1, pace = 12, orbit = o.move === 'orbit'; const mid_ = new V()
  const typing = () => !!(document.activeElement as HTMLElement)?.closest?.('input,textarea,select,[contenteditable=true]')
  const MOVES = /^(Key[WASD]|Arrow\w+|Space|ShiftLeft|ShiftRight|ControlLeft|ControlRight)$/
  const moving = () => ['KeyW', 'KeyA', 'KeyS', 'KeyD', 'Space'].some(k => keys.has(k))
  const down = (e: KeyboardEvent) => {
    if (typing() || e.metaKey || e.altKey || !MOVES.test(e.code)) return
    const mod = e.code.startsWith('Shift') || e.code.startsWith('Control'); if (!mod && !walking && !moving() && (e.ctrlKey || e.shiftKey && e.code === 'KeyA')) return        // standing still these are commands, on the way they are steps
    if (!mod && mode && e.code === 'KeyS') return
    keys.add(e.code); if (!mod) { trip = null; if (e.code !== 'Space' || !(e.target as HTMLElement).closest?.('button')) e.preventDefault() }
  }
  const up = (e: KeyboardEvent) => { keys.delete(e.code) }, blur = () => keys.clear()
  const center = () => chosen.length ? by.get(chosen[0])?.pos ?? mid_ : mid_
  function walk(dt: number) {
    const k = (...c: string[]) => c.some(x => keys.has(x)) ? 1 : 0, f = k('KeyW') - k('KeyS'), s = k('KeyD') - k('KeyA'), h = k('Space') - (moving() || walking || keys.size === 1 ? k('ControlLeft', 'ControlRight') : 0), t = k('ArrowLeft') - k('ArrowRight'), p = k('ArrowUp') - k('ArrowDown'); quick += ((k('ShiftLeft', 'ShiftRight') ? 3.4 : 1) - quick) * Math.min(1, dt * 5)
    let d = 90; for (const n of nodes) if (shown(n)) d = Math.min(d, n.pos.distanceTo(camera.position)); pace += (Math.max(6, Math.min(34, d * 1.15)) - pace) * Math.min(1, dt * 2.5)
    if (t || p) { trip = null; turn.toYaw += t * dt * 1.5; turn.toPitch = Math.max(-1.45, Math.min(1.45, turn.toPitch + p * dt * 1.1)) }
    camera.getWorldDirection(D); A.crossVectors(D, UP).normalize(); B.set(0, 0, 0).addScaledVector(D, f).addScaledVector(A, s).addScaledVector(UP, h); if (B.lengthSq()) { B.normalize().multiplyScalar(pace * quick); trip = null }
    speed.lerp(B, 1 - Math.exp(-dt * (B.lengthSq() ? 4.6 : 4))); if (speed.lengthSq() < 1e-5) speed.set(0, 0, 0)
    if (push.lengthSq() > 1e-4) { const e = 1 - Math.exp(-dt * 8); camera.position.addScaledVector(push, e); push.multiplyScalar(1 - e) }
    camera.position.addScaledVector(speed, dt); if (camera.position.length() > 300) camera.position.setLength(300); if (place.what === 'build' && camera.position.y < floor.position.y + .5) camera.position.y = floor.position.y + .5
    if (trip) {
      trip.t = Math.min(1, trip.t + dt / trip.long); const t = ease(trip.t); camera.position.lerpVectors(trip.from, trip.to, t); camera.position.y += Math.sin(t * Math.PI) * trip.arc; camera.quaternion.slerpQuaternions(trip.q0, trip.q1, ease(Math.min(1, trip.t * 1.12)))
      straight(); if (trip.t >= 1) { const d = trip.done; trip = null; d?.() }
    } else { const m = o.calm ? 1 : 1 - Math.exp(-dt * 18); turn.yaw += (turn.toYaw - turn.yaw) * m; turn.pitch += (turn.toPitch - turn.pitch) * m; camera.rotation.set(turn.pitch, turn.yaw, 0) }
  }
  const straight = () => { const e = new THREE.Euler().setFromQuaternion(camera.quaternion, 'YXZ'); turn.yaw = turn.toYaw = e.y; turn.pitch = turn.toPitch = e.x }
  const look = (from: any, to: any) => new THREE.Quaternion().setFromRotationMatrix(new THREE.Matrix4().lookAt(from, to, UP))
  function fly(to: any, at: any, done?: () => void, long?: number) { const d = camera.position.distanceTo(to); speed.set(0, 0, 0); push.set(0, 0, 0); trip = { from: camera.position.clone(), to: to.clone(), q0: camera.quaternion.clone(), q1: look(to, at), t: o.calm ? .999 : 0, long: long ?? Math.min(2.2, .75 + d * .014), arc: Math.min(6, d * .05), done } }
  /** In front of what is meant: so far away that all of it has room between the two sides, and in the middle of that room. */
  function go(ids: string[], done?: () => void) {
    const list = ids.map(i => by.get(i)).filter(Boolean); if (!list.length) return
    const box = new THREE.Box3(); list.forEach(n => box.expandByPoint(n.goal)); const mid = box.getCenter(new V()), turned = list.length === 1 && list[0].own && !list[0].hold && place.what !== 'focus'
    const back = turned ? new V(0, 0, 1).applyEuler(new THREE.Euler(...list[0].turn)) : A.copy(camera.position).sub(mid).setY(0).lengthSq() < .01 ? new V(0, 0, 1) : A.copy(camera.position).sub(mid).setY(0).normalize().clone(); back.y += list[0].hold ? .22 : .07; back.normalize(); mid_.copy(mid)
    const right = new V().crossVectors(UP, back).normalize(), W = host.clientWidth, H = host.clientHeight, [l, r] = o.sides?.() ?? [0, 0], tan = Math.tan(camera.fov * Math.PI / 360); let w = 1.4, h = 1.2
    for (const n of list) { const x = Math.abs(A.copy(n.goal).sub(mid).dot(right)), y = Math.abs(n.goal.y - mid.y), size = n.hold ? [1.9, 1.9] : n.own || place.what === 'focus' ? [(n.card?.w ?? (WIDE[n.kind] ?? 330) * FINE) * UNIT / 2, (n.card?.h ?? 260 * FINE) * UNIT / 2] : [1.6, 1.4]; w = Math.max(w, x + size[0] * n.big); h = Math.max(h, y + size[1] * n.big) }
    const d = Math.min(170, Math.max(n_min(list), w * 1.16 / (tan * (W - l - r) / H), h * 1.5 / tan)), to = mid.clone().addScaledVector(back, d), side = right.multiplyScalar((r - l) / H * tan * d); fly(to.add(side), mid.clone().add(side), done)
  }
  const n_min = (list: any[]) => list.length === 1 && !list[0].own ? 5.5 : 3.6
  const front = (far = 7) => { camera.getWorldDirection(D); return camera.position.clone().addScaledVector(D, far) }
  /** The nearest place in front of them where nothing stands yet, as seen from here. */
  function free(far = 7.5) {
    camera.getWorldDirection(D); const right = new V().crossVectors(D, UP).normalize(), base = front(far), spots: any[] = []
    for (let ring = 0; ring < 7; ring++) for (const [x, y] of ring ? [[1, 0], [-1, 0], [0, 1], [0, -1], [1, 1], [-1, 1], [1, -1], [-1, -1]] : [[0, 0]]) spots.push([x * ring * 6.2, y * ring * 4.6])
    const seen = nodes.filter(n => n.own).map(n => { const r = n.goal.clone().sub(camera.position), z = r.dot(D); return z > .5 ? { x: r.dot(right) / z * far, y: r.y / z * far, k: far / z * n.big } : null }).filter(Boolean) as any[]
    const hit = spots.find(([x, y]) => !seen.some(s => Math.abs(s.x - x) < 2.4 + 2.4 * s.k && Math.abs(s.y - y - base.y + camera.position.y + D.y * far) < 1.9 + 1.9 * s.k)) ?? spots[0]
    return base.addScaledVector(right, hit[0]).add(new V(0, hit[1], 0)).toArray()
  }
  const facing = () => [0, Math.atan2(camera.position.x - front().x, camera.position.z - front().z), 0]

  // --- the three spaces
  const home_ = { from: new V(), at: new V() }
  /** Everything that hangs together with one thing stands around it, and the rest of the galaxy steps back. */
  function around(id: string) {
    const n = by.get(id); if (!n) return; for (const x of nodes) { x.member = false; x.hop = 0 } n.member = true; const ring: any[] = []; let edge = [id]
    for (let hop = 0; hop < 2 && ring.length < 22; hop++) { const next: string[] = []; for (const l of links) for (const [a, b] of [[l.a, l.b], [l.b, l.a]]) if (edge.includes(a) && !by.get(b).member && ring.length < 22 && (hop === 0 || l.own)) { by.get(b).member = true; by.get(b).hop = hop; ring.push(by.get(b)); next.push(b) } edge = next }
    n.away = true; n.goal = n.home.clone(); const face = Math.atan2(camera.position.x - n.home.x, camera.position.z - n.home.z), right = new V(Math.cos(face), 0, -Math.sin(face)), to = new V(Math.sin(face), 0, Math.cos(face)), inner = Math.min(ring.length, 6)
    ring.forEach((x, i) => { x.away = true; const lap = i < inner ? 0 : 1, k = lap ? i - inner : i, of = lap ? ring.length - inner : inner, a = (k + (lap ? .5 : of === 2 ? 0 : .25)) / of * Math.PI * 2, w = lap ? 10.6 : 5.5, h = lap ? 6.2 : 3.3; x.goal = n.home.clone().addScaledVector(right, Math.cos(a) * w).addScaledVector(to, (lap ? -3 : 0) + Math.abs(Math.cos(a)) * 2.2).add(new V(0, Math.sin(a) * h, 0)) })
  }
  function enter(what: string, id = '') {
    if (place.what === 'galaxy') { home_.from.copy(camera.position); home_.at.copy(front(20)) }
    for (const n of nodes) if (n.away) { n.away = false; n.goal = n.home.clone() }
    const was = place.what; place = { what, id }; o.space?.(what, id)
    if (what === 'focus') { around(id); const n = by.get(id); wave(n.pos, n.hex, 14); go(nodes.filter(x => x.member && (x.hop ?? 0) === 0).map(x => x.id)) }
    else if (what === 'build') { const mine = nodes.filter(n => n.own); floor.position.y = Math.min(-2, ...mine.map(n => n.goal.y - 1.6 * n.big)); mine.length ? go(mine.slice(-12).map(n => n.id)) : fly(new V(0, 3, 13), new V(0, 0, 0)) }
    else if (was !== 'galaxy') fly(home_.from, home_.at)
  }

  // --- pulling, turning, sizing
  const pivot = new THREE.Object3D(), gizmo = new TransformControls(camera, canvas); scene.add(pivot); const helper = gizmo.getHelper ? gizmo.getHelper() : gizmo; helper.renderOrder = 9; scene.add(helper); gizmo.setSize(.9); let start: any = null, busy = false
  function aim() { gizmo.detach(); if (!mode || !chosen.length) return; const list = chosen.map(i => by.get(i)).filter(n => n && (n.own || mode === 'translate')); if (!list.length) return; pivot.position.copy(list.reduce((s, n) => s.add(n.pos), new V()).divideScalar(list.length)); pivot.rotation.set(0, 0, 0); if (list.length === 1) pivot.rotation.copy(list[0].rot); pivot.scale.setScalar(1); gizmo.setMode(mode); gizmo.setSpace(list.length === 1 && mode !== 'translate' ? 'local' : 'world'); gizmo.attach(pivot) }
  const grab = () => { pivot.updateMatrixWorld(); start = { inv: pivot.matrixWorld.clone().invert(), list: chosen.map(i => by.get(i)).filter(Boolean).map(n => ({ n, m: new THREE.Matrix4().compose(n.pos, new THREE.Quaternion().setFromEuler(n.rot), new V(n.scale, n.scale, n.scale)) })) } }
  function drag() { if (!start) return; pivot.updateMatrixWorld(); const m = pivot.matrixWorld.clone().multiply(start.inv), q = new THREE.Quaternion(), s = new V(); for (const { n, m: was } of start.list) { const t = m.clone().multiply(was); t.decompose(A, q, s); n.pos.copy(A); n.goal.copy(A); if (n.own) { n.rot.setFromQuaternion(q); n.turn = [n.rot.x, n.rot.y, n.rot.z]; n.scale = n.big = Math.max(.15, Math.min(40, was.getMaxScaleOnAxis() * (mode === 'scale' ? farthest(pivot.scale) : 1))) } } }
  const farthest = (s: any) => [s.x, s.y, s.z].map(Math.abs).reduce((a, b) => Math.abs(b - 1) > Math.abs(a - 1) ? b : a, 1)
  const where = (n: any) => [n.goal.x, n.goal.y, n.goal.z, ...n.turn, n.big].map(x => +(+x).toFixed(4))
  const settle = () => { if (!start) return; const list = start.list.map((x: any) => x.n); start = null; if (place.what !== 'focus') { for (const n of list) n.home = n.goal.clone(); o.moved(list.map((n: any) => ({ id: n.id, own: n.own, at: where(n) }))) } aim() }
  gizmo.addEventListener('dragging-changed', (e: any) => { busy = e.value; e.value ? grab() : settle() }); gizmo.addEventListener('objectChange', drag)

  // --- the mouse
  const ray = new THREE.Raycaster(), P = new THREE.Vector2(); let press: any = null, mx = 0, my = 0
  const point = (e: any) => { const b = host.getBoundingClientRect(); mx = walking ? b.width / 2 : e.clientX - b.left; my = walking ? b.height / 2 : e.clientY - b.top; P.set(mx / b.width * 2 - 1, 1 - my / b.height * 2); ray.setFromCamera(P, camera) }
  function under() {       // what is solid comes first, then the orb whose middle is nearest
    const solid = nodes.filter(n => n.card && n.open > .5).map(n => n.card.hole), shapes = nodes.filter(n => n.model).map(n => n.model), hit = ray.intersectObjects([...solid, ...shapes], true)[0]; let g: any = hit?.object; while (g && !g.userData.id) g = g.parent
    let best = '', far = 1e9; const W = host.clientWidth, H = host.clientHeight
    for (const n of nodes) { if (!shown(n) || n.born < .2 || n.open > .5) continue; A.copy(n.pos).project(camera); if (A.z > 1) continue; const d = camera.position.distanceTo(n.pos), x = (A.x + 1) / 2 * W, y = (1 - A.y) / 2 * H, l = Math.hypot(x - mx, y - my), r = Math.max(13, Math.min(160, n.mass * n.big * H / d * 1.05)); if (l < r && l + d * .3 < far && (!hit || hit.distance > d)) { far = l + d * .3; best = n.id } }
    return { id: best || g?.userData.id || '', card: !best && !!g && !!by.get(g.userData.id)?.card }
  }
  const onGizmo = () => { if (!mode || !chosen.length || !gizmo.object) return false; A.copy(pivot.position).project(camera); return Math.hypot((A.x + 1) / 2 * host.clientWidth - mx, (1 - A.y) / 2 * host.clientHeight - my) < 130 }
  const round_ = (dx: number, dy: number, mid: any) => { const r = camera.position.clone().sub(mid), s = new THREE.Spherical().setFromVector3(r); s.theta -= dx * .0055; s.phi = Math.max(.12, Math.min(3.02, s.phi - dy * .0055)); camera.position.copy(mid).add(new V().setFromSpherical(s)); camera.lookAt(mid); straight(); trip = null }
  function move(e: PointerEvent) {
    if (walking) { trip = null; turn.toYaw -= e.movementX * .0022; turn.toPitch = Math.max(-1.45, Math.min(1.45, turn.toPitch - e.movementY * .0022)) }
    point(e)
    if (press?.what === 'look' || press?.what === 'orbit' || press?.what === 'slide') {
      const dx = e.clientX - press.x, dy = e.clientY - press.y; if (Math.abs(dx) + Math.abs(dy) > 3) press.moved = true; if (!press.moved) return; press.x = e.clientX; press.y = e.clientY; trip = null
      if (press.what === 'look') { turn.toYaw += dx * .0034; turn.toPitch = Math.max(-1.45, Math.min(1.45, turn.toPitch + dy * .0034)) } else if (press.what === 'orbit') round_(dx, dy, press.mid)
      else { const k = Math.max(2, camera.position.distanceTo(center())) / host.clientHeight * 1.1; camera.getWorldDirection(D); A.crossVectors(D, UP).normalize(); B.crossVectors(A, D); camera.position.addScaledVector(A, -dx * k).addScaledVector(B, dy * k); mid_.addScaledVector(A, -dx * k).addScaledVector(B, dy * k) } return
    }
    if (press?.what === 'pull') {
      if (!press.moved && Math.hypot(e.clientX - press.x, e.clientY - press.y) < 5) return
      if (!press.moved) { press.moved = true; grab() } pullTo(e.ctrlKey && place.what === 'build'); return
    }
    if (busy) return
    const u = under(), card = u.card && !onGizmo() && !walking && !joining; canvas.style.pointerEvents = card ? 'none' : 'auto'; if (u.id !== over) { over = u.id; host.style.cursor = over ? 'pointer' : ''; if (over) o.sound?.('touch', by.get(over).pos) }
  }
  const pullTo = (snap = false) => { if (!ray.ray.intersectPlane(press.plane, A)) return; const d = A.clone().sub(press.at).add(press.depth); for (const { n, m } of start.list) { B.setFromMatrixPosition(m).add(d); if (snap) B.set(Math.round(B.x * 2) / 2, Math.round(B.y * 2) / 2, Math.round(B.z * 2) / 2); n.goal.copy(B); if (o.calm) n.pos.copy(B) } }
  function pressed(e: PointerEvent) {
    if ((e.target as HTMLElement).closest('[data-aside]')) return
    point(e); const on = e.target as HTMLElement, grip = on.closest?.('[data-grip]') as HTMLElement, inside = on.closest?.('.g-card') as HTMLElement
    if (gizmo.axis && mode && !inside) return
    if (!inside) (document.activeElement as HTMLElement)?.blur?.()
    const id = inside?.dataset.id ?? under().id, used = on.closest?.('button,input,textarea,select,a,iframe,audio,.g-board')
    if (joining) { e.preventDefault(); if (id && id !== joining) o.connect(joining, id); join(''); return }
    if (inside && used) { if (!chosen.includes(id)) o.picked(id, e.ctrlKey, e.altKey); return }
    const mid = (by.get(chosen[0])?.pos ?? mid_).clone()
    if (e.button === 1) { e.preventDefault(); press = { what: 'slide', x: e.clientX, y: e.clientY }; return }
    if (e.button === 2) { press = { what: orbit ? 'look' : 'orbit', x: e.clientX, y: e.clientY, mid }; return }
    if (e.button !== 0) return
    if (id) { const held = chosen.includes(id); press = { what: 'pull', id, x: e.clientX, y: e.clientY, held, more: e.ctrlKey, single: e.altKey, depth: new V() }; if (!held) o.picked(id, e.ctrlKey, e.altKey); const n = by.get(id); camera.getWorldDirection(D); press.plane = new THREE.Plane().setFromNormalAndCoplanarPoint(D.clone().negate(), n.pos); press.at = ray.ray.intersectPlane(press.plane, new V()) ?? n.pos.clone() }
    else press = { what: orbit ? 'orbit' : 'look', x: e.clientX, y: e.clientY, mid }
  }
  function released() {
    const p = press; press = null; if (!p) return
    if (p.what === 'pull' && p.moved) settle(); else if (p.what === 'pull' && p.held && p.more) o.picked(p.id, true, p.single); else if (p.what !== 'pull' && !p.moved) o.picked('')
  }
  const wheel = (e: WheelEvent) => {
    const box = (e.target as HTMLElement).closest?.('.g-card,[data-aside]') as HTMLElement; if (box) { let x = e.target as HTMLElement; while (x && x !== box.parentElement) { if (x.scrollHeight > x.clientHeight + 2 && /auto|scroll/.test(getComputedStyle(x).overflowY)) return; x = x.parentElement! } if (box.dataset.aside !== undefined) return } e.preventDefault(); point(e)
    if (press?.what === 'pull') { if (!press.moved) { press.moved = true; grab() } press.depth.addScaledVector(ray.ray.direction, -e.deltaY * .01); pullTo(); return }        // while something is held, the wheel moves it nearer or further
    trip = null; const d = Math.max(2.5, Math.min(40, pace)); if (orbit) { const m = center(), r = camera.position.distanceTo(m); push.add(A.copy(m).sub(camera.position).normalize().multiplyScalar(Math.max(-e.deltaY, -60) * .0022 * r * (r < 2.5 && e.deltaY < 0 ? 0 : 1))) } else push.addScaledVector(ray.ray.direction, -e.deltaY * .0042 * d)        // towards what the mouse points at
  }
  const twice = (e: MouseEvent) => { const on = e.target as HTMLElement; if (on.closest?.('[data-aside]') || on.closest?.('.g-card') && !on.closest('[data-grip]')) return; point(e); const id = (on.closest?.('.g-card') as HTMLElement)?.dataset.id ?? under().id; id ? o.enter?.(id) : o.make?.(ray.ray.at(8, new V()).toArray()) }, menu = (e: Event) => e.preventDefault()
  const locked = () => { walking = document.pointerLockElement === canvas; if (!walking) keys.clear(); o.walking?.(walking); host.classList.toggle('walking', walking) }
  host.addEventListener('pointermove', move); host.addEventListener('pointerdown', pressed); addEventListener('pointerup', released); host.addEventListener('wheel', wheel, { passive: false }); host.addEventListener('dblclick', twice); host.addEventListener('contextmenu', menu); addEventListener('keydown', down); addEventListener('keyup', up); addEventListener('blur', blur); document.addEventListener('pointerlockchange', locked)
  function join(id: string) { joining = id; line.visible = false; canvas.style.pointerEvents = 'auto'; host.classList.toggle('joining', !!id); o.joining?.(id) }

  // --- names beside the orbs
  const pool: HTMLElement[] = []
  function label() {
    const W = host.clientWidth, H = host.clientHeight, list: any[] = [], tan = Math.tan(camera.fov * Math.PI / 360)
    for (const n of nodes) { if (!shown(n) || n.born < .5 || n.open > .55 && !n.hold) continue; A.copy(n.pos).project(camera); if (A.z > 1 || Math.abs(A.x) > 1.05 || Math.abs(A.y) > 1.05) continue; const d = camera.position.distanceTo(n.pos), lit = chosen.includes(n.id) || over === n.id, reach = n.kind === 'project' ? 170 : n.own ? 95 : 36; if (d > reach && !lit && !n.found) continue; list.push({ n, x: (A.x + 1) / 2 * W, y: (1 - A.y) / 2 * H + (n.hold && n.open ? 1.5 * n.scale : n.mass * n.big) * H / d / tan / 2 + 7, d, lit, k: lit ? -1 : d * (n.kind === 'project' ? .35 : n.own ? .5 : 1), a: lit ? 1 : Math.min(1, (reach - d) / reach * 2.2) * Math.min(1, n.dim * 1.4) }) }
    const front_ = nodes.filter(n => (n.card || n.model) && n.open > .4).map(n => { A.copy(n.pos).project(camera); const d = camera.position.distanceTo(n.pos), k = H / (2 * tan) / d * UNIT * n.scale; return { d, x: (A.x + 1) / 2 * W, y: (1 - A.y) / 2 * H, id: n.id, w: n.card ? n.card.w * k / 2 + 30 : k / UNIT * 1.5 + 20, h: n.card ? n.card.h * k / 2 + 6 : k / UNIT * 1.5, z: A.z } }).filter(c => c.z < 1)
    list.sort((a, b) => a.k - b.k); const taken: number[][] = []; let i = 0
    for (const l of list) { if (i >= 44) break; if (front_.some(c => c.id !== l.n.id && c.d < l.d - .5 && Math.abs(c.x - l.x) < c.w && Math.abs(c.y - l.y - 8) < c.h)) continue; const w = Math.min(210, l.n.title.length * 7) / 2 + 5, box = [l.x - w, l.y, l.x + w, l.y + 18]; if (!l.lit && taken.some(t => box[0] < t[2] && box[2] > t[0] && box[1] < t[3] && box[3] > t[1])) continue; taken.push(box); const el = pool[i] ?? (pool[i] = names.appendChild(document.createElement('span'))); if (el.dataset.t !== l.n.title) { el.textContent = l.n.title.length > 30 ? l.n.title.slice(0, 29) + '…' : l.n.title; el.dataset.t = l.n.title } el.style.transform = `translate(${l.x.toFixed(1)}px,${l.y.toFixed(1)}px) translateX(-50%)`; el.style.opacity = l.a.toFixed(2); el.className = l.lit ? 'on' : l.n.kind === 'project' || l.n.kind === 'goal' ? 'big' : ''; i++ }
    for (; i < pool.length; i++) pool[i].style.opacity = '0'
  }

  const fit = () => { const w = host.clientWidth, h = host.clientHeight; if (!w || !h) return; renderer.setSize(w, h, false); css.setSize(w, h); camera.aspect = w / h; camera.updateProjectionMatrix(); high.value = h * renderer.getPixelRatio() * .9 }, watch = new ResizeObserver(fit); watch.observe(host); fit()
  let last = performance.now(), told = 0, frames = 0, slow = 0
  camera.position.set(0, 70, 150); camera.lookAt(0, -9, 0); straight()
  function frame(now: number) {
    if (!alive) return
    requestAnimationFrame(frame); const dt = Math.min(.05, (now - last) / 1000); last = now; if (document.hidden) return
    clock.value += o.calm ? 0 : dt; const want = place.what === 'galaxy' ? 1 : place.what === 'focus' ? .22 : 0; mood.show += (want - mood.show) * Math.min(1, dt * 1.6); const u = heart.userData; u.dust.material.uniforms.show.value = mood.show; u.sunny.material.uniforms.show.value = mood.show; u.strands.material.opacity = mood.show; heart.visible = mood.show > .01; if (!o.calm) heart.rotation.y += dt * .0035; scene.backgroundIntensity = .55 + .45 * Math.max(mood.show, .2); const f = floor.material.uniforms.show; f.value += ((place.what === 'build' ? 1 : 0) - f.value) * Math.min(1, dt * 3); floor.visible = f.value > .01
    walk(dt)
    for (const n of nodes) { n.born += dt; const held = start && start.list.some((x: any) => x.n === n); if (busy && held) continue; const m = o.calm ? 1 : 1 - Math.exp(-dt * (held ? 16 : 4.5)); n.pos.lerp(n.goal, m); if (n.own) { n.rot.set(n.rot.x + (n.turn[0] - n.rot.x) * m, n.rot.y + (n.turn[1] - n.rot.y) * m, n.rot.z + (n.turn[2] - n.rot.z) * m); n.scale += (n.big - n.scale) * m } }
    unfolding(dt, now); camera.updateMatrixWorld(); paint(dt); glitter(dt)
    if (joining && by.get(joining)) { const a = line.geometry.attributes.position, n = by.get(joining), to = over && over !== joining ? by.get(over).pos : ray.ray.at(camera.position.distanceTo(n.pos), B); a.setXYZ(0, n.pos.x, n.pos.y, n.pos.z); a.setXYZ(1, to.x, to.y, to.z); a.needsUpdate = true; line.visible = true }
    renderer.render(scene, camera); css.render(cards, camera); if (frames++ % 2 === 0) label(); if (frames % 6 === 0) o.map?.(nodes, camera.position, turn.yaw, shown)
    // A weaker graphics card gets fewer points for the picture and not fewer pictures a second.
    slow = slow * .96 + dt * .04; if (frames > 120 && slow > .024 && renderer.getPixelRatio() > .8) { renderer.setPixelRatio(renderer.getPixelRatio() * .82); fit(); frames = 0 }
    if (now - told > 1500) { told = now; o.stand?.(free()) } o.ear?.(camera)
  }
  build(); requestAnimationFrame(frame)
  return {
    set(list: any[], edges: any[]) { set(list, edges); for (const n of nodes) n.fits = filter(n) }, go, select(ids: string[]) { chosen = ids.filter(i => by.has(i)); aim() }, mode(m: string) { mode = mode === m ? '' : m; aim(); return mode }, join, front: (far?: number) => front(far).toArray(), free, facing, dress,
    filter(fits: (n: any) => boolean, found = false) { filter = fits; for (const n of nodes) { n.fits = fits(n); n.found = found && n.fits } }, move(way: string) { orbit = way === 'orbit' }, enter, where: () => place, get walking() { return walking }, moving,
    home() { mid_.set(0, -6, 0); fly(new V(0, 9, 34), new V(0, -3, 0)) }, arrive() { fly(new V(0, 9, 34), new V(0, -3, 0), undefined, o.calm ? .1 : 3.2) }, walk() { if (walking) document.exitPointerLock(); else canvas.requestPointerLock() }, to(x: number, z: number) { const y = Math.max(4, camera.position.y * .5); fly(new V(x, y, z).addScaledVector(camera.getWorldDirection(D).setY(0).normalize(), -12), new V(x, 0, z)) },
    at: (id: string) => { const n = by.get(id); return n ? where(n) : null }, span: (id: string) => { const n = by.get(id); return n ? n.hold ? [3.2 * n.big, 3.2 * n.big] : [(n.card?.w ?? 330 * FINE) * UNIT * n.big, (n.card?.h ?? 200 * FINE) * UNIT * n.big] : [1, 1] }, pulse: (id: string) => { const n = by.get(id); n && wave(n.pos, n.hex, 6) },
    /** One step as they see it from where they stand. */
    step(id: string, way: string) { const n = by.get(id); if (!n) return null; camera.getWorldDirection(D); D.y = 0; D.normalize(); A.crossVectors(D, UP); const s = 2.2 * Math.max(1, n.big), d = ({ nearer: D.clone().multiplyScalar(-s), further: D.clone().multiplyScalar(s), left: A.clone().multiplyScalar(-s), right: A.clone().multiplyScalar(s), up: new V(0, s, 0), down: new V(0, -s, 0) } as any)[way]; n.goal.add(d); n.home = n.goal.clone(); return where(n) },
    state: () => ({ place, at: camera.position.toArray(), models: nodes.filter(n => n.model && !n.model.userData.waiting).map(n => n.title), calls: renderer.info.render.calls, triangles: renderer.info.render.triangles }),
    stop() {
      alive = false; if (walking) document.exitPointerLock(); nodes.forEach(fold); watch.disconnect(); host.removeEventListener('pointermove', move); host.removeEventListener('pointerdown', pressed); removeEventListener('pointerup', released); host.removeEventListener('wheel', wheel); host.removeEventListener('dblclick', twice); host.removeEventListener('contextmenu', menu); removeEventListener('keydown', down); removeEventListener('keyup', up); removeEventListener('blur', blur); document.removeEventListener('pointerlockchange', locked)
      gizmo.detach(); gizmo.dispose(); scene.traverse((x: any) => { x.geometry?.dispose?.(); if (x.material && !Array.isArray(x.material)) x.material.dispose() }); Object.values(SHAPES).forEach((g: any) => g.dispose()); made.dispose(); env.dispose(); renderer.dispose(); renderer.forceContextLoss(); host.replaceChildren()
    },
  }
}
