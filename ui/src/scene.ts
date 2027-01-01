// @ts-nocheck
// The 3D viewer. Loaded only when the first model is shown, so nobody pays for it at the start.
import * as THREE from 'three'
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
import { TransformControls } from 'three/examples/jsm/controls/TransformControls.js'

const V = THREE.Vector3, rnd = (s: number) => () => { s = Math.imul(s ^ s >>> 15, 2246822519) + 1 | 0; return ((s ^ s >>> 13) >>> 0) / 4294967296 }
const stuff = (color: any, o: any = {}) => new THREE.MeshStandardMaterial({ color, roughness: .55, metalness: .05, ...o }), mesh = (g: any, m: any) => new THREE.Mesh(g, m)

/** Bands, spots and continents, painted instead of downloaded. */
function skin(kind: string) {
  const c = document.createElement('canvas'); c.width = 1024; c.height = 512
  const g = c.getContext('2d')!, r = rnd(kind.length * 977 + kind.charCodeAt(0)), blob = (x: number, y: number, s: number, col: string, n = 26) => { g.fillStyle = col; for (let i = 0; i < n; i++) { const a = r() * 6.3, d = r() * s; for (const k of [-1024, 0, 1024]) { g.beginPath(); g.ellipse(x + k + Math.cos(a) * d * 1.5, y + Math.sin(a) * d, s * (.18 + r() * .4), s * (.14 + r() * .3), r() * 3, 0, 7); g.fill() } } }
  const bands = (cols: string[], wave = 6) => { for (let y = 0; y < 512; y++) { const p = y / 512 * cols.length, a = new THREE.Color(cols[Math.floor(p)]), b = new THREE.Color(cols[Math.min(cols.length - 1, Math.floor(p) + 1)]); g.fillStyle = '#' + a.lerp(b, p % 1).getHexString(); g.fillRect(0, y, 1024, 1) } g.globalAlpha = .16; for (let i = 0; i < 260; i++) { g.fillStyle = r() > .5 ? '#fff' : '#000'; g.fillRect(r() * 1024, r() * 512, 60 + r() * 240, 1 + r() * wave) } g.globalAlpha = 1 }
  const craters = (n: number, dark: string, light: string) => { for (let i = 0; i < n; i++) { const x = r() * 1024, y = 30 + r() * 452, s = 2 + r() ** 4 * 34; g.globalAlpha = .35; g.fillStyle = dark; g.beginPath(); g.arc(x, y, s, 0, 7); g.fill(); g.strokeStyle = light; g.lineWidth = 1.4; g.beginPath(); g.arc(x, y, s, 2.4, 5.4); g.stroke() } g.globalAlpha = 1 }
  const fill = (a: string) => { g.fillStyle = a; g.fillRect(0, 0, 1024, 512) }
  if (kind === 'jupiter') { bands(['#8c7a66', '#c9b08c', '#a4714c', '#e6d5b8', '#d8b48a', '#94593a', '#e9dcc4', '#c08a5e', '#d9c3a0', '#8f7c68']); g.fillStyle = '#b4502f'; g.beginPath(); g.ellipse(690, 330, 62, 30, 0, 0, 7); g.fill(); g.strokeStyle = '#e8cfae'; g.lineWidth = 6; g.stroke() }
  else if (kind === 'saturn') bands(['#a08a5f', '#d9c48f', '#e8d9ae', '#cbb27a', '#e6d3a0', '#b89d66'], 3)
  else if (kind === 'uranus') bands(['#9fd6dc', '#b8e6e8', '#a9dde2'], 2)
  else if (kind === 'neptune') { bands(['#23408f', '#3a63c9', '#2f55b8', '#4b78dd', '#27479c']); blob(420, 300, 30, '#1b3277', 8) }
  else if (kind === 'venus') bands(['#c98f3d', '#e9c27a', '#dba655', '#f0d49b', '#c4893a'], 10)
  else if (kind === 'mars') { fill('#b4562f'); g.globalAlpha = .4; for (let i = 0; i < 9; i++) blob(r() * 1024, 120 + r() * 280, 60, '#7c3519', 14); g.globalAlpha = 1; craters(60, '#7a3418', '#d98a5e'); g.fillStyle = '#f4ece6'; g.fillRect(0, 0, 1024, 16); g.fillRect(0, 500, 1024, 12) }
  else if (kind === 'earth') { fill('#1b4f8f'); const L: number[][] = [[200, 150, 74], [235, 205, 34], [300, 320, 58], [318, 390, 26], [545, 170, 40], [560, 290, 66], [580, 350, 36], [660, 150, 76], [760, 160, 84], [735, 235, 40], [850, 360, 40], [390, 80, 26]]; for (const [x, y, s] of L) { blob(x, y, s, '#3f7d3a', 44); blob(x, y, s * .5, '#8c7f4a', 10) } g.fillStyle = '#f3f8fb'; g.fillRect(0, 0, 1024, 26); g.fillRect(0, 478, 1024, 34); g.globalAlpha = .3; for (let i = 0; i < 26; i++) blob(r() * 1024, 60 + r() * 390, 36, '#fff', 7); g.globalAlpha = 1 }
  else if (kind === 'sun') { bands(['#ff9a1f', '#ffc24a', '#ffb02e', '#ffd36b', '#ff9a1f'], 12); g.globalAlpha = .3; for (let i = 0; i < 40; i++) blob(r() * 1024, r() * 512, 30, r() > .5 ? '#fff2b0' : '#e8590c', 6); g.globalAlpha = 1 }
  else { fill(kind === 'moon' ? '#a9a9a6' : '#9a8f86'); g.globalAlpha = .3; for (let i = 0; i < 7; i++) blob(200 + r() * 600, 120 + r() * 200, 70, '#6f6f6e', 16); g.globalAlpha = 1; craters(240, '#5c5a57', '#dedcd8') }
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4; return t
}
function planet(kind: string, size = 1) {
  const m = kind === 'sun' ? new THREE.MeshBasicMaterial({ map: skin(kind) }) : stuff('#fff', { map: skin(kind), roughness: .9 }), b = mesh(new THREE.SphereGeometry(size, 64, 40), m), g = new THREE.Group(); g.add(b); b.userData.spin = .12
  if (kind === 'saturn') { const c = document.createElement('canvas'); c.width = 256; c.height = 1; const x = c.getContext('2d')!; for (let i = 0; i < 256; i++) { const a = i > 150 && i < 166 ? .06 : .35 + .5 * Math.abs(Math.sin(i * .21) * Math.sin(i * .047)); x.fillStyle = `rgba(226,205,160,${a})`; x.fillRect(i, 0, 1, 1) } const ring = new THREE.RingGeometry(size * 1.28, size * 2.25, 128, 1), p = ring.attributes.position, uv = ring.attributes.uv; for (let i = 0; i < p.count; i++) uv.setXY(i, (Math.hypot(p.getX(i), p.getY(i)) / size - 1.28) / .97, 0); const o = mesh(ring, new THREE.MeshBasicMaterial({ map: new THREE.CanvasTexture(c), side: THREE.DoubleSide, transparent: true, depthWrite: false })); o.rotation.x = Math.PI / 2; g.add(o); g.rotation.z = .42 }
  if (kind === 'earth') g.rotation.z = .41
  return g
}
const line = (pts: any[], r: number, m: any, closed = false) => mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts, closed), Math.max(40, pts.length * 6), r, 10, closed), m)
function made(kind: string) {
  const g = new THREE.Group(), ion = stuff('#58c0ff', { roughness: .35 }), bone = stuff('#e8eaec'), edge = (geo: any) => { g.add(mesh(geo, stuff('#58c0ff', { roughness: .4, flatShading: true, transparent: true, opacity: .92 }))); g.add(new THREE.LineSegments(new THREE.EdgesGeometry(geo, 12), new THREE.LineBasicMaterial({ color: '#eaf7ff' }))) }
  const solids: any = { cube: () => new THREE.BoxGeometry(1.4, 1.4, 1.4), cylinder: () => new THREE.CylinderGeometry(.75, .75, 1.7, 64), cone: () => new THREE.ConeGeometry(.9, 1.8, 64), pyramid: () => new THREE.ConeGeometry(1.15, 1.5, 4), tetrahedron: () => new THREE.TetrahedronGeometry(1.2), octahedron: () => new THREE.OctahedronGeometry(1.15), dodecahedron: () => new THREE.DodecahedronGeometry(1.05), icosahedron: () => new THREE.IcosahedronGeometry(1.1), prism: () => new THREE.CylinderGeometry(.9, .9, 1.7, 3) }
  if (solids[kind]) edge(solids[kind]())
  else if (kind === 'sphere') g.add(mesh(new THREE.SphereGeometry(1, 64, 40), ion), new THREE.LineSegments(new THREE.WireframeGeometry(new THREE.SphereGeometry(1.003, 16, 10)), new THREE.LineBasicMaterial({ color: '#eaf7ff', transparent: true, opacity: .25 })))
  else if (kind === 'torus') g.add(mesh(new THREE.TorusGeometry(.85, .34, 40, 90), ion))
  else if (kind === 'ring') g.add(mesh(new THREE.TorusGeometry(.8, .11, 32, 120), stuff('#f2c14e', { metalness: .9, roughness: .22 })))
  else if (kind === 'mobius_strip') { const n = 160, p: number[] = [], f: number[] = []; for (let i = 0; i <= n; i++) for (const w of [-.38, .38]) { const u = i / n * Math.PI * 2; p.push((1 + w * Math.cos(u / 2)) * Math.cos(u), w * Math.sin(u / 2), (1 + w * Math.cos(u / 2)) * Math.sin(u)) } for (let i = 0; i < n; i++) f.push(2 * i, 2 * i + 1, 2 * i + 2, 2 * i + 1, 2 * i + 3, 2 * i + 2); const b = new THREE.BufferGeometry(); b.setAttribute('position', new THREE.Float32BufferAttribute(p, 3)); b.setIndex(f); b.computeVertexNormals(); g.add(mesh(b, stuff('#58c0ff', { side: THREE.DoubleSide }))) }
  else if (kind === 'helix' || kind === 'spring') { const q = [...Array(120)].map((_, i) => { const a = i / 119 * Math.PI * 2 * (kind === 'spring' ? 7 : 3); return new V(Math.cos(a) * .6, i / 119 * 2 - 1, Math.sin(a) * .6) }); g.add(line(q, kind === 'spring' ? .06 : .09, kind === 'spring' ? stuff('#c9ced4', { metalness: .85, roughness: .3 }) : ion)) }
  else if (kind === 'dna') { const n = 90, A: any[] = [], B: any[] = [], col = ['#58c0ff', '#ffb067', '#8fd694', '#ff7d6b']; for (let i = 0; i < n; i++) { const a = i / n * Math.PI * 5, y = i / n * 3.2 - 1.6, p = new V(Math.cos(a) * .62, y, Math.sin(a) * .62), q = new V(Math.cos(a + 2.4) * .62, y, Math.sin(a + 2.4) * .62); A.push(p); B.push(q); if (i % 4 === 2) { const k = (i * 7) % 4, m = p.clone().lerp(q, .5); g.add(line([p, m.clone().lerp(p, .02), m], .035, stuff(col[k])), line([m, m.clone().lerp(q, .02), q], .035, stuff(col[k ^ 1]))) } } g.add(line(A, .075, bone), line(B, .075, stuff('#9aa3ad'))) }
  else if (kind === 'atom') { const r = rnd(5); for (let i = 0; i < 12; i++) { const m = mesh(new THREE.SphereGeometry(.14, 24, 16), stuff(i % 2 ? '#ff7d6b' : '#c9ced4')); m.position.set(r() - .5, r() - .5, r() - .5).normalize().multiplyScalar(.17); g.add(m) } for (let i = 0; i < 3; i++) { const o = new THREE.Group(); o.add(mesh(new THREE.TorusGeometry(1.15, .008, 8, 120), new THREE.MeshBasicMaterial({ color: '#58c0ff' }))); for (let k = 0; k < 2; k++) { const e = mesh(new THREE.SphereGeometry(.06, 20, 14), new THREE.MeshBasicMaterial({ color: '#cfeaff' })); e.userData.orbit = [1.15, k * Math.PI + i, 1.6 + i * .3]; o.add(e) } o.rotation.set(Math.PI / 2 * (i ? .55 : 0), i * 2.1, i * 1.05); g.add(o) } }
  else if (kind === 'heart') { const s = new THREE.Shape(); s.moveTo(0, -.9); s.bezierCurveTo(-1.6, .2, -.9, 1.3, 0, .55); s.bezierCurveTo(.9, 1.3, 1.6, .2, 0, -.9); const e = new THREE.ExtrudeGeometry(s, { depth: .3, bevelEnabled: true, bevelSize: .16, bevelThickness: .2, bevelSegments: 12, curveSegments: 40 }); e.center(); g.add(mesh(e, stuff('#ff4d5e', { roughness: .3 }))) }
  else if (kind === 'star') { const s = new THREE.Shape(); for (let i = 0; i < 10; i++) { const a = i / 10 * Math.PI * 2 + Math.PI / 2, r = i % 2 ? .48 : 1.1; i ? s.lineTo(Math.cos(a) * r, Math.sin(a) * r) : s.moveTo(Math.cos(a) * r, Math.sin(a) * r) } const e = new THREE.ExtrudeGeometry(s, { depth: .22, bevelEnabled: true, bevelSize: .06, bevelThickness: .08, bevelSegments: 5 }); e.center(); g.add(mesh(e, stuff('#ffd166', { roughness: .35 }))) }
  else if (kind === 'wave') { const b = new THREE.PlaneGeometry(3.2, 2.2, 90, 60); b.rotateX(-Math.PI / 2); const m = mesh(b, stuff('#58c0ff', { side: THREE.DoubleSide, roughness: .3 })); m.userData.wave = true; g.add(m) }
  else if (kind === 'galaxy' || kind === 'black_hole') { const hole = kind === 'black_hole', n = hole ? 14000 : 22000, r = rnd(9), p = new Float32Array(n * 3), c = new Float32Array(n * 3), a = new THREE.Color(hole ? '#fff0c9' : '#fff3d6'), z = new THREE.Color(hole ? '#e8590c' : '#5aa9ff'); for (let i = 0; i < n; i++) { const d = hole ? .62 + r() ** 1.6 * 1.1 : r() ** 1.7 * 1.7, t = hole ? r() * 6.283 : Math.floor(r() * 3) * 2.094 + d * 2.6 + (r() - .5) * (.9 - d * .35), h = (r() - .5) * (hole ? .03 : .22 * Math.exp(-d * 1.8) + .02); p.set([Math.cos(t) * d, h, Math.sin(t) * d], i * 3); const k = a.clone().lerp(z, Math.min(1, hole ? (d - .62) / .9 : d / 1.3)); c.set([k.r, k.g, k.b], i * 3) } const b = new THREE.BufferGeometry(); b.setAttribute('position', new THREE.BufferAttribute(p, 3)); b.setAttribute('color', new THREE.BufferAttribute(c, 3)); const q = new THREE.Points(b, new THREE.PointsMaterial({ size: .016, vertexColors: true, transparent: true, opacity: .9, blending: THREE.AdditiveBlending, depthWrite: false })); q.userData.spin = hole ? .5 : .1; g.add(q); if (hole) { g.add(mesh(new THREE.SphereGeometry(.44, 48, 32), new THREE.MeshBasicMaterial({ color: '#000' }))); g.add(mesh(new THREE.TorusGeometry(.5, .012, 10, 120), new THREE.MeshBasicMaterial({ color: '#ffe2ad' }))) } g.rotation.x = .3 }
  else if (kind === 'cell') { const r = rnd(3); g.add(mesh(new THREE.SphereGeometry(1.1, 48, 32), new THREE.MeshPhysicalMaterial({ color: '#9fdcff', transparent: true, opacity: .22, roughness: .15, depthWrite: false })), Object.assign(mesh(new THREE.SphereGeometry(.4, 32, 24), stuff('#8a6bd1')), {})); for (let i = 0; i < 16; i++) { const m = mesh(new THREE.CapsuleGeometry(.055, .14, 6, 12), stuff(['#ff7d6b', '#8fd694', '#ffb067'][i % 3])); m.position.set(r() - .5, r() - .5, r() - .5).normalize().multiplyScalar(.6 + r() * .32); m.rotation.set(r() * 3, r() * 3, 0); g.add(m) } }
  else if (kind === 'solar_system') { const sun = planet('sun', .42); g.add(sun);[['mercury', .05, .62], ['venus', .085, .8], ['earth', .09, 1.02], ['mars', .065, 1.24], ['jupiter', .22, 1.66], ['saturn', .17, 2.2], ['uranus', .12, 2.65], ['neptune', .12, 3]].forEach(([n, s, d]: any, i) => { const p = planet(n, s); p.userData.orbit = [d, i * 2.3, .9 / d ** 1.5]; p.userData.flat = true; g.add(p); const o = mesh(new THREE.TorusGeometry(d, .003, 6, 160), new THREE.MeshBasicMaterial({ color: '#ffffff', transparent: true, opacity: .2 })); o.rotation.x = Math.PI / 2; g.add(o) }) }
  else g.add(planet(kind))
  return g
}
const ELEMENT: any = { 1: ['#f2f4f6', .25], 5: ['#ffb5b5', .4], 6: ['#5a6068', .4], 7: ['#4f7dff', .38], 8: ['#ff4b45', .37], 9: ['#8fe388', .34], 11: ['#ab5cf2', .5], 12: ['#7ddc55', .5], 15: ['#ff9a3c', .46], 16: ['#ffe14d', .46], 17: ['#46d160', .44], 19: ['#8f40d4', .55], 20: ['#64d46a', .55], 26: ['#e06633', .5], 35: ['#b0453a', .48], 53: ['#9a4fc4', .52] }
function molecule(m: any) {
  const g = new THREE.Group(), at = m.atoms.map((a: any) => new V(a.x, a.y, a.z)), grey = stuff('#aab1b9')
  m.atoms.forEach((a: any, i: number) => { const [c, r] = ELEMENT[a.e] ?? ['#ff69b4', .45], b = mesh(new THREE.SphereGeometry(r, 32, 22), stuff(c, { roughness: .3 })); b.position.copy(at[i]); g.add(b) })
  for (const [a, b, o] of m.bonds) { const p = at[a], q = at[b], d = q.clone().sub(p), side = new V(0, 0, 1).cross(d).normalize().multiplyScalar(.13); if (!side.lengthSq()) side.set(.13, 0, 0); const n = Math.min(3, o || 1); for (let i = 0; i < n; i++) { const s = mesh(new THREE.CylinderGeometry(n > 1 ? .06 : .1, n > 1 ? .06 : .1, d.length(), 12), grey); s.position.copy(p).lerp(q, .5).addScaledVector(side, i - (n - 1) / 2); s.quaternion.setFromUnitVectors(new V(0, 1, 0), d.clone().normalize()); g.add(s) } }
  return g
}
export async function mount(canvas: HTMLCanvasElement, data: any, calm: boolean) {
  const renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true }), scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(36, 1, .01, 200)
  renderer.setPixelRatio(Math.min(2, devicePixelRatio)); renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = 1.12
  scene.add(new THREE.HemisphereLight('#e6f2ff', '#20242a', 1.5)); const key = new THREE.DirectionalLight('#fff', 2.6), rim = new THREE.DirectionalLight('#58c0ff', 1.1); key.position.set(3, 4, 3.5); rim.position.set(-4, 2, -3); scene.add(key, rim)
  let mixer: any = null, thing: any
  if (data.glb) { const raw = Uint8Array.from(atob(data.glb), c => c.charCodeAt(0)), g: any = await new GLTFLoader().parseAsync(raw.buffer, ''); thing = g.scene; if (g.animations.length && !calm) { mixer = new THREE.AnimationMixer(thing); mixer.clipAction(g.animations.find((a: any) => /idle|walk|survey/i.test(a.name)) ?? g.animations[0]).play() } }
  else thing = data.molecule ? molecule(data.molecule) : made(data.made)
  const box = new THREE.Box3().setFromObject(thing), size = box.getSize(new V()), mid = box.getCenter(new V()), scale = 2 / Math.max(size.x, size.y, size.z, 1e-6), hold = new THREE.Group()
  thing.position.sub(mid); hold.add(thing); hold.scale.setScalar(scale); scene.add(hold)
  const controls = new OrbitControls(camera, canvas); controls.enableDamping = true; controls.enablePan = false; controls.autoRotate = !calm; controls.autoRotateSpeed = 1.1; controls.minDistance = 1.6; controls.maxDistance = 12
  const far = size.length() * scale / 2 / Math.tan(18 * Math.PI / 180) * .82 / Math.min(1, canvas.clientWidth / (canvas.clientHeight || 1) || 1); camera.position.set(far * .62, far * .36, far * .72); controls.addEventListener('start', () => { controls.autoRotate = false })
  let alive = true, last = performance.now(), seen = true, time = 0
  const fit = () => { const w = canvas.clientWidth, h = canvas.clientHeight; if (w && h) { renderer.setSize(w, h, false); camera.aspect = w / h; camera.updateProjectionMatrix() } }, watch = new ResizeObserver(fit), eye = new IntersectionObserver(e => { seen = e[0].isIntersecting }); watch.observe(canvas); eye.observe(canvas); fit()
  const frame = (now: number) => {
    if (!alive) return
    requestAnimationFrame(frame)
    const dt = Math.min(.05, (now - last) / 1000); last = now
    if (!seen || document.hidden) return
    if (!calm) { time += dt; mixer?.update(dt); thing.traverse((o: any) => { const u = o.userData; if (u.spin) o.rotation.y += u.spin * dt; if (u.orbit) { const [d, a, v] = u.orbit, t = a + time * v; u.flat ? o.position.set(Math.cos(t) * d, 0, Math.sin(t) * d) : o.position.set(Math.cos(t) * d, Math.sin(t) * d, 0) } if (u.wave) { const p = o.geometry.attributes.position; for (let i = 0; i < p.count; i++) p.setY(i, .16 * Math.sin(p.getX(i) * 3.2 - time * 2.4) * Math.cos(p.getZ(i) * 1.6)); p.needsUpdate = true; o.geometry.computeVertexNormals() } }) }
    controls.update(); renderer.render(scene, camera)
  }
  requestAnimationFrame(frame)
  return () => { alive = false; watch.disconnect(); eye.disconnect(); controls.dispose(); scene.traverse((o: any) => { o.geometry?.dispose(); const m = o.material; (Array.isArray(m) ? m : m ? [m] : []).forEach((x: any) => { x.map?.dispose(); x.dispose() }) }); renderer.dispose(); renderer.forceContextLoss() }
}
/** What a description becomes, one unit tall at most, standing on the floor. */
async function thingOf(data: any) {
  let thing: any
  if (data.glb) { const raw = Uint8Array.from(atob(data.glb), c => c.charCodeAt(0)); thing = (await new GLTFLoader().parseAsync(raw.buffer, '')).scene } else thing = data.molecule ? molecule(data.molecule) : made(data.made)
  const box = new THREE.Box3().setFromObject(thing), size = box.getSize(new V()), mid = box.getCenter(new V()), hold = new THREE.Group(), inner = new THREE.Group(), k = 1 / Math.max(size.x, size.y, size.z, 1e-6)
  thing.position.set(-mid.x, -box.min.y, -mid.z); inner.add(thing); inner.scale.setScalar(k); hold.add(inner)
  thing.traverse((o: any) => { if (o.isMesh) { o.castShadow = true; o.receiveShadow = true } })
  return hold
}
/** A room with a floor, in which things can be put, pulled, turned and sized. */
function room(canvas: HTMLCanvasElement, o: any) {
  const renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true }), scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(42, 1, .01, 200), things = new Map<string, any>()
  renderer.setPixelRatio(Math.min(2, devicePixelRatio)); renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap
  scene.add(new THREE.HemisphereLight('#e6f2ff', '#2a2f36', 1.4)); const key = new THREE.DirectionalLight('#fff', 2.6); key.position.set(4, 7, 3); key.castShadow = true; key.shadow.mapSize.set(2048, 2048); Object.assign(key.shadow.camera, { left: -7, right: 7, top: 7, bottom: -7 }); scene.add(key)
  const grid = new THREE.GridHelper(16, 32, o.ion, o.line); (grid.material as any).transparent = true; (grid.material as any).opacity = .13; scene.add(grid); const floor = mesh(new THREE.PlaneGeometry(40, 40), new THREE.ShadowMaterial({ opacity: .34 })); floor.rotation.x = -Math.PI / 2; floor.receiveShadow = true; scene.add(floor)
  camera.position.set(2.6, 2.1, 3.6); const look = new OrbitControls(camera, canvas); look.target.set(0, .4, 0); look.enableDamping = true; look.maxPolarAngle = 1.54; look.minDistance = .6; look.maxDistance = 24
  const pull = new TransformControls(camera, canvas); pull.setSize(.8); scene.add((pull as any).getHelper ? (pull as any).getHelper() : pull); let dirty = 3, alive = true, at = '', n = 0
  const stir = () => { dirty = 3 }; pull.addEventListener('dragging-changed', (e: any) => { look.enabled = !e.value }); pull.addEventListener('change', stir); look.addEventListener('change', stir)
  const select = (k: string) => { at = k; k ? pull.attach(things.get(k)) : pull.detach(); o.picked(k); stir() }
  const ray = new THREE.Raycaster(); let down: number[] = []
  const press = (e: PointerEvent) => { down = [e.clientX, e.clientY] }, release = (e: PointerEvent) => { if (Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 4 || (pull as any).dragging) return; const b = canvas.getBoundingClientRect(); ray.setFromCamera(new THREE.Vector2((e.clientX - b.left) / b.width * 2 - 1, 1 - (e.clientY - b.top) / b.height * 2), camera); const hit = ray.intersectObjects([...things.values()], true)[0]; let g: any = hit?.object; while (g && !g.userData.key) g = g.parent; select(g?.userData.key ?? '') }
  canvas.addEventListener('pointerdown', press); canvas.addEventListener('pointerup', release)
  const fit = () => { const w = canvas.clientWidth, h = canvas.clientHeight; if (w && h) { renderer.setSize(w, h, false); camera.aspect = w / h; camera.updateProjectionMatrix(); stir() } }, watch = new ResizeObserver(fit); watch.observe(canvas)
  // Drawn only when something moves. A room that stands still costs nothing.
  const frame = () => { if (!alive) return; requestAnimationFrame(frame); look.update(); if (dirty > 0 && !document.hidden) { dirty--; renderer.render(scene, camera) } }; requestAnimationFrame(frame)
  const clean = (g: any) => { scene.remove(g); g.traverse((x: any) => { x.geometry?.dispose(); (Array.isArray(x.material) ? x.material : x.material ? [x.material] : []).forEach((m: any) => { m.map?.dispose(); m.dispose() }) }) }
  return {
    async add(data: any, about: any, where?: number[]) { const g = await thingOf(data), k = 't' + ++n; if (!alive) return clean(g); g.userData = { key: k, ...about }; if (where) { g.position.set(where[0], where[1], where[2]); g.rotation.set(where[3], where[4], where[5]); g.scale.set(where[6], where[7], where[8]) } else { const a = things.size * 2.4, r = things.size ? .55 + .32 * Math.sqrt(things.size) : 0; g.position.set(Math.cos(a) * r * 1.5, 0, Math.sin(a) * r * 1.5) } things.set(k, g); scene.add(g); select(k); return k },
    list: () => [...things.values()].map(g => ({ key: g.userData.key, id: g.userData.id, name: g.userData.name })), place: (k: string) => { const g = things.get(k); return [...g.position.toArray(), g.rotation.x, g.rotation.y, g.rotation.z, ...g.scale.toArray()] },
    mode(w: string) { pull.setMode(w as any); stir() }, drop(k: string) { const g = things.get(k); if (!g) return; if (at === k) select(''); things.delete(k); clean(g); stir() }, clear() { select(''); things.forEach(clean); things.clear(); stir() },
    stop() { alive = false; watch.disconnect(); look.dispose(); pull.detach(); pull.dispose(); things.forEach(clean); canvas.removeEventListener('pointerdown', press); canvas.removeEventListener('pointerup', release); renderer.dispose(); renderer.forceContextLoss() },
  }
}
;(window as any).__scene = mount; (window as any).__room = room
