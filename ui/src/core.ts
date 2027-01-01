// The intelligence core. Field lines wind around an empty centre, and the way they lie says what Jarvis is doing.
// Sound comes in as twelve measured frequency bands. Nothing in here invents activity.
export type Phase = 'idle' | 'listening' | 'thinking' | 'speaking' | 'acting' | 'loading' | 'working' | 'error' | 'asleep'

interface Pose { open: number; tube: number; twist: number; pitch: number; tall: number; spin: number; pulse: number; gather: number; light: number; voice: number; tear: number }
const POSES: Record<Phase, Pose> = {
  idle:      { open: .52, tube: .50, twist: .55, pitch: .40, tall: 1.00, spin: .10, pulse: .16, gather: 0,   light: .78, voice: 0,   tear: 0 },
  listening: { open: .66, tube: .31, twist: .18, pitch: 1.22, tall: .80, spin: .05, pulse: .10, gather: 0,   light: 1.0, voice: 1,   tear: 0 },
  thinking:  { open: .40, tube: .60, twist: 1.9, pitch: .62, tall: 1.05, spin: .42, pulse: 1.0, gather: 0,   light: .95, voice: 0,   tear: 0 },
  speaking:  { open: .53, tube: .44, twist: .70, pitch: .72, tall: .95, spin: .14, pulse: .25, gather: 0,   light: 1.0, voice: 1.2, tear: 0 },
  acting:    { open: .60, tube: .42, twist: .95, pitch: .86, tall: .90, spin: .60, pulse: .75, gather: .86, light: 1.0, voice: 0,   tear: 0 },
  loading:   { open: .52, tube: .50, twist: .55, pitch: .55, tall: 1.00, spin: .20, pulse: .35, gather: 0,   light: .90, voice: 0,   tear: 0 },
  working:   { open: .54, tube: .48, twist: .75, pitch: .46, tall: 1.00, spin: .20, pulse: .45, gather: .30, light: .80, voice: 0,   tear: 0 },
  error:     { open: .60, tube: .46, twist: .10, pitch: .34, tall: .90, spin: .03, pulse: .05, gather: 0,   light: .80, voice: 0,   tear: 1 },
  asleep:    { open: .66, tube: .30, twist: .00, pitch: .10, tall: .06, spin: .02, pulse: .00, gather: 0,   light: .32, voice: 0,   tear: 0 },
}

