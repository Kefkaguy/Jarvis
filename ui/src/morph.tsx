// Twelve thousand particles that turn from one object into the next. The shapes were made once by tools/make_shapes.py and come with Jarvis.
import { useEffect, useRef } from 'preact/hooks'
import { call } from './bridge'
import { quiet } from './store'

const VERTEX = `attribute vec4 a, b; attribute vec3 na, nb, seed; uniform float p, t, turn, tilt, aspect, scale; varying float light, seen, going;
mat2 spin(float w) { float c = cos(w), d = sin(w); return mat2(c, d, -d, c); }
void main() {
  float wait = seed.x * .34 + (a.y + 1.) * .16, k = clamp(p * 1.66 - wait, 0., 1.); k = k * k * k * (k * (k * 6. - 15.) + 10.);
  float s = sin(3.14159 * k); vec3 at = mix(a.xyz, b.xyz, k), n = mix(na, nb, smoothstep(.35, 1., k));
  at.xz = spin(s * (1.5 + seed.y * 1.5)) * at.xz;
  at += s * .3 * vec3(sin(at.y * 3.1 + seed.y * 6.3 + t * .7), sin(at.x * 2.7 + seed.z * 6.3 - t * .6), cos(at.z * 2.9 + seed.x * 6.3 + t * .5)) * (.35 + seed.z);
  at += .005 * vec3(sin(t * 1.1 + seed.x * 40.), cos(t * .9 + seed.y * 40.), sin(t * 1.3 + seed.z * 40.)) + (seed - .5) * .009;
  at.xz = spin(turn) * at.xz; at.yz = spin(tilt) * at.yz; n.xz = spin(turn) * n.xz; n.yz = spin(tilt) * n.yz;
  float z = 3.6 - at.z, solid = step(.5, dot(n, n)) * (1. - s); vec3 eye = normalize(vec3(-at.xy, z));
  float face = dot(n, eye), day = .5 + .5 * dot(n, normalize(vec3(-.5, .75, .6)));
  // What looks away is not there, so a cloud of points reads as a solid thing. Its outline catches the light.
  seen = mix(.2 + .8 * smoothstep(4.4, 2.9, z), smoothstep(-.06, .2, face), solid);
  light = clamp(mix(a.w, b.w, k) * mix(1., .35 + .85 * day * day, solid) + solid * .3 * pow(1. - abs(face), 3.), 0., 1.); going = s;
  gl_Position = vec4(at.xy * 3.05 * vec2(min(1., 1. / aspect), min(1., aspect)), 0., z);
  gl_PointSize = scale * (.8 + seed.y * .45 + going * .35 + light * .3) / z;
}`
const FRAGMENT = `precision mediump float; varying float light, seen, going;
void main() {
  float d = length(gl_PointCoord - .5) * 2.; if (d > 1. || seen < .02) discard;
  vec3 deep = vec3(.05, .20, .36), ion = vec3(.30, .70, 1.), bone = vec3(.97, .99, 1.);
  vec3 c = light < .45 ? mix(deep, ion, light / .45) : mix(ion, bone, (light - .45) / .55); c = mix(c, vec3(.5, .83, 1.), going * .55);
  gl_FragColor = vec4(c, smoothstep(1., .3, d) * seen * (.5 + .5 * light) * (1. - going * .25));
}`

const N = 12000
interface Shape { at: Float32Array; out: Float32Array }
const known = new Map<string, Promise<Shape>>()
/** Place and brightness, and which way the surface looks. In the file each value stands in a row of its own, which packs better. */
const load = (id: string) => { let s = known.get(id); if (!s) known.set(id, s = call('app.shape', { id }).then((text: string) => {
  const raw = atob(text), at = new Float32Array(N * 4), out = new Float32Array(N * 3), v = (c: number, i: number) => raw.charCodeAt(c * N + i)
  for (let i = 0; i < N; i++) { for (let c = 0; c < 3; c++) { at[i * 4 + c] = (v(c, i) << 24 >> 24) / 127; out[i * 3 + c] = (v(c + 4, i) << 24 >> 24) / 127 } at[i * 4 + 3] = v(3, i) / 255 }
  return { at, out }
}).catch(p => { known.delete(id); throw p })); return s }

