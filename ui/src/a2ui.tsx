// Draws the small tools Jarvis builds. They come as A2UI 1.0 messages (a2ui.org) that use his own catalogue, see musicle/runtime/a2ui.py.
// A tool is only data: parts from this file, values, and sums from a fixed list. It cannot run code, load anything or open an address.
import { createContext } from 'preact'
import { useContext, useEffect, useMemo, useRef, useState } from 'preact/hooks'
import { nice } from './maths'
import { call } from './bridge'
import { tell } from './store'
import { Button, Icon, IconButton, Range } from './ui'

type Any = any
type Scope = { path: string; index: number } | null
/** Values live outside the page, so a timer runs on and ticks stay when another page is opened. */
const kept = new Map<string, Any>()
const at = (data: Any, path: string) => path.split('/').filter(Boolean).reduce((a, k) => a?.[k], data)
const full = (path: string, scope: Scope) => path.startsWith('/') || !scope ? path : `${scope.path}/${path}`
const put = (data: Any, path: string, value: Any): Any => { const go = (a: Any, keys: string[]): Any => { if (!keys.length) return value; const [k, ...rest] = keys, copy = Array.isArray(a) ? [...a] : { ...(a ?? {}) }; copy[k] = go(copy[k], rest); return copy }; return go(data, path.split('/').filter(k => k && k !== '__proto__' && k !== 'constructor' && k !== 'prototype')) }
const num = (v: Any) => typeof v === 'number' ? v : typeof v === 'boolean' ? +v : v === '' || v == null ? 0 : parseFloat(String(v).replace(/\s/g, '').replace(',', '.'))
const text = (v: Any): string => typeof v === 'number' ? nice(v) : v == null ? '' : Array.isArray(v) ? v.map(text).join(', ') : typeof v === 'object' ? '' : typeof v === 'boolean' ? v ? 'Yes' : 'No' : String(v)
const same = (a: Any, b: Any) => { const one = (x: Any) => Array.isArray(x) && x.length === 1 ? x[0] : x; a = one(a); b = one(b); return typeof a === 'number' || typeof b === 'number' ? num(a) === num(b) : a === b }
const flat = (v: Any[]) => (v.length === 1 && Array.isArray(v[0]) ? v[0] : v).map(num)
const MATH: Record<string, (a: Any, b: Any) => Any> = {
  '+': (a, b) => typeof a === 'string' && isNaN(num(a)) || typeof b === 'string' && isNaN(num(b)) ? text(a) + text(b) : num(a) + num(b), '-': (a, b) => num(a) - num(b), '*': (a, b) => num(a) * num(b), '/': (a, b) => num(a) / num(b), '%': (a, b) => num(a) % num(b), '^': (a, b) => num(a) ** num(b),
  '==': same, '!=': (a, b) => !same(a, b), '<': (a, b) => num(a) < num(b), '>': (a, b) => num(a) > num(b), '<=': (a, b) => num(a) <= num(b), '>=': (a, b) => num(a) >= num(b)
}
const CALL: Record<string, (v: Any[]) => Any> = {
  round: ([a, d]) => { const m = 10 ** (d ?? 0); return Math.round(num(a) * m) / m }, min: v => Math.min(...flat(v)), max: v => Math.max(...flat(v)), count: ([a]) => a?.length ?? 0,
  sum: ([a, field]) => (Array.isArray(a) ? a : [a]).reduce((s: number, x: Any) => s + num(typeof field === 'string' ? x?.[field] : x), 0), sqrt: ([a]) => Math.sqrt(num(a)), abs: ([a]) => Math.abs(num(a)), sin: ([a]) => Math.sin(num(a)), cos: ([a]) => Math.cos(num(a)), tan: ([a]) => Math.tan(num(a)),
  log: ([a]) => Math.log10(num(a)), ln: ([a]) => Math.log(num(a)), exp: ([a]) => Math.exp(num(a)), floor: ([a]) => Math.floor(num(a)), ceil: ([a]) => Math.ceil(num(a)), not: ([a]) => !a, and: v => v.flat().every(Boolean), or: v => v.flat().some(Boolean),
  random: ([a, b]) => b === undefined ? Math.floor(Math.random() * num(a)) + 1 : Math.floor(Math.random() * (num(b) - num(a) + 1)) + num(a), contains: ([a, b]) => Array.isArray(a) ? a.some(x => same(x, b)) : String(a ?? '').includes(String(b)),
  clock: ([a]) => { const m = Math.round((num(a) % 24 + 24) % 24 * 60) % 1440; return isFinite(m) ? `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}` : '–' },
  formatNumber: ([a, d]) => num(a).toLocaleString('en-GB', { maximumFractionDigits: Math.min(8, d ?? 2) }), formatCurrency: ([a, c]) => { try { return num(a).toLocaleString('en-GB', { style: 'currency', currency: c ?? 'EUR' }) } catch { return nice(num(a)) + ' ' + text(c) } }
}
function value(v: Any, data: Any, scope: Scope = null, x?: number): Any {
  if (Array.isArray(v)) return v.map(o => value(o, data, scope, x))
  if (!v || typeof v !== 'object') return v
  if ('@path' in v) return at(data, full(v['@path'], scope))
  const call = v['@call'], a = v.args ?? {}, go = (o: Any) => value(o, data, scope, x)
  if (!call) return Object.fromEntries(Object.entries(v).map(([k, o]) => [k, go(o)]))
  if (call === 'x') return x
  if (call === '@index') return scope?.index ?? 0
  if (call === 'formatString') return a.parts.map((p: Any) => text(go(p))).join('')
  if (call === 'math') return a.op === '&&' ? go(a.a) && go(a.b) : a.op === '||' ? go(a.a) || go(a.b) : MATH[a.op]?.(go(a.a), go(a.b))
  if (call === 'if') return go(a.values[0]) ? go(a.values[1]) : go(a.values[2])
  if (call === 'pick') { const [o, k] = a.values.map(go); return o != null && Object.prototype.hasOwnProperty.call(Object(o), k) ? o[k] : undefined }
  return Object.prototype.hasOwnProperty.call(CALL, call) ? CALL[call](a.values.map(go)) : undefined
}

