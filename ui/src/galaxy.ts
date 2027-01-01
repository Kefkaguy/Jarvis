// The galaxy itself: a space to walk through. Every idea, goal and memory is a star. Come near to one of their own things and it unfolds into what it really is, a list, a picture, a model, a board to draw on.
// @ts-nocheck three comes without types here, like in scene.ts
import * as THREE from 'three'
import { TransformControls } from 'three/examples/jsm/controls/TransformControls.js'
import { CSS3DObject, CSS3DRenderer } from 'three/examples/jsm/renderers/CSS3DRenderer.js'
import { thingOf } from './scene'

const V = THREE.Vector3, UP = new V(0, 1, 0), UNIT = .0115        // one pixel of a card in the space
const NOISE = `float h(vec3 p){p=fract(p*.3183+.1);p*=17.;return fract(p.x*p.y*p.z*(p.x+p.y+p.z));}
float n(vec3 x){vec3 i=floor(x),f=fract(x);f=f*f*(3.-2.*f);return mix(mix(mix(h(i),h(i+vec3(1,0,0)),f.x),mix(h(i+vec3(0,1,0)),h(i+vec3(1,1,0)),f.x),f.y),mix(mix(h(i+vec3(0,0,1)),h(i+vec3(1,0,1)),f.x),mix(h(i+vec3(0,1,1)),h(i+vec3(1,1,1)),f.x),f.y),f.z);}
float fbm(vec3 p){float a=.5,s=0.;for(int i=0;i<6;i++){s+=a*n(p);p=p*2.03+7.1;a*=.5;}return s;}`
const hash = (s: string) => { let h = 2166136261; for (let i = 0; i < s.length; i++) h = Math.imul(h ^ s.charCodeAt(i), 16777619); return (h >>> 0) / 4294967296 }
const ease = (t: number) => t < .5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2

/** The sky is painted once into a cube and costs nothing afterwards. */
function sky(renderer: any, ion: any) {
  const scene = new THREE.Scene(), target = new THREE.WebGLCubeRenderTarget(1024, { type: THREE.HalfFloatType }), mat = new THREE.ShaderMaterial({
    side: THREE.BackSide, depthWrite: false, uniforms: { ion: { value: ion } }, vertexShader: 'varying vec3 d;void main(){d=position;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',
    fragmentShader: `varying vec3 d;uniform vec3 ion;${NOISE}
void main(){vec3 p=normalize(d);float band=exp(-pow(p.y*2.6+.25*sin(p.x*3.)+.18*sin(p.z*4.),2.)*1.6),w=fbm(p*2.2+fbm(p*1.7)*1.6),c=pow(smoothstep(.3,.92,fbm(p*3.1+4.+w)),1.5)*.95;
vec3 warm=vec3(.95,.5,.32),deep=vec3(.2,.16,.5),col=vec3(.006,.008,.014);col+=band*(mix(deep,ion*.75,smoothstep(.35,.7,w))*c*.8+warm*pow(c,2.4)*.55);col*=1.-.55*smoothstep(.5,.72,fbm(p*5.+9.))*band;
float s=0.;for(int i=0;i<3;i++){float k=90.+70.*float(i);vec3 q=p*k,g=floor(q);float r=h(g);if(r>.985){float l=length(fract(q)-.5);s+=smoothstep(.34,.0,l)*(.25+.75*h(g+3.))*(.35+.65*band);}}
col+=s*vec3(.82,.9,1.)*.8;col=pow(max(col,0.),vec3(2.05))*1.35+(h(p*913.)-.5)*.0011;gl_FragColor=vec4(max(col,0.),1.);}` })
  const ball = new THREE.Mesh(new THREE.SphereGeometry(10, 48, 32), mat), eye = new THREE.CubeCamera(.1, 50, target)
  scene.add(ball); eye.update(renderer, scene); mat.dispose(); ball.geometry.dispose()
  return target
}
const STAR = {
  vertexShader: `attribute float size,seed,glow,part;attribute vec3 tint;varying vec3 c;varying float g,s,pa,far;uniform float time,high;
void main(){vec4 m=modelViewMatrix*vec4(position,1.);float d=max(.1,-m.z);c=tint;s=seed;pa=part;far=clamp((d-140.)/160.,0.,1.);g=glow*(.9+.1*sin(time*(1.+seed)+seed*40.));gl_Position=projectionMatrix*m;gl_PointSize=clamp(size*high/d,3.,420.);}`,
  fragmentShader: `varying vec3 c;varying float g,s,pa,far;uniform float time;
void main(){vec2 p=gl_PointCoord*2.-1.;float r=length(p);if(r>1.)discard;float core=smoothstep(.15,.05,r),halo=pow(max(0.,1.-r),3.1),a=atan(p.y,p.x),ray=pow(max(0.,1.-abs(p.x*p.y)*46.),3.)*pow(max(0.,1.-r),2.2)*.55;
vec3 col=mix(c,vec3(1.),core*.82)*(core*1.15+halo*.62+ray*.5);if(pa>=0.){float q=fract(atan(p.x,p.y)/6.28319+1.),ring=smoothstep(.022,.006,abs(r-.3));col+=ring*(q<pa?c*1.25:vec3(.16));}
float al=clamp((core+halo*.7+ray*.5)*g+(pa>=0.?smoothstep(.022,.006,abs(r-.3))*.9*g:0.),0.,1.)*(1.-far*.7);gl_FragColor=vec4(col*g*(1.-far*.7),al);}`,
}
const LINE = {
  vertexShader: 'attribute float t,seed,lit;attribute vec4 tint;varying float u,s,l,f;varying vec4 c;void main(){u=t;s=seed;l=lit;c=tint;vec4 m=modelViewMatrix*vec4(position,1.);f=clamp(1.-(-m.z-30.)/150.,.12,1.);gl_Position=projectionMatrix*m;}',
  fragmentShader: 'varying float u,s,l,f;varying vec4 c;uniform float time;void main(){float p=fract(time*.16+s),d=abs(u-p);float w=smoothstep(.07,0.,min(d,1.-d)),e=.35+.65*sin(u*3.1416);float a=max(0.,.1+.3*l+w*(.3+.5*l))*e*f*c.a;gl_FragColor=vec4(mix(c.rgb,vec3(1.),w*.6)*a*1.4,a);}',
}