const VERTEX = `#version 300 es
precision highp float;
layout(location=0) in vec4 a;            // strand angle, place along it, shell, random
uniform vec2 uRes, uCentre;
uniform float uScale, uTime, uSpin, uDpr, uGrain, uShown, uSmall;
uniform float uOpen, uTube, uTwist, uPitch, uTall, uPulse, uGather, uLight, uVoice, uTear;
uniform float uBands[12];
uniform vec3 uSteel, uLit;
out vec4 vColour;
const float TAU = 6.2831853;

float band(float angle) {
  float at = abs(fract(angle / TAU + .25) * 2. - 1.) * 11.;
  int i = int(at);
  return mix(uBands[i], uBands[min(11, i + 1)], smoothstep(0., 1., fract(at)));
}

void main() {
  float shell = a.z, strand = a.x, along = a.y;
  if (uGrain > .5) along = fract(along + uTime * (.012 + .03 * a.w) * (1. + 3. * uPulse) * (shell > .5 ? 1. : -1.));
  float bundle = floor(strand * 6. / TAU + .5) * TAU / 6.;
  float theta = mix(strand, bundle + (strand - bundle) * .22, uGather);
  float phi = along * TAU;
  float turn = theta + uSpin * (shell > 1.5 ? -.7 : shell > .5 ? .8 : 1.) + uTwist * sin(phi) * (.6 + .25 * shell);
  float sound = band(theta) * uVoice;
  float size = 1. - shell * .21;
  float outer = .5 + .5 * cos(phi);
  float tube = uTube * size * (1. + .035 * sin(uTime * .8 + theta * 3. + shell * 2.) + sound * (.08 + .27 * outer * outer));
  float ring = uOpen * (1. - shell * .06) + sound * .05;
  vec3 p = vec3((ring + tube * cos(phi)) * cos(turn), tube * sin(phi) * uTall, (ring + tube * cos(phi)) * sin(turn));
  if (uGrain > .5) p += (a.w - .5) * .03 * normalize(p + .001);
  p.y += uTear * .13 * sign(cos(theta)) * (.6 + .4 * sin(uTime * 1.3));
  float c = cos(uPitch), s = sin(uPitch);
  p = vec3(p.x, p.y * c - p.z * s, p.y * s + p.z * c);
  float lens = 3.4 / (3.4 - p.z);
  vec2 px = uCentre + vec2(p.x, -p.y) * lens * uScale;
  gl_Position = vec4(px.x / uRes.x * 2. - 1., 1. - px.y / uRes.y * 2., 0., 1.);

  float near = smoothstep(-1.1, 1.05, p.z);
  // A pulse of light runs along every strand, each a little later than its neighbour.
  float run = fract(along - uTime * .23 * (1. + uPulse) + theta / TAU * 2. + shell * .31);
  float pulse = pow(run, 14.) * uPulse;
  float throat = pow(.5 - .5 * cos(phi), 3.);
  float shown = smoothstep(0., .03, uShown * 1.04 - fract(strand / TAU + shell * .013));
  float light = (.050 + .20 * near * near + .10 * throat) * uLight + pulse * .8 * near + sound * .32 * outer;
  vec3 colour = mix(uSteel, uLit, clamp(throat * .55 + pulse + sound * 1.3 + .12, 0., 1.));
  colour = mix(colour, vec3(1.), clamp(pulse * .5 + sound * .35, 0., .6));
  if (uGrain > .5) {
    gl_PointSize = uDpr * lens * (1. + 1.3 * a.w * a.w) * mix(1., .7, uSmall);
    light = (.12 + .75 * near * a.w) * (.55 + uLight * .5) + sound * .4;
  }
  vColour = vec4(colour, light * mix(.04, 1., shown) * mix(1., .62, uSmall));
}`

const FRAGMENT = `#version 300 es
precision mediump float;
in vec4 vColour; uniform highp float uGrain; out vec4 colour;
void main() {
  float a = clamp(vColour.a, 0., 1.);
  if (uGrain > .5) a *= smoothstep(.5, .1, length(gl_PointCoord - .5));
  vec3 lit = vColour.rgb * a;
  colour = vec4(lit, max(lit.r, max(lit.g, lit.b)));   // colour never exceeds coverage, or the browser drops it
}`

const STEEL = [.60, .67, .74], ION = [.24, .70, 1.], AMBER = [1., .56, .30], ASH = [.50, .52, .55]

export class Core {
  phase: Phase = 'idle'
  bands = new Float32Array(12)
  progress = 1
  /** Where the core lies, in CSS pixels. The page sets it, the core glides there. */
  place = { x: 0, y: 0, size: 200 }
  light: boolean
  private at = { x: 0, y: 0, size: 0 }
  private now: Pose = { ...POSES.asleep }
  private heard = new Float32Array(12)
  private lit = [...ION]
  private steel = [...ASH]
  private own: number[] = [...ION]
  private spin = 0
  private shown = 0
  private last = 0
  private born = 0
  private still = matchMedia('(prefers-reduced-motion:reduce)')
  private gl: WebGL2RenderingContext | null = null
  private at_: Record<string, WebGLUniformLocation | null> = {}
  private counts = { index: 0, grain: 0, first: 0, steps: 0, outer: 0 }
  private buffers: WebGLBuffer[] = []
  private box = ''
  private touched = performance.now()
  failed = false
  suspended = false

  constructor(private canvas: HTMLCanvasElement, light = false) {
    this.light = light
    canvas.addEventListener('webglcontextlost', e => { e.preventDefault(); this.gl = null })
    canvas.addEventListener('webglcontextrestored', () => this.build())
    this.build()
    for (const e of ['pointermove', 'keydown', 'wheel']) addEventListener(e, () => { this.touched = performance.now() }, { passive: true })
    // Between two pictures the page really rests. Asking for every frame of the screen would wake everything 60 to 240 times a second.
    const loop = (ms: number) => { const rest = this.frame(ms); rest > 20 ? setTimeout(() => requestAnimationFrame(loop), rest - 6) : requestAnimationFrame(loop) }
    requestAnimationFrame(loop)
  }