type Tool = { id: string; parts: Record<string, Any>; data: Any; set: (path: string, v: Any) => void; run: (action: Any, scope: Scope) => void; draw: Draw }
/** Charts and models are drawn by the cards that already exist. */
export type Draw = { chart: (c: Any) => Any; model: (c: Any) => Any }
const Now = createContext<Tool>(null as Any)
const FLEX: Record<string, string> = { spaceBetween: 'space-between', spaceAround: 'space-around', spaceEvenly: 'space-evenly', start: 'flex-start', end: 'flex-end', center: 'center', stretch: 'stretch' }

function Part({ id, scope }: { id: string; scope: Scope }) {
  const t = useContext(Now), p = t.parts[id]
  if (!p) return null
  const v = (k: string) => value(p[k], t.data, scope), kids = (list: Any) => Array.isArray(list) ? list.map((c: string, i: number) => <Part key={c + i} id={c} scope={scope} />) : (v2(list) ?? []).map((_: Any, i: number) => <Part key={i} id={list.componentId} scope={{ path: `${full(list.path, scope)}/${i}`, index: i }} />), v2 = (l: Any) => at(t.data, full(l.path, scope))
  const bound = p.value?.['@path'] ? full(p.value['@path'], scope) : '', change = (n: Any) => t.set(bound, n), mine = `/_${id}${scope ? '_' + scope.index : ''}`
  switch (p.component) {
    case 'Column': case 'List': return <div class={'a-col ' + (p.direction === 'horizontal' ? 'a-row' : '')} style={{ alignItems: FLEX[p.align] }}>{kids(p.children)}</div>
    case 'Row': return <div class="a-row" style={{ justifyContent: FLEX[p.justify], alignItems: FLEX[p.align] }}>{kids(p.children)}</div>
    case 'Card': return <div class="a-card"><Part id={p.child} scope={scope} /></div>
    case 'Divider': return <hr class="a-line" />
    case 'Show': return v('when') ? <Part id={p.child} scope={scope} /> : null
    case 'Tabs': { const on = Math.min(at(t.data, mine) ?? 0, p.tabs.length - 1); return <div class="a-tabs"><div class="seg" role="tablist">{p.tabs.map((x: Any, i: number) => <button type="button" role="tab" key={i} aria-selected={i === on} aria-pressed={i === on} onClick={() => t.set(mine, i)}>{text(value(x.label, t.data, scope))}</button>)}</div><Part key={on} id={p.tabs[on].child} scope={scope} /></div> }
    case 'Text': { const s = text(v('text')), head = s.match(/^#{1,4}\s+/); return head || p.variant === 'title' ? <h4 class="a-title">{s.slice(head?.[0].length ?? 0)}</h4> : <p class={p.variant === 'caption' ? 'a-small' : ''}>{s}</p> }
    case 'Number': { const n = v('value'); return <div class="a-num"><small>{text(v('label'))}</small><b class="mono">{typeof n === 'number' && p.decimals != null && isFinite(n) ? n.toLocaleString('en-GB', { minimumFractionDigits: Math.min(6, p.decimals), maximumFractionDigits: Math.min(6, p.decimals) }) : text(n)}</b><span>{text(v('unit'))}</span></div> }
    case 'Progress': { const max = num(v('max') ?? 100) || 1, n = num(v('value')); return <div class="a-bar" role="progressbar" aria-valuenow={n} aria-valuemax={max}><span>{text(v('label'))}</span><b class="mono">{nice(n)} / {nice(max)}</b><i><em style={{ width: Math.max(0, Math.min(100, 100 * n / max)) + '%' }} /></i></div> }
    case 'Table': return <div class="a-scroll"><table>{!!v('columns')?.length && <thead><tr>{v('columns').map((c: Any, i: number) => <th key={i}>{text(c)}</th>)}</tr></thead>}<tbody>{(v('rows') ?? []).map((r: Any, i: number) => <tr key={i}>{(Array.isArray(r) ? r : Object.values(r ?? {})).map((c: Any, k: number) => <td key={k}>{text(c)}</td>)}</tr>)}</tbody></table></div>
    case 'Chart': return t.draw.chart({ title: '', kind: p.kind, unit: text(v('unit')), labels: (v('labels') ?? []).map(text), series: p.series.slice(0, 4).map((s: Any) => ({ name: text(value(s.name, t.data, scope)), values: (value(s.values, t.data, scope) ?? []).map((n: Any) => { const q = num(n); return isFinite(q) ? p.kind === 'pie' ? Math.max(0, q) : q : 0 }) })) })
    case 'Plot': return <Plot p={p} v={v} scope={scope} />
    case 'Slider': { const now = num(v('value')), step = p.steps > 1 ? (p.max - p.min) / p.steps : 0, s = (p.max - p.min) / 200, m = 10 ** Math.floor(Math.log10(s)), own = s / m > 5 ? 10 * m : s / m > 2 ? 5 * m : s / m > 1 ? 2 * m : m, whole = Number.isInteger(p.min) && Number.isInteger(p.max) && Number.isInteger(at(t.parts.__start, bound) ?? .5); return <label class="a-slide"><span>{text(v('label'))}</span><Range label={text(v('label'))} min={p.min} max={p.max} step={whole ? Math.max(1, Math.round(own)) : step && step < own ? step : own} value={now} live={change} change={change} /><b class="mono">{nice(now)}</b></label> }
    case 'TextField': return <label class="a-field"><span>{text(v('label'))}</span>{p.variant === 'longText' ? <textarea class="field" rows={3} value={v('value') ?? ''} placeholder={text(v('placeholder'))} onInput={e => change(e.currentTarget.value)} /> : <input class="field" inputMode={p.variant === 'number' ? 'decimal' : undefined} value={v('value') ?? ''} placeholder={text(v('placeholder'))} onInput={e => change(e.currentTarget.value)} />}</label>
    case 'CheckBox': return <Tick on={!!v('value')} change={change}>{text(v('label'))}</Tick>
    case 'ChoicePicker': { const now = v('value'), many = p.variant === 'multipleSelection', has = (o: Any) => Array.isArray(now) ? now.some(x => same(x, o)) : same(now, o); return <fieldset class="a-pick"><legend>{text(v('label'))}</legend><div class="chips">{p.options.map((o: Any) => <button type="button" key={o.value} aria-pressed={has(o.value)} onClick={() => change(many ? has(o.value) ? now.filter((x: Any) => !same(x, o.value)) : [...(Array.isArray(now) ? now : []), o.value] : Array.isArray(now) ? [o.value] : o.value)}>{text(o.label)}</button>)}</div></fieldset> }
    case 'Button': return <button type="button" class={'btn ' + (p.variant === 'primary' ? 'main' : p.variant === 'borderless' ? 'plain' : '')} onClick={() => t.run(p.action, scope)}><Part id={p.child} scope={scope} /></button>
    case 'Quiz': return <Quiz q={v('questions')} path={mine} />
    case 'FlashCards': return <Flash cards={v('cards')} path={mine} />
    case 'CheckList': { const done: number[] = at(t.data, mine) ?? []; return <div class="a-list">{(v('items') ?? []).map((s: Any, i: number) => <Tick key={i} on={done.includes(i)} change={on => t.set(mine, on ? [...done, i] : done.filter(x => x !== i))}>{text(s)}</Tick>)}<small>{done.length} of {v('items').length}</small></div> }
    case 'TickTable': { const done: string[] = at(t.data, mine) ?? [], cols: Any[] = v('columns') ?? []; return <div class="a-scroll"><table class="a-ticks"><thead><tr><th />{cols.map((c, i) => <th key={i}>{text(c)}</th>)}</tr></thead><tbody>{(v('rows') ?? []).map((r: Any, i: number) => <tr key={i}><td>{text(r)}</td>{cols.map((c, k) => { const key = i + ' ' + k, on = done.includes(key); return <td key={k}><button type="button" role="checkbox" aria-checked={on} aria-label={`${text(r)}, ${text(c)}`} onClick={() => t.set(mine, on ? done.filter(x => x !== key) : [...done, key])}>{on && <Icon name="check" />}</button></td> })}</tr>)}</tbody></table></div> }
    case 'Timer': return <Timer label={text(v('label'))} minutes={num(v('minutes'))} pause={num(v('pause'))} path={mine} />
    case 'Model3D': return p.model ? t.draw.model(p.model) : null
  }
  return null
}
function Tick({ on, change, children }: { on: boolean; change: (v: boolean) => void; children: Any }) { return <button type="button" role="checkbox" aria-checked={on} class="a-tick" onClick={() => change(!on)}><i>{on && <Icon name="check" />}</i><span>{children}</span></button> }
function Plot({ p, v, scope }: { p: Any; v: (k: string) => Any; scope: Scope }) {
  const t = useContext(Now), W = 560, H = 190, a = num(v('min')), b = num(v('max')), pts = [...Array(121)].map((_, i) => { const x = a + (b - a) * i / 120; return [x, num(value(p.formula, t.data, scope, x))] }).filter(q => isFinite(q[1]))
  if (pts.length < 2 || b <= a) return null
  const lo = Math.min(0, ...pts.map(q => q[1])), hi = Math.max(...pts.map(q => q[1])), top = hi > lo ? hi : lo + 1, px = (x: number) => 46 + (x - a) / (b - a) * (W - 60), py = (y: number) => H - 24 - (y - lo) / (top - lo) * (H - 40)
  return <svg class="plot" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={text(v('label'))}>{[0, .5, 1].map(k => { const y = lo + (top - lo) * k; return <g key={k}><line x1="46" x2={W - 14} y1={py(y)} y2={py(y)} class="grid" /><text x="40" y={py(y) + 3.5} text-anchor="end">{nice(y)}</text></g> })}<path d={pts.map((q, i) => (i ? 'L' : 'M') + px(q[0]).toFixed(1) + ' ' + py(q[1]).toFixed(1)).join('')} class="curve" /><text x="46" y={H - 6}>{nice(a)}</text><text x={W / 2} y={H - 6} text-anchor="middle">{text(v('label'))}</text><text x={W - 14} y={H - 6} text-anchor="end">{nice(b)}</text></svg>
}
function Quiz({ q, path }: { q: Any[]; path: string }) {
  const t = useContext(Now), s = at(t.data, path) ?? { i: 0, right: 0, pick: null }, one = q[s.i], put2 = (n: Any) => t.set(path, { ...s, ...n })
  if (!one) return <div class="a-quiz end"><b class="mono">{s.right} / {q.length}</b><p>{s.right === q.length ? 'All right.' : s.right >= q.length / 2 ? 'Well done.' : 'Worth another round.'}</p><Button onClick={() => t.set(path, { i: 0, right: 0, pick: null })}>Again</Button></div>
  return <div class="a-quiz"><small>{s.i + 1} of {q.length}</small><p>{text(one.question)}</p><div>{one.options.map((o: Any) => { const good = s.pick !== null && same(o, one.answer), bad = s.pick === text(o) && !same(o, one.answer); return <button type="button" key={text(o)} disabled={s.pick !== null} class={good ? 'good' : bad ? 'bad' : ''} onClick={() => put2({ pick: text(o), right: s.right + +same(o, one.answer) })}>{text(o)}{good && <Icon name="check" />}{bad && <Icon name="x" />}</button> })}</div>{s.pick !== null && <div class="a-row" style="justify-content:space-between"><span class="dim grow">{text(one.why)}</span><Button kind="main" onClick={() => put2({ i: s.i + 1, pick: null })}>{s.i + 1 < q.length ? 'Next' : 'Result'}</Button></div>}</div>
}
function Flash({ cards, path }: { cards: Any[]; path: string }) {
  const t = useContext(Now), s = at(t.data, path) ?? { i: 0, turned: false }, c = cards[s.i], go = (d: number) => t.set(path, { i: (s.i + d + cards.length) % cards.length, turned: false })
  return <div class="a-flash"><button type="button" key={s.i} class={s.turned ? 'turned' : ''} aria-label="Turn the card" onClick={() => t.set(path, { ...s, turned: !s.turned })}><span>{text(c.front)}</span><span>{text(c.back)}</span></button><div class="row"><IconButton icon="back" label="Previous card" onClick={() => go(-1)} /><small>{s.i + 1} of {cards.length}</small><IconButton icon="next" label="Next card" onClick={() => go(1)} /></div></div>
}
/** A soft double tone. It sounds on any page, since the alarm is set outside the card. */
const alarms = new Map<string, number>(), saving = new Map<string, number>()
const ring = () => { try { const a = new AudioContext(); [0, .28, .9, 1.18].forEach((s, i) => { const o = a.createOscillator(), g = a.createGain(); o.frequency.value = i % 2 ? 880 : 660; g.gain.setValueAtTime(0, a.currentTime + s); g.gain.linearRampToValueAtTime(.16, a.currentTime + s + .02); g.gain.exponentialRampToValueAtTime(.001, a.currentTime + s + .5); o.connect(g).connect(a.destination); o.start(a.currentTime + s); o.stop(a.currentTime + s + .55) }); setTimeout(() => a.close(), 2500) } catch { /* no sound device */ } }
function Timer({ label, minutes, pause, path }: { label: string; minutes: number; pause: number; path: string }) {
  const t = useContext(Now), key = t.id + path, whole = (rest: boolean) => Math.max(1, (rest ? pause : minutes) * 60), s = at(t.data, path) ?? { until: 0, left: whole(false), rest: false }, [, tick] = useState(0)
  useEffect(() => { if (!s.until) return; const i = setInterval(() => tick(n => n + 1), 250); return () => clearInterval(i) }, [s.until])
  const left = s.until ? Math.max(0, (s.until - Date.now()) / 1000) : s.left, full2 = whole(s.rest), R = 54, C = 2 * Math.PI * R
  const start = () => { clearTimeout(alarms.get(key)); alarms.set(key, window.setTimeout(ring, left * 1000)); t.set(path, { ...s, until: Date.now() + left * 1000 }) }
  const halt = () => { clearTimeout(alarms.get(key)); t.set(path, { ...s, until: 0, left }) }, fresh = (rest: boolean) => { clearTimeout(alarms.get(key)); t.set(path, { until: 0, left: whole(rest), rest }) }
  const m = Math.floor(Math.ceil(left) / 60), sec = Math.ceil(left) % 60
  return <div class="a-timer"><svg viewBox="0 0 124 124" aria-hidden="true"><circle cx="62" cy="62" r={R} /><circle cx="62" cy="62" r={R} class="on" stroke-dasharray={C} stroke-dashoffset={C * (1 - Math.min(1, left / full2))} transform="rotate(-90 62 62)" /></svg><b class="mono" role="timer">{m}:{String(sec).padStart(2, '0')}</b><div><span>{s.rest ? 'Pause' : label}</span><div class="row">{left <= 0 ? <Button kind="main" onClick={() => fresh(pause > 0 ? !s.rest : false)}>{pause > 0 ? s.rest ? 'Next round' : 'Pause' : 'Again'}</Button> : <Button kind="main" onClick={s.until ? halt : start}>{s.until ? 'Stop' : 'Start'}</Button>}<IconButton icon="again" label="From the start" onClick={() => fresh(s.rest)} />{pause > 0 && left > 0 && <button type="button" class="link" onClick={() => fresh(!s.rest)}>{s.rest ? 'Back to work' : 'Pause now'}</button>}</div></div></div>
}
export function Surface({ message, id, draw }: { message: Any; id: string; draw: Draw }) {
  const s = message?.createSurface, first = useMemo(() => kept.get(id) ?? s?.dataModel ?? {}, [id]), [data, load] = useState<Any>(first), now = useRef(first)
  const parts = useMemo(() => ({ ...Object.fromEntries((s?.components ?? []).map((p: Any) => [p.id, p])), __start: s?.dataModel ?? {} }), [message])
  useEffect(() => { now.current = first; load(first) }, [first])
  if (!s || s.catalogId !== 'jarvis:tools/1') return null
  const keep = (d: Any) => { now.current = d; kept.set(id, d); load(d); clearTimeout(saving.get(id)); saving.set(id, window.setTimeout(() => call('app.keep', { id, data: kept.get(id) }).catch(() => { }), 700)) }
  const set = (path: string, v: Any) => path && keep(put(now.current, path, v))
  const run = (action: Any, scope: Scope) => {
    const a = action?.functionCall?.args; let d = now.current
    for (const c of a?.changes ?? []) d = put(d, full(c.path, scope), value(c.value, d, scope))      // one after the other, so a later one sees the earlier
    if (a) keep(d)
    const words = text(value(action?.event?.userMessage ?? a?.say, d, scope)).trim(); if (words) tell(words)
  }
  return <Now.Provider value={{ id, parts, data, set, run, draw }}><div class="a2ui"><Part id="root" scope={null} /></div></Now.Provider>
}