export function world(host: HTMLElement, o: any) {
  const canvas = document.createElement('canvas'), names = document.createElement('div'), css = new CSS3DRenderer(); css.domElement.className = 'g-cards'; canvas.className = 'g-sky'; names.className = 'g-names'
  host.append(css.domElement, canvas, names)
  const renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true, powerPreference: 'high-performance' }), scene = new THREE.Scene(), cards = new THREE.Scene(), camera = new THREE.PerspectiveCamera(58, 1, .05, 2400)
  renderer.setPixelRatio(Math.min(1.75, devicePixelRatio)); renderer.toneMapping = THREE.NoToneMapping; renderer.setClearColor(0, 0)
  const ion = new THREE.Color(o.ion), made = sky(renderer, ion); scene.background = made.texture
  scene.add(new THREE.HemisphereLight('#dfeaff', '#232733', 1.5)); const sun = new THREE.DirectionalLight('#fff', 2.3); sun.position.set(5, 9, 6); scene.add(sun)
  camera.rotation.order = 'YXZ'

  // Dust in the form of a spiral, so that there is a here and a there
  const dust = new THREE.BufferGeometry(), N = o.calm ? 5000 : 11000, dp = new Float32Array(N * 3), dc = new Float32Array(N * 3), ds = new Float32Array(N), warm = new THREE.Color('#ffd9b0'), cold = ion.clone().lerp(new THREE.Color('#fff'), .35)
  for (let i = 0; i < N; i++) { const r = 6 + 120 * Math.pow(Math.random(), 1.35), arm = i % 3 * 2.0944, a = arm + r * .052 + (Math.random() - .5) * (.5 + 9 / r), h = (Math.random() + Math.random() - 1) * (1.5 + 16 / (1 + r * .09)); dp.set([Math.cos(a) * r, h - 2, Math.sin(a) * r], i * 3); const c = warm.clone().lerp(cold, Math.min(1, r / 70)); dc.set([c.r, c.g, c.b], i * 3); ds[i] = .25 + Math.random() * .9 }
  dust.setAttribute('position', new THREE.BufferAttribute(dp, 3)); dust.setAttribute('tint', new THREE.BufferAttribute(dc, 3)); dust.setAttribute('size', new THREE.BufferAttribute(ds, 1))
  const dustMat = new THREE.ShaderMaterial({ transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, uniforms: { high: { value: 800 }, show: { value: 0 } }, vertexShader: 'attribute float size;attribute vec3 tint;varying vec3 c;varying float f;uniform float high;void main(){c=tint;vec4 m=modelViewMatrix*vec4(position,1.);float d=-m.z;f=smoothstep(.6,5.,d)*(1.-smoothstep(110.,240.,d));gl_Position=projectionMatrix*m;gl_PointSize=clamp(size*high*.14/max(.5,d),1.4,10.);}', fragmentShader: 'varying vec3 c;varying float f;uniform float show;void main(){float r=length(gl_PointCoord-.5)*2.;gl_FragColor=vec4(c*pow(max(0.,1.-r),1.7)*.85*f*show,0.);}' })
  const cloud = new THREE.Points(dust, dustMat); scene.add(cloud)

  // --- what stands there
  const clock = { value: 0 }, high = { value: 800 }, blend = { transparent: true, depthWrite: false, blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor, blendSrcAlpha: THREE.OneFactor, blendDstAlpha: THREE.OneMinusSrcAlphaFactor }
  const starMat = new THREE.ShaderMaterial({ ...STAR, ...blend, uniforms: { time: clock, high } }), lineMat = new THREE.ShaderMaterial({ ...LINE, ...blend, uniforms: { time: clock } })
  const stars = new THREE.Points(new THREE.BufferGeometry(), starMat), lines = new THREE.LineSegments(new THREE.BufferGeometry(), lineMat); stars.frustumCulled = lines.frustumCulled = false; stars.renderOrder = 3; lines.renderOrder = 2; scene.add(lines, stars)
  const hollow = new THREE.MeshBasicMaterial({ color: 0, opacity: 0, transparent: true, blending: THREE.NoBlending, side: THREE.DoubleSide })      // lets the card behind the canvas be seen, and only where nothing stands before it
  let nodes: any[] = [], links: any[] = [], by = new Map<string, any>(), chosen: string[] = [], over = '', dirty = true, alive = true, first = true, mode = '', joining = '', filter = (_: any) => true
  const line = new THREE.Line(new THREE.BufferGeometry().setFromPoints([new V(), new V()]), new THREE.LineBasicMaterial({ color: ion, transparent: true, opacity: .8 })); line.visible = false; line.frustumCulled = false; scene.add(line)

  function spread(list: any[], edges: any[]) {       // memories have no place of their own, so they get one that stays the same every time
    const places = list.filter(n => n.kind === 'project'), spot = new Map<string, any>()
    places.forEach((p, i) => { const a = i * 2.39996 + .6, r = 30 + 9.5 * Math.sqrt(i) * 2; spot.set(p.id, new V(Math.cos(a) * r, (hash(p.id) - .5) * 12, Math.sin(a) * r)) })
    const home = new Map<string, string>(); for (const e of edges) { if (spot.has(e.b) && !spot.has(e.a)) home.set(e.a, e.b); if (spot.has(e.a) && !spot.has(e.b)) home.set(e.b, e.a) }
    const count = new Map<string, number>(), days = list.filter(n => n.kind === 'day').sort((a, b) => b.when - a.when), talks = list.filter(n => n.kind === 'talk')
    for (const n of list) {
      if (spot.has(n.id)) continue
      const at = home.get(n.id), h = hash(n.id), k = count.get(at ?? n.kind) ?? 0; count.set(at ?? n.kind, k + 1)
      if (at) { const r = 5 + 1.5 * Math.sqrt(k), a = k * 2.39996, y = 1 - 2 * ((k * .618) % 1); spot.set(n.id, spot.get(at).clone().add(new V(Math.cos(a) * Math.sqrt(1 - y * y) * r, y * r * .75, Math.sin(a) * Math.sqrt(1 - y * y) * r))) }
      else if (n.kind === 'day') { const i = days.indexOf(n), a = -1.2 + i * .105; spot.set(n.id, new V(Math.cos(a) * (78 + i * .25), 7 + Math.sin(i * .5) * 2, Math.sin(a) * (78 + i * .25))) }
      else if (n.kind === 'talk') { const i = talks.indexOf(n), a = i * 2.39996; spot.set(n.id, new V(Math.cos(a) * 98, (h - .5) * 46, Math.sin(a) * 98)) }
      else { const a = k * 2.39996 + 2, r = 13 + 3.1 * Math.sqrt(k); spot.set(n.id, new V(Math.cos(a) * r, (h - .5) * (9 + r * .12), Math.sin(a) * r)) }
    }
    return spot
  }
  const KEEP = { card: null, model: null }
  function set(list: any[], edges: any[]) {
    const old = by, spot = spread(list.filter(n => !n.own), edges); by = new Map(); let fresh = 0
    nodes = list.map(n => {
      const was = old.get(n.id), at = n.at?.length ? new V(n.at[0], n.at[1], n.at[2]) : spot.get(n.id) ?? was?.pos.clone() ?? new V(Math.cos(fresh * 1.1) * 9, 1 + (fresh++ % 3), Math.sin(fresh * 1.1) * 9)
      const r = was ?? { pos: first ? at.clone() : at.clone(), rot: new THREE.Euler(), scale: 1, open: 0, born: first ? -hash(n.id) * 1.2 : 0, ...KEEP }
      const look = JSON.stringify([n.title, n.body, n.colour, n.data, n.kind]); if (was && was.look !== look && was.card) o.redraw(n)
      Object.assign(r, n, { look, goal: at, colour3: new THREE.Color(n.hex), turn: n.at?.length === 7 ? n.at.slice(3, 6) : [0, 0, 0], big: n.at?.length === 7 ? n.at[6] : 1, hold: n.own && n.kind === 'model' && n.data.model })
      if (!was && n.own && !n.at?.length) r.pos.copy(at)
      by.set(n.id, r); old.delete(n.id); return r
    })
    old.forEach(close)
    links = edges.filter(e => by.has(e.a) && by.has(e.b)).map(e => ({ ...e, seed: hash(e.a + e.b) })); first = false
    chosen = chosen.filter(i => by.has(i)); dirty = true; build(); aim()
  }
  function build() {
    const n = nodes.length, geo = new THREE.BufferGeometry(); for (const [k, w] of [['position', 3], ['tint', 3], ['size', 1], ['seed', 1], ['glow', 1], ['part', 1]] as any) geo.setAttribute(k, new THREE.BufferAttribute(new Float32Array(n * w), w)); stars.geometry.dispose(); stars.geometry = geo
    const S = 14, g2 = new THREE.BufferGeometry(); for (const [k, w] of [['position', 3], ['tint', 4], ['t', 1], ['seed', 1], ['lit', 1]] as any) g2.setAttribute(k, new THREE.BufferAttribute(new Float32Array(links.length * S * 2 * w), w)); lines.geometry.dispose(); lines.geometry = g2
  }
  const near = () => { const s = new Set(chosen); if (over) s.add(over); const out = new Set(s); for (const l of links) { if (s.has(l.a)) out.add(l.b); if (s.has(l.b)) out.add(l.a) } return out }
  const A = new V(), B = new V(), C = new V(), D = new V(), M = new V()
  function paint(now: number) {
    const g = stars.geometry.attributes, close_ = near(), some = chosen.length > 0 || !!over
    nodes.forEach((n, i) => {
      const age = Math.max(0, n.born), pop = Math.min(1, age / .9), on = n.fits !== false; g.position.setXYZ(i, n.pos.x, n.pos.y, n.pos.z); const c = n.colour3; g.tint.setXYZ(i, c.r, c.g, c.b)
      const lit = close_.has(n.id); g.size.setX(i, (n.own ? 3.4 : n.kind === 'project' ? 4 : 1.7) * Math.min(2.4, Math.max(.7, n.big)) * ease(pop) * (lit ? 1.25 : 1)); g.seed.setX(i, hash(n.id)); g.glow.setX(i, (on ? some && !lit ? .5 : 1 : .07) * pop * (1 - (n.hold ? .8 : 1) * n.open)); g.part.setX(i, n.kind === 'goal' && n.open < .4 ? (n.data?.progress ?? 0) / 100 : -1)
    })
    for (const k of ['position', 'tint', 'size', 'seed', 'glow', 'part']) g[k].needsUpdate = true
    const l = lines.geometry.attributes, S = 14; let v = 0
    for (const e of links) {
      const a = by.get(e.a), b = by.get(e.b), lit = chosen.includes(e.a) || chosen.includes(e.b) || over === e.a || over === e.b ? 1 : e.own ? .5 : -.24, far_ = a.pos.distanceTo(b.pos), shy = (e.own || lit === 1 ? 1 : Math.max(.12, 1 - far_ / 46)) * (a.fits === false || b.fits === false ? 0 : Math.min(1, Math.max(0, Math.min(a.born, b.born))))
      M.copy(a.pos).add(b.pos).multiplyScalar(.5); const d = a.pos.distanceTo(b.pos); M.y += d * .1 * (e.seed - .3); M.x += d * .06 * (e.seed - .5)
      for (let i = 0; i < S; i++) for (const t of [i / S, (i + 1) / S]) { const u = 1 - t; l.position.setXYZ(v, u * u * a.pos.x + 2 * u * t * M.x + t * t * b.pos.x, u * u * a.pos.y + 2 * u * t * M.y + t * t * b.pos.y, u * u * a.pos.z + 2 * u * t * M.z + t * t * b.pos.z); l.tint.setXYZW(v, a.colour3.r * u + b.colour3.r * t, a.colour3.g * u + b.colour3.g * t, a.colour3.b * u + b.colour3.b * t, shy); l.t.setX(v, t); l.seed.setX(v, e.seed); l.lit.setX(v, lit); v++ }
    }
    for (const k of ['position', 'tint', 't', 'seed', 'lit']) l[k].needsUpdate = true
  }

  // --- things that unfold
  const WIDE: Record<string, number> = { tasks: 340, timeline: 380, image: 460, document: 430, folder: 320, website: 360, video: 560, audio: 340, chart: 560, whiteboard: 620, code: 520, widget: 440, model: 440 }
  function unfold(n: any) {
    if (n.hold) { n.model = 'coming'; o.model(n.data.model).then(thingOf).then((t: any) => { if (!alive || by.get(n.id) !== n) return; t.userData.id = n.id; n.model = t; scene.add(t) }).catch(() => { n.model = 'gone' }); return }
    const box = document.createElement('div'); box.className = 'g-card k-' + n.kind; box.style.width = (WIDE[n.kind] ?? 330) + 'px'; box.dataset.id = n.id
    const obj = new CSS3DObject(box), hole = new THREE.Mesh(new THREE.BufferGeometry(), hollow); hole.renderOrder = 1; hole.userData.id = n.id; cards.add(obj); scene.add(hole); n.card = { box, obj, hole, w: 0, h: 0 }
    const size = () => { const w = box.offsetWidth, h = box.offsetHeight; if (!w || w === n.card?.w && h === n.card?.h || !n.card) return; n.card.w = w; n.card.h = h; const r = 18 * UNIT, x = w * UNIT / 2, y = h * UNIT / 2, s = new THREE.Shape(); s.moveTo(-x + r, -y); s.lineTo(x - r, -y); s.quadraticCurveTo(x, -y, x, -y + r); s.lineTo(x, y - r); s.quadraticCurveTo(x, y, x - r, y); s.lineTo(-x + r, y); s.quadraticCurveTo(-x, y, -x, y - r); s.lineTo(-x, -y + r); s.quadraticCurveTo(-x, -y, -x + r, -y); hole.geometry.dispose(); hole.geometry = new THREE.ShapeGeometry(s, 6) }
    n.card.eye = new ResizeObserver(size); n.card.eye.observe(box); o.card(n, box); size()
  }
  function fold(n: any) {
    if (n.card) { n.card.eye.disconnect(); o.uncard(n.card.box); cards.remove(n.card.obj); n.card.box.remove(); scene.remove(n.card.hole); n.card.hole.geometry.dispose(); n.card = null }
    if (n.model && n.model !== 'coming') { if (n.model !== 'gone') { scene.remove(n.model); n.model.traverse((x: any) => { x.geometry?.dispose(); (Array.isArray(x.material) ? x.material : x.material ? [x.material] : []).forEach((m: any) => { m.map?.dispose(); m.dispose() }) }) } n.model = null }
  }
  const close = (n: any) => { fold(n) }
  /** Only what is near is there as itself, and never more than a handful, so that a thousand things cost no more than twenty. */
  let asked = 0
  function unfolding(dt: number, now: number) {
    if (now - asked > 180) {
      asked = now; camera.getWorldDirection(D)
      const list = nodes.filter(n => n.own && n.fits !== false).map(n => ({ n, d: n.pos.distanceTo(camera.position) / Math.max(.6, n.big) * (A.copy(n.pos).sub(camera.position).dot(D) < -2 ? 3 : 1) * (chosen.includes(n.id) ? .5 : 1) })).sort((a, b) => a.d - b.d)
      list.forEach((x, i) => { x.n.want = i < 16 && x.d < (x.n.want ? 27 : 23) })
    }
    for (const n of nodes) {
      if (!n.own) continue
      const want = n.want && n.fits !== false ? 1 : 0; if (want && !n.card && !n.model) unfold(n)
      if (n.open !== want) n.open = o.calm ? want : want ? Math.min(1, n.open + dt * 2.4) : Math.max(0, n.open - dt * 3.4)
      if (!n.open && !want && (n.card || n.model)) { fold(n); continue }
      const s = (1 - (1 - n.open) ** 3) * (n.open < 1 && want ? 1 + .14 * Math.sin(n.open * Math.PI) : 1)
      if (n.card) { const k = Math.max(.0001, s * n.scale) * UNIT; for (const x of [n.card.obj, n.card.hole]) { x.position.copy(n.pos); x.rotation.copy(n.rot) } n.card.obj.scale.setScalar(k); n.card.hole.scale.setScalar(Math.max(.0001, s * n.scale)); n.card.obj.visible = n.card.hole.visible = n.open > .01; n.card.box.classList.toggle('on', chosen.includes(n.id)) }
      if (n.model?.isObject3D) { n.model.position.copy(n.pos); n.model.position.y += (o.calm ? 0 : Math.sin(now * .0009 + hash(n.id) * 9) * .06) - .5 * n.scale * 3; n.model.rotation.copy(n.rot); n.model.scale.setScalar(Math.max(.0001, s * n.scale * 3)) }
    }
  }

  // --- walking
  const keys = new Set<string>(), speed = new V(), turn = { yaw: 0, pitch: 0, toYaw: 0, toPitch: 0 }; let trip: any = null, push = 0, walking = false, quick = 1
  const typing = () => !!(document.activeElement as HTMLElement)?.closest?.('input,textarea,select,[contenteditable=true]')
  const down = (e: KeyboardEvent) => { if (typing() || e.ctrlKey || e.metaKey || e.altKey || e.shiftKey && e.code === 'KeyA') return; if (/^(Key[WASDEQ]|Arrow\w+|Space)$/.test(e.code)) { keys.add(e.code); trip = null; if (e.code !== 'Space') e.preventDefault(); else if (!(e.target as HTMLElement).closest?.('button')) e.preventDefault() } }
  const up = (e: KeyboardEvent) => { keys.delete(e.code) }, blur = () => keys.clear()
  function walk(dt: number) {
    const k = (...c: string[]) => c.some(x => keys.has(x)) ? 1 : 0, f = k('KeyW', 'ArrowUp') - k('KeyS', 'ArrowDown'), s = k('KeyD', 'ArrowRight') - k('KeyA', 'ArrowLeft'), h = k('KeyE') - k('KeyQ'); quick += ((keys.has('Space') ? 3.2 : 1) - quick) * Math.min(1, dt * 5)
    camera.getWorldDirection(D); A.crossVectors(D, UP).normalize(); B.set(0, 0, 0).addScaledVector(D, f).addScaledVector(A, s).addScaledVector(UP, h); if (B.lengthSq()) B.normalize().multiplyScalar(11 * quick)
    speed.lerp(B, 1 - Math.exp(-dt * (B.lengthSq() ? 4.2 : 3.2))); if (speed.lengthSq() < 1e-5) speed.set(0, 0, 0)
    if (Math.abs(push) > .01) { camera.position.addScaledVector(D, push * Math.min(1, dt * 7)); push *= Math.exp(-dt * 7) }
    camera.position.addScaledVector(speed, dt); if (camera.position.length() > 260) camera.position.setLength(260)
    if (trip) {
      trip.t = Math.min(1, trip.t + dt / trip.long); const t = ease(trip.t); camera.position.lerpVectors(trip.from, trip.to, t); camera.position.y += Math.sin(t * Math.PI) * trip.arc; camera.quaternion.slerpQuaternions(trip.q0, trip.q1, ease(Math.min(1, trip.t * 1.15)))
      const e = new THREE.Euler().setFromQuaternion(camera.quaternion, 'YXZ'); turn.yaw = turn.toYaw = e.y; turn.pitch = turn.toPitch = e.x; if (trip.t >= 1) { trip.done?.(); trip = null }
    } else { const m = o.calm ? 1 : 1 - Math.exp(-dt * 16); turn.yaw += (turn.toYaw - turn.yaw) * m; turn.pitch += (turn.toPitch - turn.pitch) * m; camera.rotation.set(turn.pitch, turn.yaw, 0) }
  }
  const look = (from: any, to: any) => new THREE.Quaternion().setFromRotationMatrix(new THREE.Matrix4().lookAt(from, to, UP))
  function fly(to: any, at: any, done?: () => void, long?: number) { const d = camera.position.distanceTo(to); keys.clear(); speed.set(0, 0, 0); trip = { from: camera.position.clone(), to: to.clone(), q0: camera.quaternion.clone(), q1: look(to, at), t: o.calm ? .999 : 0, long: long ?? Math.min(2.6, .9 + d * .018), arc: Math.min(6, d * .05), done } }
  /** In front of a thing, a little beside the middle, so that the conversation at the side does not hide it. */
  function go(ids: string[]) {
    const list = ids.map(i => by.get(i)).filter(Boolean); if (!list.length) return
    const mid = list.reduce((s, n) => s.add(n.goal), new V()).divideScalar(list.length), own = list.every(n => n.own)
    const back = list.length === 1 && own ? new V(0, 0, 1).applyEuler(new THREE.Euler(...list[0].turn)) : A.copy(camera.position).sub(mid).setY(0).lengthSq() < .01 ? new V(0, 0, 1) : A.copy(camera.position).sub(mid).setY(0).normalize().clone(); back.y += .07; back.normalize()
    // So far away that all of it has room between the two sides, and in the middle of that room
    const right = new V().crossVectors(UP, back).normalize(), W = host.clientWidth, H = host.clientHeight, [l, r] = o.sides?.() ?? [0, 0], tan = Math.tan(camera.fov * Math.PI / 360); let w = 1.4, h = 1.2
    for (const n of list) { const x = Math.abs(A.copy(n.goal).sub(mid).dot(right)), y = Math.abs(n.goal.y - mid.y), size = n.own ? n.hold ? [1.9, 1.9] : [(n.card?.w ?? WIDE[n.kind] ?? 330) * UNIT / 2, (n.card?.h ?? 260) * UNIT / 2] : [1.2, 1]; w = Math.max(w, x + size[0] * n.big); h = Math.max(h, y + size[1] * n.big) }
    const d = Math.min(150, Math.max(3.4, w * 1.16 / (tan * (W - l - r) / H), h * 1.5 / tan)), to = mid.clone().addScaledVector(back, d), side = right.multiplyScalar((r - l) / H * tan * d); fly(to.add(side), mid.clone().add(side))
  }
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

  // --- pulling, turning, sizing
  const pivot = new THREE.Object3D(), gizmo = new TransformControls(camera, canvas); scene.add(pivot); const helper = gizmo.getHelper ? gizmo.getHelper() : gizmo; helper.renderOrder = 9; scene.add(helper); gizmo.setSize(.85); let start: any = null, busy = false
  function aim() { gizmo.detach(); if (!mode || !chosen.length) return; const list = chosen.map(i => by.get(i)).filter(n => n && (n.own || mode === 'translate')); if (!list.length) return; pivot.position.copy(list.reduce((s, n) => s.add(n.pos), new V()).divideScalar(list.length)); pivot.rotation.set(0, 0, 0); if (list.length === 1) pivot.rotation.copy(list[0].rot); pivot.scale.setScalar(1); gizmo.setMode(mode); gizmo.setSpace(list.length === 1 && mode !== 'translate' ? 'local' : 'world'); gizmo.attach(pivot) }
  const grab = () => { pivot.updateMatrixWorld(); start = { inv: pivot.matrixWorld.clone().invert(), list: chosen.map(i => by.get(i)).filter(Boolean).map(n => ({ n, m: new THREE.Matrix4().compose(n.pos, new THREE.Quaternion().setFromEuler(n.rot), new V(n.scale, n.scale, n.scale)) })) } }
  function drag() { if (!start) return; pivot.updateMatrixWorld(); const m = pivot.matrixWorld.clone().multiply(start.inv), q = new THREE.Quaternion(), s = new V(); for (const { n, m: was } of start.list) { const t = m.clone().multiply(was); t.decompose(A, q, s); n.pos.copy(A); n.goal.copy(A); if (n.own) { n.rot.setFromQuaternion(q); n.turn = [n.rot.x, n.rot.y, n.rot.z]; n.scale = n.big = Math.max(.15, Math.min(40, Math.cbrt(Math.abs(s.x * s.y * s.z)))) } } }
  const where = (n: any) => [n.goal.x, n.goal.y, n.goal.z, ...n.turn, n.big].map(x => +(+x).toFixed(4))
  const settle = () => { if (!start) return; const list = start.list.map((x: any) => x.n); start = null; o.moved(list.map((n: any) => ({ id: n.id, own: n.own, at: where(n) }))); aim() }
  gizmo.addEventListener('dragging-changed', (e: any) => { busy = e.value; e.value ? grab() : settle() }); gizmo.addEventListener('objectChange', drag)

  // --- the mouse
  const ray = new THREE.Raycaster(), P = new THREE.Vector2(); let press: any = null, mx = 0, my = 0
  const point = (e: any) => { const b = host.getBoundingClientRect(); mx = walking ? b.width / 2 : e.clientX - b.left; my = walking ? b.height / 2 : e.clientY - b.top; P.set(mx / b.width * 2 - 1, 1 - my / b.height * 2); ray.setFromCamera(P, camera) }
  function under() {       // what is solid comes first, then the star whose light is nearest
    const solid = nodes.filter(n => n.card && n.open > .5).map(n => n.card.hole), shapes = nodes.filter(n => n.model?.isObject3D).map(n => n.model), hit = ray.intersectObjects([...solid, ...shapes], true)[0]; let g: any = hit?.object; while (g && !g.userData.id) g = g.parent
    let best = '', far = 1e9; const W = host.clientWidth, H = host.clientHeight
    for (const n of nodes) { if (n.fits === false || n.born < .2 || n.card && n.open > .5) continue; A.copy(n.pos).project(camera); if (A.z > 1) continue; const d = camera.position.distanceTo(n.pos), x = (A.x + 1) / 2 * W, y = (1 - A.y) / 2 * H, l = Math.hypot(x - mx, y - my), r = Math.max(11, Math.min(60, (n.own ? 2.5 : 1.5) * H / d * .18)); if (l < r && l + d * .3 < far && (!hit || hit.distance > d)) { far = l + d * .3; best = n.id } }
    return { id: best || g?.userData.id || '', card: !best && !!g && !!by.get(g.userData.id)?.card }
  }
  const onGizmo = () => { if (!mode || !chosen.length || !gizmo.object) return false; A.copy(pivot.position).project(camera); return Math.hypot((A.x + 1) / 2 * host.clientWidth - mx, (1 - A.y) / 2 * host.clientHeight - my) < 120 }
  function move(e: PointerEvent) {
    if (walking) { turn.toYaw -= e.movementX * .0021; turn.toPitch = Math.max(-1.45, Math.min(1.45, turn.toPitch - e.movementY * .0021)); trip = null }
    point(e)
    if (press?.what === 'look') { const dx = e.clientX - press.x, dy = e.clientY - press.y; if (Math.abs(dx) + Math.abs(dy) > 3) press.moved = true; if (press.moved) { trip = null; turn.toYaw += dx * .0031; turn.toPitch = Math.max(-1.45, Math.min(1.45, turn.toPitch + dy * .0031)) } press.x = e.clientX; press.y = e.clientY; return }
    if (press?.what === 'orbit') { const dx = e.clientX - press.x, dy = e.clientY - press.y; press.x = e.clientX; press.y = e.clientY; press.moved = true; const r = camera.position.clone().sub(press.mid), s = new THREE.Spherical().setFromVector3(r); s.theta -= dx * .006; s.phi = Math.max(.15, Math.min(3, s.phi - dy * .006)); camera.position.copy(press.mid).add(new V().setFromSpherical(s)); camera.lookAt(press.mid); const q = new THREE.Euler().setFromQuaternion(camera.quaternion, 'YXZ'); turn.yaw = turn.toYaw = q.y; turn.pitch = turn.toPitch = q.x; trip = null; return }
    if (press?.what === 'pull') {
      if (!press.moved && Math.hypot(e.clientX - press.x, e.clientY - press.y) < 4) return
      if (!press.moved) { press.moved = true; grab(); start.inv = null } if (ray.ray.intersectPlane(press.plane, A)) { const d = A.clone().sub(press.at); for (const { n, m } of start.list) { B.setFromMatrixPosition(m).add(d); n.pos.copy(B); n.goal.copy(B) } } return
    }
    if (busy) return
    const u = under(), card = u.card && !onGizmo() && !walking && !joining; canvas.style.pointerEvents = card ? 'none' : 'auto'; if (u.id !== over) { over = u.id; host.style.cursor = over ? 'pointer' : ''; o.hover?.(over) }
  }
  function pressed(e: PointerEvent) {
    if ((e.target as HTMLElement).closest('[data-aside]')) return
    point(e); const on = e.target as HTMLElement, grip = on.closest?.('[data-grip]') as HTMLElement, inside = on.closest?.('.g-card') as HTMLElement
    if (gizmo.axis && mode && !inside) return
    if (!inside) (document.activeElement as HTMLElement)?.blur?.()
    const id = inside?.dataset.id ?? under().id
    if (joining) { e.preventDefault(); if (id && id !== joining) o.connect(joining, id); join(''); return }
    if (inside && !grip) { if (!chosen.includes(id)) o.picked(id, e.ctrlKey, e.altKey); return }
    if (e.button === 2) { const n = by.get(chosen[0]); press = { what: n ? 'orbit' : 'look', x: e.clientX, y: e.clientY, mid: n?.pos.clone() }; return }
    if (e.button !== 0) return
    if (id) { const held = chosen.includes(id); press = { what: 'pull', id, x: e.clientX, y: e.clientY, held, more: e.ctrlKey, single: e.altKey }; if (!held) o.picked(id, e.ctrlKey, e.altKey); const n = by.get(id); camera.getWorldDirection(D); press.plane = new THREE.Plane().setFromNormalAndCoplanarPoint(D.clone().negate(), n.pos); press.at = ray.ray.intersectPlane(press.plane, new V()) ?? n.pos.clone() }
    else press = { what: 'look', x: e.clientX, y: e.clientY }
  }
  function released() {
    const p = press; press = null; if (!p) return
    if (p.what === 'pull' && p.moved) { const list = start.list.map((x: any) => x.n); start = null; o.moved(list.map((n: any) => ({ id: n.id, own: n.own, at: where(n) }))); aim() }
    else if (p.what === 'pull' && p.held && p.more) o.picked(p.id, true, p.single)
    else if (p.what === 'look' && !p.moved) o.picked('')
  }
  const wheel = (e: WheelEvent) => { const box = (e.target as HTMLElement).closest?.('.g-card,[data-aside]') as HTMLElement; if (box) { let x = e.target as HTMLElement; while (x && x !== box.parentElement) { if (x.scrollHeight > x.clientHeight + 2 && /auto|scroll/.test(getComputedStyle(x).overflowY)) return; x = x.parentElement! } if (box.dataset.aside !== undefined) return } e.preventDefault(); trip = null; push -= e.deltaY * .035 }
  const twice = (e: MouseEvent) => { if ((e.target as HTMLElement).closest?.('[data-aside],.g-card')) return; point(e); const u = under(); u.id ? go([u.id]) : o.make?.(ray.ray.at(8, new V()).toArray()) }, menu = (e: Event) => e.preventDefault()
  const locked = () => { walking = document.pointerLockElement === canvas; o.walking?.(walking); host.classList.toggle('walking', walking) }
  host.addEventListener('pointermove', move); host.addEventListener('pointerdown', pressed); addEventListener('pointerup', released); host.addEventListener('wheel', wheel, { passive: false }); host.addEventListener('dblclick', twice); host.addEventListener('contextmenu', menu); addEventListener('keydown', down); addEventListener('keyup', up); addEventListener('blur', blur); document.addEventListener('pointerlockchange', locked)
  function join(id: string) { joining = id; line.visible = false; canvas.style.pointerEvents = 'auto'; host.classList.toggle('joining', !!id); o.joining?.(id) }

  // --- names beside the stars
  const pool: HTMLElement[] = []
  function label(now: number) {
    const W = host.clientWidth, H = host.clientHeight, list: any[] = []
    for (const n of nodes) { if (n.fits === false || n.born < .5 || n.open > .55 && !n.hold) continue; A.copy(n.pos).project(camera); if (A.z > 1 || Math.abs(A.x) > 1.05 || Math.abs(A.y) > 1.05) continue; const d = camera.position.distanceTo(n.pos), lit = chosen.includes(n.id) || over === n.id, reach = n.kind === 'project' ? 150 : n.own ? 90 : 34; if (d > reach && !lit && !n.found) continue; list.push({ n, x: (A.x + 1) / 2 * W, y: (1 - A.y) / 2 * H + Math.min(46, (n.own ? 2.5 : 1.5) * H / d * .2) + (n.hold && n.open ? 60 * n.scale * 9 / d : 0) + 5, d, lit, k: lit ? -1 : d * (n.kind === 'project' ? .35 : n.own ? .5 : 1), a: lit ? 1 : Math.min(1, (reach - d) / reach * 2.2) }) }
    const front_ = nodes.filter(n => n.card && n.open > .4).map(n => { A.copy(n.pos).project(camera); const d = camera.position.distanceTo(n.pos), k = H / (2 * Math.tan(camera.fov * Math.PI / 360)) / d * UNIT * n.scale; return { d, x: (A.x + 1) / 2 * W, y: (1 - A.y) / 2 * H, w: n.card.w * k / 2 + 30, h: n.card.h * k / 2 + 6, z: A.z } }).filter(c => c.z < 1)
    list.sort((a, b) => a.k - b.k); const taken: number[][] = []; let i = 0
    for (const l of list) { if (i >= 44) break; if (front_.some(c => c.d < l.d - .5 && Math.abs(c.x - l.x) < c.w && Math.abs(c.y - l.y - 8) < c.h)) continue; const w = Math.min(190, l.n.title.length * 6.6) / 2 + 5, box = [l.x - w, l.y, l.x + w, l.y + 17]; if (!l.lit && taken.some(t => box[0] < t[2] && box[2] > t[0] && box[1] < t[3] && box[3] > t[1])) continue; taken.push(box); const el = pool[i] ?? (pool[i] = names.appendChild(document.createElement('span'))); if (el.dataset.t !== l.n.title) { el.textContent = l.n.title.length > 30 ? l.n.title.slice(0, 29) + '…' : l.n.title; el.dataset.t = l.n.title } el.style.transform = `translate(${l.x.toFixed(1)}px,${l.y.toFixed(1)}px) translateX(-50%)`; el.style.opacity = l.a.toFixed(2); el.className = l.lit ? 'on' : l.n.kind === 'project' ? 'big' : ''; i++ }
    for (; i < pool.length; i++) pool[i].style.opacity = '0'
  }

  const fit = () => { const w = host.clientWidth, h = host.clientHeight; if (!w || !h) return; renderer.setSize(w, h, false); css.setSize(w, h); camera.aspect = w / h; camera.updateProjectionMatrix(); high.value = dustMat.uniforms.high.value = h * renderer.getPixelRatio() * .9 }, watch = new ResizeObserver(fit); watch.observe(host); fit()
  let last = performance.now(), told = 0, frames = 0, slow = 0
  camera.position.set(0, 46, 128); camera.lookAt(0, 0, 0); { const e = new THREE.Euler().setFromQuaternion(camera.quaternion, 'YXZ'); turn.yaw = turn.toYaw = e.y; turn.pitch = turn.toPitch = e.x }
  function frame(now: number) {
    if (!alive) return
    requestAnimationFrame(frame); const dt = Math.min(.05, (now - last) / 1000); last = now; if (document.hidden) return
    clock.value += o.calm ? 0 : dt; dustMat.uniforms.show.value = Math.min(1, dustMat.uniforms.show.value + dt * .7); if (!o.calm) cloud.rotation.y += dt * .0016
    walk(dt)
    for (const n of nodes) { n.born += dt; if (!start) { const m = o.calm ? 1 : 1 - Math.exp(-dt * 5); n.pos.lerp(n.goal, m); if (n.own) { n.rot.set(n.rot.x + (n.turn[0] - n.rot.x) * m, n.rot.y + (n.turn[1] - n.rot.y) * m, n.rot.z + (n.turn[2] - n.rot.z) * m); n.scale += (n.big - n.scale) * m } } }
    unfolding(dt, now); camera.updateMatrixWorld(); paint(now)
    if (joining && by.get(joining)) { const a = line.geometry.attributes.position, n = by.get(joining), to = over && over !== joining ? by.get(over).pos : ray.ray.at(camera.position.distanceTo(n.pos), B); a.setXYZ(0, n.pos.x, n.pos.y, n.pos.z); a.setXYZ(1, to.x, to.y, to.z); a.needsUpdate = true; line.visible = true }
    renderer.render(scene, camera); css.render(cards, camera); if (frames++ % 2 === 0) label(now)
    // A weaker graphics card gets fewer points for the picture and not fewer pictures a second.
    slow = slow * .96 + dt * .04; if (frames > 120 && slow > .024 && renderer.getPixelRatio() > .8) { renderer.setPixelRatio(renderer.getPixelRatio() * .82); fit(); frames = 0 }
    if (now - told > 1500) { told = now; o.stand?.(front().toArray()) }
  }
  build(); requestAnimationFrame(frame)
  const spotlight = (fits: (n: any) => boolean, found = false) => { filter = fits; for (const n of nodes) { n.fits = fits(n); n.found = found && n.fits } }
  return {
    set(list: any[], edges: any[]) { set(list, edges); for (const n of nodes) n.fits = filter(n) }, go, fly, select(ids: string[]) { chosen = ids.filter(i => by.has(i)); aim() }, mode(m: string) { mode = mode === m ? '' : m; aim(); return mode }, join, front: (far?: number) => front(far).toArray(), free, facing, filter: spotlight,
    enter() { fly(new V(0, 5, 26), new V(0, .5, 0), undefined, o.calm ? .1 : 3.4) }, walk() { if (walking) document.exitPointerLock(); else canvas.requestPointerLock() },
    at: (id: string) => { const n = by.get(id); return n ? where(n) : null }, span: (id: string) => { const n = by.get(id); return n ? [(n.card?.w ?? 330) * UNIT * n.big, (n.card?.h ?? 200) * UNIT * n.big] : [1, 1] },
    /** One step as they see it from where they stand. */
    step(id: string, way: string) { const n = by.get(id); if (!n) return null; camera.getWorldDirection(D); D.y = 0; D.normalize(); A.crossVectors(D, UP); const s = 2.2 * Math.max(1, n.big), d = ({ nearer: D.clone().multiplyScalar(-s), further: D.clone().multiplyScalar(s), left: A.clone().multiplyScalar(-s), right: A.clone().multiplyScalar(s), up: new V(0, s, 0), down: new V(0, -s, 0) } as any)[way]; n.goal.add(d); return where(n) },
    rate: () => 1 / Math.max(.001, slow), info: () => renderer.info.render,
    stop() {
      alive = false; if (walking) document.exitPointerLock(); nodes.forEach(close); watch.disconnect(); host.removeEventListener('pointermove', move); host.removeEventListener('pointerdown', pressed); removeEventListener('pointerup', released); host.removeEventListener('wheel', wheel); host.removeEventListener('dblclick', twice); host.removeEventListener('contextmenu', menu); removeEventListener('keydown', down); removeEventListener('keyup', up); removeEventListener('blur', blur); document.removeEventListener('pointerlockchange', locked)
      gizmo.detach(); gizmo.dispose(); for (const x of [dust, dustMat, stars.geometry, starMat, lines.geometry, lineMat, hollow, line.geometry, line.material]) x.dispose(); made.dispose(); renderer.dispose(); renderer.forceContextLoss(); host.replaceChildren()
    },
  }
}