  /** The colour of the theme. */
  tint(c: number[]) { this.own = c; this.touched = performance.now() }
  setLight(on: boolean) { if (on !== this.light) { this.light = on; this.build() } }

  private build() {
    const gl = this.gl = this.canvas.getContext('webgl2', { alpha: true, antialias: true, premultipliedAlpha: true, powerPreference: 'low-power' })
    if (!gl) { this.failed = true; return }
    const program = gl.createProgram()!
    for (const [type, source] of [[gl.VERTEX_SHADER, VERTEX], [gl.FRAGMENT_SHADER, FRAGMENT]] as const) {
      const shader = gl.createShader(type)!
      gl.shaderSource(shader, source); gl.compileShader(shader)
      if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS) && !gl.isContextLost()) throw new Error(gl.getShaderInfoLog(shader) || 'shader')
      gl.attachShader(program, shader)
    }
    gl.linkProgram(program)
    if (!gl.getProgramParameter(program, gl.LINK_STATUS) && !gl.isContextLost()) throw new Error(gl.getProgramInfoLog(program) || 'link')
    gl.useProgram(program)
    this.at_ = {}
    for (const name of ['Res', 'Centre', 'Scale', 'Time', 'Spin', 'Dpr', 'Grain', 'Shown', 'Small', 'Open', 'Tube', 'Twist', 'Pitch', 'Tall', 'Pulse', 'Gather', 'Light', 'Voice', 'Tear', 'Bands', 'Steel', 'Lit'])
      this.at_[name] = gl.getUniformLocation(program, 'u' + name)
    const shells = this.light ? [64, 40] : [132, 92, 60], steps = this.light ? 72 : 128, grains = this.light ? 420 : 2100
    // At the size of a logo only a few strands of the outer shell can be told apart.
    const lines = shells.reduce((a, b) => a + b), data = new Float32Array((lines * steps + grains) * 4), index = new Uint32Array(lines * steps * 2)
    let seed = 11, v = 0, k = 0
    const random = () => (seed = seed * 16807 % 2147483647) / 2147483647
    shells.forEach((count, shell) => {
      for (let i = 0; i < count; i++) {
        const strand = i / count * Math.PI * 2, first = v, r = random()
        for (let j = 0; j < steps; j++, v++) {
          data.set([strand, j / steps, shell, r], v * 4)
          index[k++] = v; index[k++] = j === steps - 1 ? first : v + 1
        }
      }
    })
    const first = v
    for (let i = 0; i < grains; i++, v++) data.set([random() * Math.PI * 2, random(), Math.floor(random() * shells.length), random()], v * 4)
    this.buffers.forEach(b => gl.deleteBuffer(b))
    const points = gl.createBuffer()!, order = gl.createBuffer()!
    this.buffers = [points, order]
    gl.bindBuffer(gl.ARRAY_BUFFER, points); gl.bufferData(gl.ARRAY_BUFFER, data, gl.STATIC_DRAW)
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, order); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, index, gl.STATIC_DRAW)
    gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 4, gl.FLOAT, false, 0, 0)
    gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE)
    this.counts = { index: k, grain: grains, first, steps, outer: shells[0] }
  }

  /** Draws one picture and says how many milliseconds may pass until the next. */
  private frame(ms: number): number {
    const gl = this.gl, still = this.still.matches
    if (!gl || document.hidden || this.suspended) return 160
    const calm = this.phase === 'idle' || this.phase === 'asleep'
    const settled = Math.abs(this.at.x - this.place.x) + Math.abs(this.at.y - this.place.y) + Math.abs(this.at.size - this.place.size) < 1.5 && !!this.born && ms - this.born > 2600
    const away = ms - this.touched > 40_000 || !document.hasFocus()      // nobody is looking closely
    const pause = still ? 250 : !settled ? 12 : away && calm ? 110 : this.place.size < 40 ? calm || this.phase === 'loading' ? 200 : 50 : this.light ? 45 : calm || this.phase === 'loading' ? 40 : 15
    if (ms - this.last < pause - 5) return pause - (ms - this.last)
    const dt = Math.min(.1, (ms - (this.last || ms - 16)) / 1000)
    this.last = ms
    if (!this.born) { this.born = ms; Object.assign(this.at, this.place) }
    const ease = still ? 1 : 1 - Math.exp(-dt * 4.2), glide = still ? 1 : 1 - Math.exp(-dt * 6.5)
    const goal = POSES[this.phase]
    for (const key in goal) this.now[key as keyof Pose] += (goal[key as keyof Pose] - this.now[key as keyof Pose]) * ease
    for (const key of ['x', 'y', 'size'] as const) this.at[key] += (this.place[key] - this.at[key]) * glide
    this.spin += dt * this.now.spin * (still ? 0 : 1)
    const target = this.phase === 'loading' ? this.progress : 1
    this.shown += (target - this.shown) * (still ? 1 : 1 - Math.exp(-dt * 2.6))
    for (let i = 0; i < 12; i++) this.heard[i] += (this.bands[i] - this.heard[i]) * (1 - Math.exp(-dt * (this.bands[i] > this.heard[i] ? 26 : 7)))
    const lit = this.phase === 'error' ? AMBER : this.phase === 'asleep' ? ASH : this.own, steel = this.phase === 'asleep' ? ASH : STEEL
    for (let i = 0; i < 3; i++) { this.lit[i] += (lit[i] - this.lit[i]) * ease; this.steel[i] += (steel[i] - this.steel[i]) * ease }

    const dpr = Math.min(devicePixelRatio || 1, this.light ? 1 : 2), w = innerWidth, h = innerHeight
    // At rest only the square around the core is a canvas. Otherwise the whole window would be put together anew for every picture.
    const r = settled ? Math.ceil(this.place.size * 2.7 + 12) : 0, left = settled ? Math.max(0, Math.floor(this.place.x - r)) : 0, top = settled ? Math.max(0, Math.floor(this.place.y - r)) : 0
    const wide = settled ? Math.min(w, Math.ceil(this.place.x + r)) - left : w, tall = settled ? Math.min(h, Math.ceil(this.place.y + r)) - top : h, box = [left, top, wide, tall, dpr].join()
    if (this.box !== box) {
      this.box = box; this.canvas.width = Math.round(wide * dpr); this.canvas.height = Math.round(tall * dpr)
      Object.assign(this.canvas.style, { left: left + 'px', top: top + 'px', width: wide + 'px', height: tall + 'px', right: 'auto', bottom: 'auto' })
    }
    gl.viewport(0, 0, this.canvas.width, this.canvas.height)
    gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT)
    const u = this.at_, n = this.now, set = (name: string, value: number) => gl.uniform1f(u[name], value)
    gl.uniform2f(u.Res, wide, tall); gl.uniform2f(u.Centre, this.at.x - left, this.at.y - top)
    set('Scale', this.at.size); set('Time', still ? 0 : ms / 1000); set('Spin', this.spin); set('Dpr', dpr); set('Shown', this.shown)
    const small = Math.max(0, Math.min(1, (90 - this.at.size) / 60))
    set('Small', small)
    set('Open', n.open); set('Tube', n.tube); set('Twist', n.twist); set('Pitch', n.pitch); set('Tall', n.tall); set('Pulse', n.pulse)
    set('Gather', n.gather); set('Light', n.light); set('Voice', n.voice); set('Tear', n.tear)
    gl.uniform1fv(u.Bands, this.heard); gl.uniform3fv(u.Steel, this.steel); gl.uniform3fv(u.Lit, this.lit)
    set('Grain', 0)
    if (small < .6) gl.drawElements(gl.LINES, this.counts.index, gl.UNSIGNED_INT, 0)
    else for (let s = 0; s < this.counts.outer; s += this.light ? 3 : 6) gl.drawElements(gl.LINES, this.counts.steps * 2, gl.UNSIGNED_INT, s * this.counts.steps * 8)
    if (small < .6) { set('Grain', 1); gl.drawArrays(gl.POINTS, this.counts.first, this.counts.grain) }
    return pause
  }
}
