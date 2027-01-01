// Cards in a conversation. One purpose each, and the words around them make sense without them.
import { Files } from './files'
import { signal } from '@preact/signals'
import { useEffect, useMemo, useRef, useState } from 'preact/hooks'
import { call } from './bridge'
import { Surface } from './a2ui'
import { compile, nice } from './maths'
import { Stage } from './stage'
import { act, go, live, tell } from './store'
import { Agenda } from './pages/calendar'
import { Button, complain, Icon, IconButton, Over, Range } from './ui'

const ROW = ['#58c0ff', '#ffb067', '#7fcf8a', '#a48bff']
export const Frame = ({ title, children, tools, wide }: any) => <section class={'card ' + (wide ? 'wide' : '') + (title || tools ? '' : ' bare')}><header><h3 class="grow cut">{title}</h3>{tools}</header>{children}</section>

function Sliders({ c }: { c: any }) {
  const [v, set] = useState<Record<string, number>>(() => Object.fromEntries(c.variables.map((x: any) => [x.name, x.value])))
  const made = useMemo(() => { const one = (f: string) => { try { return compile(f) } catch { return () => NaN } }; return { results: c.results.map((r: any) => one(r.formula)), plot: c.plot.y ? one(c.plot.y) : null } }, [c])
  const x = c.variables.find((q: any) => q.name === c.plot.x), W = 560, H = 190
  const curve = useMemo(() => { if (!made.plot || !x) return null; const p = [...Array(121)].map((_, i) => { const a = x.min + (x.max - x.min) * i / 120; return [a, made.plot!({ ...v, [x.name]: a })] }).filter(q => isFinite(q[1])); if (p.length < 2) return null; const lo = Math.min(0, ...p.map(q => q[1])), hi = Math.max(...p.map(q => q[1])) || 1; return { p, lo, hi } }, [v, c])
  const px = (a: number) => 46 + (a - x.min) / (x.max - x.min) * (W - 60), py = (b: number) => H - 24 - (b - curve!.lo) / ((curve!.hi - curve!.lo) || 1) * (H - 40)
  const step = (q: any) => { const s = (q.max - q.min) / 200, m = 10 ** Math.floor(Math.log10(s)); return s / m > 5 ? 10 * m : s / m > 2 ? 5 * m : s / m > 1 ? 2 * m : m }
  return <Frame title={c.title}><div class="results">{c.results.map((r: any, i: number) => <div key={i}><b class="mono">{nice(made.results[i](v))}</b><span>{r.unit}</span><small>{r.label}</small></div>)}</div>
    {curve && <svg class="plot" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={c.title}>{[0, .5, 1].map(k => <g key={k}><line x1="46" x2={W - 14} y1={py(curve.lo + (curve.hi - curve.lo) * k)} y2={py(curve.lo + (curve.hi - curve.lo) * k)} class="grid" /><text x="40" y={py(curve.lo + (curve.hi - curve.lo) * k) + 3.5} text-anchor="end">{nice(curve.lo + (curve.hi - curve.lo) * k)}</text></g>)}
      <path d={curve.p.map((q, i) => (i ? 'L' : 'M') + px(q[0]).toFixed(1) + ' ' + py(q[1]).toFixed(1)).join('')} class="curve" /><line x1={px(v[x.name])} x2={px(v[x.name])} y1="10" y2={H - 24} class="here" /><circle cx={px(v[x.name])} cy={py(made.plot!(v))} r="5" class="bead" /><text x={W - 14} y={H - 6} text-anchor="end">{x.label}</text></svg>}
    <div class="slides">{c.variables.map((q: any) => <label key={q.name}><span class="grow">{q.label}</span><Range label={q.label} min={q.min} max={q.max} step={step(q)} value={v[q.name]} live={n => set({ ...v, [q.name]: n })} change={n => set({ ...v, [q.name]: n })} /><b class="mono">{nice(v[q.name])} {q.unit}</b></label>)}</div></Frame>
}
function Chart({ c }: { c: any }) {
  const [at, point] = useState<number | null>(null), W = 560, H = 230, L = 52, all = c.series.flatMap((s: any) => s.values), hi = Math.max(0, ...all) || 1, lo = Math.min(0, ...all), n = c.labels.length
  const y = (v: number) => H - 34 - (v - lo) / (hi - lo) * (H - 56), slot = (W - L - 10) / n, x = (i: number) => L + slot * (i + .5)
  if (c.kind === 'pie') {
    const v = c.series[0].values, sum = v.reduce((a: number, b: number) => a + b, 0); let a = -Math.PI / 2
    const P = [...ROW, '#ff7d6b', '#c9ced4', '#5f8f9f', '#d9c48f']
    return <Frame title={c.title}><div class="pie"><svg viewBox="-104 -104 208 208" role="img" aria-label={c.title}>{v.map((q: number, i: number) => { const s = q / sum * Math.PI * 2, b = a + s, big = s > Math.PI ? 1 : 0, r = at === i ? 103 : 98, d = s > 6.28 ? `M0 ${-r}A${r} ${r} 0 1 1 -.01 ${-r}Z` : `M${Math.cos(a) * 62} ${Math.sin(a) * 62}L${Math.cos(a) * r} ${Math.sin(a) * r}A${r} ${r} 0 ${big} 1 ${Math.cos(b) * r} ${Math.sin(b) * r}L${Math.cos(b) * 62} ${Math.sin(b) * 62}A62 62 0 ${big} 0 ${Math.cos(a) * 62} ${Math.sin(a) * 62}Z`; a = b; return <path key={i} d={d} fill={P[i]} stroke="#111316" stroke-width="2" onMouseEnter={() => point(i)} onMouseLeave={() => point(null)} /> })}<text y="6" text-anchor="middle" class="mid">{at === null ? nice(sum) : Math.round(100 * v[at] / sum) + '%'}</text></svg>
      <div class="legend">{c.labels.map((l: string, i: number) => <div key={i} class={at === i ? 'on' : ''} onMouseEnter={() => point(i)} onMouseLeave={() => point(null)}><i style={{ background: P[i] }} /><span class="grow">{l}</span><b class="mono">{nice(v[i])} {c.unit}</b></div>)}</div></div></Frame>
  }
  return <Frame title={c.title}><svg class="plot" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={c.title} onMouseLeave={() => point(null)}>{[0, .25, .5, .75, 1].map(k => { const v = lo + (hi - lo) * k; return <g key={k}><line x1={L} x2={W - 8} y1={y(v)} y2={y(v)} class="grid" /><text x={L - 7} y={y(v) + 3.5} text-anchor="end">{nice(v)}</text></g> })}
    {c.kind === 'bar' ? c.series.map((s: any, k: number) => s.values.map((v: number, i: number) => { const w = Math.min(46, slot * .7 / c.series.length); return <rect key={k + ' ' + i} x={x(i) + (k - c.series.length / 2) * w + 1} width={w - 2} y={Math.min(y(v), y(0))} height={Math.max(1.5, Math.abs(y(v) - y(0)))} rx="3" fill={ROW[k]} opacity={at === null || at === i ? 1 : .4} /> })) : c.series.map((s: any, k: number) => <g key={k}><path d={s.values.map((v: number, i: number) => (i ? 'L' : 'M') + x(i) + ' ' + y(v)).join('')} fill="none" stroke={ROW[k]} stroke-width="2.2" stroke-linejoin="round" />{s.values.map((v: number, i: number) => <circle key={i} cx={x(i)} cy={y(v)} r={at === i ? 5 : 3} fill={ROW[k]} />)}</g>)}
    {c.labels.map((l: string, i: number) => (n <= 8 || i % Math.ceil(n / 8) === 0) && <text key={i} x={x(i)} y={H - 14} text-anchor="middle" class={at === i ? 'on' : ''}>{l.length > slot / 6 ? l.slice(0, Math.max(3, slot / 6)) + '…' : l}</text>)}{c.labels.map((_: string, i: number) => <rect key={i} x={x(i) - slot / 2} y="0" width={slot} height={H} fill="transparent" onMouseEnter={() => point(i)} />)}</svg>
    <div class="legend flat">{at !== null && <span>{c.labels[at]}</span>}{c.series.map((s: any, k: number) => <div key={k}><i style={{ background: ROW[k] }} /><span>{s.name}</span>{at !== null && <b class="mono">{nice(s.values[at])} {c.unit}</b>}</div>)}</div></Frame>
}
/** Cleaned twice: in Python when it was drawn, and here before it is shown. */
const drawn = (svg: string) => { const d = new DOMParser().parseFromString(svg, 'image/svg+xml').documentElement; if (d.nodeName !== 'svg') return ''; d.querySelectorAll('*').forEach(e => { if (/script|foreign|image|^a$|use|style|animate|set/i.test(e.nodeName)) e.remove(); else for (const a of [...e.attributes]) if (/^on|href|style/i.test(a.name) || /url\((?!#)/i.test(a.value)) e.removeAttribute(a.name) }); return d.outerHTML }
function Drawing({ c }: { c: any }) {
  const svg = useMemo(() => drawn(c.svg ?? ''), [c.svg])
  return svg ? <section class="card"><div class="sketch" dangerouslySetInnerHTML={{ __html: svg }} /></section> : null
}
/** Questions with buttons. One question answers at once, several are sent together. */
function Questions({ c, used }: { c: any; used?: boolean }) {
  const [picked, pick] = useState<Record<number, string[]>>({}), [sent, send] = useState(!!used), one = c.questions.length === 1 && !c.questions[0].several
  const finish = (p: Record<number, string[]>) => { send(true); tell(one ? p[0][0] : c.questions.map((q: any, i: number) => `${q.ask} ${(p[i] ?? []).join(', ') || '–'}`).join('\n')) }
  const choose = (i: number, o: string, several: boolean) => { if (sent) return; const now = picked[i] ?? [], next = { ...picked, [i]: several ? now.includes(o) ? now.filter(x => x !== o) : [...now, o] : [o] }; pick(next); if (one) finish(next) }
  return <Frame title={c.title}><div class={'asks ' + (sent ? 'sent' : '')}>{c.questions.map((q: any, i: number) => <fieldset key={i} disabled={sent}><legend>{q.ask}{q.several && <small>several possible</small>}</legend><div class="chips">{q.options.map((o: string) => <button type="button" key={o} aria-pressed={(picked[i] ?? []).includes(o)} onClick={() => choose(i, o, q.several)}>{o}</button>)}</div></fieldset>)}
    {!one && !sent && <Button kind="main" disabled={!c.questions.some((_: any, i: number) => picked[i]?.length)} onClick={() => finish(picked)}>Answer</Button>}</div></Frame>
}
/** Songs and moods to change to. Works for as long as something plays. */
function Tune({ c }: { c: any }) {
  const s = live.value, on = s.track && s.track === c.track, go2 = (m: string) => call('app.mood', { mood: m }).catch(complain)
  return <Frame title={on ? 'Playing now' : 'Played'}><div class="tune"><div class="grow"><b class="cut">{c.track}</b><span class="cut">{c.artist}</span></div>{on && <><IconButton icon={s.play === 'Pause' ? 'pause' : 'play'} label={s.play} onClick={() => act('toggle')} /><IconButton icon="next" label="Another one" onClick={() => act('next')} /><IconButton icon="heart" label="I like it" aria-pressed={s.saved} fill={s.saved} onClick={() => act('save')} /><IconButton icon="no" label="Not for me" onClick={() => act('reject')} /></>}</div>
    <div class="chips">{c.options.map((o: string) => <button type="button" key={o} aria-pressed={o === c.wish} onClick={() => go2(o)}>{o}</button>)}</div></Frame>
}

// --- 3D

function Shelf({ close, pick }: { close: () => void; pick: (m: any) => void }) {
  const [all, load] = useState<any[]>([]), [q, find] = useState('')
  useEffect(() => { call('app.models3d').then(load).catch(complain) }, [])
  const shown = all.filter(m => m.name.includes(q.toLowerCase().trim()))
  return <Over close={close} label="3D models" class="shelf"><div class="row"><h2 class="grow" style="margin:0">3D models</h2><IconButton icon="x" label="Close" onClick={close} /></div><p class="dim" style="font-size:13px;margin:4px 0 12px">{all.length} things, fetched when you look at them and deleted an hour later. For molecules just ask.</p>
    <input class="field" placeholder="Search" aria-label="Search 3D models" value={q} onInput={e => find(e.currentTarget.value)} /><div class="chips">{shown.map(m => <button type="button" key={m.id} onClick={() => pick(m)}>{m.name}</button>)}</div>{all.length > 0 && !shown.length && <p class="dim" style="padding:20px 0">Not in the collection.</p>}</Over>
}
function Model({ c }: { c: any }) {
  const [m, swap] = useState(c), [shelf, open] = useState(false), [large, grow] = useState(false)
  const credit = m.by === 'Jarvis' ? 'Built by Jarvis' : m.by + (m.licence ? ', ' + m.licence : '')
  return <Frame title={m.exact === false && m.wanted ? `${m.name}, the closest to “${m.wanted}”` : m.name} tools={<><IconButton icon="models" label="Other models" onClick={() => open(true)} /><IconButton icon="max" label="Larger" onClick={() => grow(true)} /></>}>
    {!large && <Stage id={m.id} />}<small class="credit">{credit}</small>
    {shelf && <Shelf close={() => open(false)} pick={x => { open(false); call('app.card3d', { id: x.id }).then(swap).catch(complain) }} />}{large && <Over close={() => grow(false)} label={m.name} class="huge"><div class="row"><h2 class="grow" style="margin:0;text-transform:capitalize">{m.name}</h2><IconButton icon="x" label="Close" onClick={() => grow(false)} /></div><Stage id={m.id} class="big" /></Over>}</Frame>
}
const open = (address: string) => call('app.browse', { address }).catch(complain)
function Photo({ id, alt, class: more, wide, tall }: { id: string; alt: string; class?: string; wide?: number; tall?: number }) {
  const [src, set] = useState(''), [gone, lost] = useState(false)
  useEffect(() => { let here = true; call('app.photo', { id }).then(d => here && set('data:image/jpeg;base64,' + d)).catch(() => here && lost(true)); return () => { here = false } }, [id])
  return <span class={'f-photo ' + (more ?? '')} style={wide ? { aspectRatio: `${wide}/${tall}` } : undefined}>{src ? <img src={src} alt={alt} draggable={false} /> : gone ? <small class="dim">No longer kept</small> : null}</span>
}
/** Real pictures from the net: the first one large, the others beneath it. */
function Photos({ c }: { c: any }) {
  const [at, go] = useState(0), [large, grow] = useState(false), p = c.items[Math.min(at, c.items.length - 1)], from = [p.by, p.licence].filter(Boolean).join(', ')
  const line = <div class="row f-line"><button type="button" class="link cut grow" title={p.url} onClick={() => open(p.url)}>{p.title}{from && <small>{from}</small>}</button><IconButton icon="max" label="Larger" onClick={() => grow(true)} /></div>
  return <section class="card f-card"><button type="button" class="f-big" aria-label="Larger" onClick={() => grow(true)}><Photo key={p.id} id={p.id} alt={p.title} wide={Math.max(p.wide, p.tall * .8)} tall={p.tall} /></button>{line}
    {c.items.length > 1 && <div class="f-strip">{c.items.map((x: any, i: number) => <button type="button" key={x.id} aria-label={x.title} aria-pressed={i === at} onClick={() => go(i)}><Photo id={x.id} alt="" /></button>)}</div>}
    {large && <Over close={() => grow(false)} label={p.title} class="huge"><div class="row"><h2 class="grow cut" style="margin:0">{p.title}</h2><IconButton icon="x" label="Close" onClick={() => grow(false)} /></div><Photo id={p.id} alt={p.title} class="f-full" /><small class="credit">{from}</small></Over>}</section>
}
/** Only one foreign 3D player runs at a time, and only while it can be seen. Each of them takes a good part of the graphics card. */
const playing = signal('')
function Sketch({ c }: { c: any }) {
  const me = useMemo(() => c.items[0].uid + Math.random(), [c]), [at, go] = useState(0), [large, grow] = useState(false), box = useRef<HTMLDivElement>(null), m = c.items[at], on = playing.value === me
  useEffect(() => { playing.value = me; return () => { if (playing.value === me) playing.value = '' } }, [me])
  useEffect(() => { let t = 0; const eye = new IntersectionObserver(e => { clearTimeout(t); if (!e[0].isIntersecting) t = window.setTimeout(() => { if (playing.value === me) playing.value = '' }, 6000) }); eye.observe(box.current!); return () => { eye.disconnect(); clearTimeout(t) } }, [me])
  const turn = (d: number) => { go((at + d + c.items.length) % c.items.length); playing.value = me }
  const player = <iframe key={m.uid} title={m.name} sandbox="allow-scripts allow-same-origin" allow="autoplay; fullscreen" referrerpolicy="no-referrer" src={`https://sketchfab.com/models/${m.uid}/embed?autostart=1&autospin=0&dnt=1&ui_theme=dark&ui_infos=0&ui_stop=0&ui_inspector=0&ui_help=0&ui_settings=0&ui_vr=0&ui_ar=0&ui_annotations=0&ui_watermark=0&ui_hint=0`} />
  return <section class="card f-card"><div ref={box} class="f-player">{on && !large ? player : <button type="button" onClick={() => { playing.value = me }}><Icon name="models" /><span>{large ? '' : 'Show again'}</span></button>}</div>
    <div class="row f-line"><button type="button" class="link cut grow" title={m.name} onClick={() => open(m.url)}>{m.by}</button>{c.items.length > 1 && <><IconButton icon="back" label="Previous" onClick={() => turn(-1)} /><small class="mono dim">{at + 1} / {c.items.length}</small><IconButton icon="next" label="Next" onClick={() => turn(1)} /></>}<IconButton icon="max" label="Larger" onClick={() => { playing.value = me; grow(true) }} /></div>
    {large && <Over close={() => grow(false)} label={m.name} class="huge"><div class="row"><h2 class="grow cut" style="margin:0">{m.name}</h2><IconButton icon="x" label="Close" onClick={() => grow(false)} /></div><div class="f-player f-full">{player}</div></Over>}</section>
}
/** Shown as a picture file, so nothing inside it could run even if it tried. */
function Picture({ c }: { c: any }) {
  const src = useMemo(() => 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(c.svg ?? ''), [c.svg])
  return <section class="card bare"><img class="scene" src={src} alt="" draggable={false} /></section>
}
function Collection({ c }: { c: any }) {
  const [all, load] = useState<any[]>([]), [q, find] = useState(''), [one, pick] = useState<any>(null)
  useEffect(() => { call('app.models3d').then(load).catch(complain) }, [])
  const shown = all.filter(m => m.name.includes(q.toLowerCase().trim()))
  return <Frame title="3D collection" tools={<small class="dim">{c.count} things</small>}>{one && <div style="margin-bottom:14px"><Stage key={one.id} id={one.id} /><small class="credit">{one.name}, {one.by === 'Jarvis' ? 'built by Jarvis' : one.by}</small></div>}
    <input class="field" placeholder="Search" aria-label="Search 3D models" value={q} onInput={e => find(e.currentTarget.value)} /><div class="chips shelfin">{shown.map(m => <button type="button" key={m.id} aria-pressed={one?.id === m.id} onClick={() => call('app.card3d', { id: m.id }).then(pick).catch(complain)}>{m.name}</button>)}</div></Frame>
}
function Days({ c }: { c: any }) {
  return <Frame title={c.title || 'Calendar'} tools={<IconButton icon="out" label="Open the calendar" onClick={() => go('calendar')} />}><Agenda first={c.first} last={c.last} />{!!c.say?.length && <div class="chips">{c.say.map((s: string) => <button type="button" key={s} onClick={() => tell(s)}>{s}</button>)}</div>}</Frame>
}
const DRAW = { chart: (c: any) => <Chart c={c} />, model: (c: any) => <Model c={c} /> }
export function Card({ c, used }: { c: any; used?: boolean }) {
  if (c.type === 'sliders') return <Sliders c={c} />
  if (c.type === 'chart') return <Chart c={c} />
  if (c.type === 'drawing') return <Drawing c={c} />
  if (c.type === 'questions') return <Questions c={c} used={used} />
  if (c.type === 'music') return <Tune c={c} />
  if (c.type === 'model_3d') return <Model c={c} />
  if (c.type === 'calendar') return <Days c={c} />
  if (c.type === 'photos') return <Photos c={c} />
  if (c.type === 'files') return <Files c={c} />
  if (c.type === 'sketch') return <Sketch c={c} />
  if (c.type === 'picture') return <Picture c={c} />
  if (c.type === 'collection_3d') return <Collection c={c} />
  if (c.type === 'tool') return <section class="card"><Surface message={c.a2ui} id={c.id} draw={DRAW} /></section>
  return null
}