function start(canvas: HTMLCanvasElement, first: Shape) {
  const g = canvas.getContext('webgl', { alpha: true, antialias: false, premultipliedAlpha: false })
  if (!g) return null
  const n = N, program = g.createProgram()!
  for (const [kind, text] of [[g.VERTEX_SHADER, VERTEX], [g.FRAGMENT_SHADER, FRAGMENT]] as const) { const x = g.createShader(kind)!; g.shaderSource(x, text); g.compileShader(x); if (!g.getShaderParameter(x, g.COMPILE_STATUS)) throw new Error(g.getShaderInfoLog(x) ?? ''); g.attachShader(program, x) }
  g.linkProgram(program); g.useProgram(program); g.enable(g.BLEND); g.blendFunc(g.SRC_ALPHA, g.ONE_MINUS_SRC_ALPHA)
  const seeds = new Float32Array(n * 3).map(() => Math.random()), buffer = (name: string, size: number, data: Float32Array) => { const b = g.createBuffer(), at = g.getAttribLocation(program, name); g.bindBuffer(g.ARRAY_BUFFER, b); g.bufferData(g.ARRAY_BUFFER, data, g.DYNAMIC_DRAW); g.enableVertexAttribArray(at); g.vertexAttribPointer(at, size, g.FLOAT, false, 0, 0); return (d: Float32Array) => { g.bindBuffer(g.ARRAY_BUFFER, b); g.bufferSubData(g.ARRAY_BUFFER, 0, d) } }
  let to = first.at, out = first.out, from = new Float32Array(n * 4), back = new Float32Array(n * 3)      // a shape may be left halfway, so the start is kept as numbers
  for (let i = 0; i < n; i++) { const r = 1.5 + Math.random() * 1.6, u = Math.random() * 2 - 1, v = Math.random() * 6.283, q = Math.sqrt(1 - u * u); from.set([r * q * Math.cos(v), r * u, r * q * Math.sin(v), .5], i * 4) }
  const setA = buffer('a', 4, from), setB = buffer('b', 4, to), setNA = buffer('na', 3, back), setNB = buffer('nb', 3, out); buffer('seed', 3, seeds)
  const at = Object.fromEntries(['p', 't', 'turn', 'tilt', 'aspect', 'scale'].map(k => [k, g.getUniformLocation(program, k)]))
  let p = 0, last = performance.now(), time = 0, alive = true, lean = [0, 0], want = [0, 0], frame = 0, dirty = true
  const fit = () => { const d = Math.min(2, devicePixelRatio), w = canvas.clientWidth * d, h = canvas.clientHeight * d; if (w && h && (canvas.width !== w || canvas.height !== h)) { canvas.width = w; canvas.height = h; g.viewport(0, 0, w, h); dirty = true } }
  const size = new ResizeObserver(fit); size.observe(canvas); fit()
  const look = (e: PointerEvent) => { want = [(e.clientX / innerWidth - .5) * .7, (e.clientY / innerHeight - .5) * .4] }; addEventListener('pointermove', look)
  const draw = (now: number) => {
    if (!alive) return
    frame = requestAnimationFrame(draw)
    if (document.hidden) { last = now; return }
    const dt = Math.min(.05, (now - last) / 1000), calm = quiet.value; last = now
    if (calm && p >= 1 && !dirty) return
    time += dt; p = calm ? 1 : Math.min(1, p + dt / 1.55); dirty = false
    lean = lean.map((v, i) => v + (want[i] - v) * Math.min(1, dt * 4))
    g.clearColor(0, 0, 0, 0); g.clear(g.COLOR_BUFFER_BIT)
    g.uniform1f(at.p, p); g.uniform1f(at.t, calm ? 0 : time); g.uniform1f(at.turn, (calm ? 0 : Math.sin(time * .42) * .34) + lean[0]); g.uniform1f(at.tilt, .24 + lean[1]); g.uniform1f(at.aspect, canvas.width / canvas.height); g.uniform1f(at.scale, Math.min(canvas.width, canvas.height) / 48)
    g.drawArrays(g.POINTS, 0, n)
  }
  frame = requestAnimationFrame(draw)
  return {
    become(next: Shape) {
      // Where every particle is by now: the path of the shader without its swirl, close enough to start from.
      const f = new Float32Array(n * 4), b = new Float32Array(n * 3)
      for (let i = 0; i < n; i++) { let k = Math.max(0, Math.min(1, p * 1.66 - seeds[i * 3] * .34 - (from[i * 4 + 1] + 1) * .16)); k = k * k * k * (k * (k * 6 - 15) + 10); for (let c = 0; c < 4; c++) f[i * 4 + c] = from[i * 4 + c] + (to[i * 4 + c] - from[i * 4 + c]) * k; for (let c = 0; c < 3; c++) b[i * 3 + c] = back[i * 3 + c] + (out[i * 3 + c] - back[i * 3 + c]) * k }
      from = f; back = b; to = next.at; out = next.out; setA(from); setB(to); setNA(back); setNB(out); p = 0; dirty = true
    },
    stop() { alive = false; cancelAnimationFrame(frame); size.disconnect(); removeEventListener('pointermove', look); g.getExtension('WEBGL_lose_context')?.loseContext() },
  }
}
export function Morph({ id }: { id: string }) {
  const canvas = useRef<HTMLCanvasElement>(null), cloud = useRef<ReturnType<typeof start>>(null), wanted = useRef(id)
  wanted.current = id
  useEffect(() => () => { cloud.current?.stop(); cloud.current = null }, [])
  useEffect(() => { load(id).then(s => { if (wanted.current !== id || !canvas.current) return; if (cloud.current) cloud.current.become(s); else cloud.current = start(canvas.current, s) }).catch(() => { /* only an ornament */ }) }, [id])
  return <canvas ref={canvas} class="morph" aria-hidden="true" />
}
