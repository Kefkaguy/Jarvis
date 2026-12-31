import { signal } from '@preact/signals'
import { useEffect, useRef, useState } from 'preact/hooks'
import { call, on } from '../bridge'
import { live } from '../store'
import { Button, complain, Icon, IconButton, Over, Segments, toast } from '../ui'

export interface Entry { id: number; title: string; on: string; day: string; start: number | null; minutes: number; place: string; notes: string; kind: string; repeat: string; remind: number; planned: number; task: number | null }
interface Todo { id: number; title: string; due: string | null; minutes: number }
interface Shown { events: Entry[]; tasks: Todo[]; done: Todo[]; now: string }
type Look = 'day' | 'week' | 'month'

const HOUR = 54
export const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
const from = (s: string) => new Date(s + 'T00:00'), plus = (d: Date, n: number) => { const x = new Date(d); x.setDate(x.getDate() + n); return x }
export const hhmm = (m: number) => `${String(Math.floor(m / 60) % 24).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`
const monday = (d: Date) => plus(d, -((d.getDay() + 6) % 7)), say = (d: Date, o: Intl.DateTimeFormatOptions) => d.toLocaleDateString('en-GB', o)
const long = (m: number) => m < 60 ? m + ' min' : Math.floor(m / 60) + ' h' + (m % 60 ? ' ' + m % 60 + ' min' : '')

const look = signal<Look>('day'), day = signal(new Date(new Date().toDateString())), shown = signal<Shown | null>(null), editing = signal<Partial<Entry> | null>(null), planning = signal(false)
export const next = signal<Entry[]>([])
const range = (): [Date, Date] => { const d = day.value; if (look.value === 'day') return [d, d]; if (look.value === 'week') return [monday(d), plus(monday(d), 6)]; const a = monday(new Date(d.getFullYear(), d.getMonth(), 1)); return [a, plus(a, 41)] }
const load = () => { const [a, b] = range(); return call<Shown>('calendar.view', { first: iso(a), last: iso(b) }).then(s => { shown.value = s }).catch(complain) }
/** What comes next, for the command page. */
export const loadNext = () => call<Shown>('calendar.view', { first: iso(new Date()), last: iso(plus(new Date(), 1)) }).then(s => {
  const n = new Date(), today = iso(n), m = n.getHours() * 60 + n.getMinutes()
  next.value = s.events.filter(e => e.on > today || e.start === null || e.start + e.minutes > m).slice(0, 3)
}).catch(() => {})
on('calendar', () => { load(); loadNext() })

/** Overlapping things stand side by side. */
function lanes(list: Entry[]) {
  const out: { e: Entry; lane: number; of: number }[] = []
  let group: typeof out = [], end = -1
  const close = () => { const of = Math.max(...group.map(g => g.lane)) + 1; group.forEach(g => { g.of = of }); group = [] }
  for (const e of list) {
    if (group.length && e.start! >= end) close()
    let lane = 0
    while (group.some(g => g.lane === lane && g.e.start! + g.e.minutes > e.start!)) lane++
    const g = { e, lane, of: 1 }; group.push(g); out.push(g); end = Math.max(group.length === 1 ? -1 : end, e.start! + e.minutes)
  }
  if (group.length) close()
  return out
}
function useNow() {
  const [now, set] = useState(new Date())
  useEffect(() => { const t = setInterval(() => set(new Date()), 20000); return () => clearInterval(t) }, [])
  return now
}
/** The whole day as one strand of light: what is taken shines, the bead is now. */
function Strand({ events, date, small }: { events: Entry[]; date: Date; small?: boolean }) {
  const now = useNow(), m = now.getHours() * 60 + now.getMinutes(), today = iso(now) === iso(date), at = (v: number) => v / 1440 * 100
  return <div class={'strand ' + (small ? 'small' : '')} aria-hidden="true"><i class="base" />{today && <i class="gone" style={{ width: at(m) + '%' }} />}
    {events.filter(e => e.start !== null).map(e => <i key={e.id + e.on} class={'lit ' + e.kind} title={e.title} style={{ left: at(e.start!) + '%', width: Math.max(.5, at(Math.min(e.minutes, 1440 - e.start!))) + '%' }} />)}
    {today && <b style={{ left: at(m) + '%' }} />}{!small && [6, 12, 18].map(h => <span class="mono" key={h} style={{ left: at(h * 60) + '%' }}>{hhmm(h * 60)}</span>)}</div>
}
const change = (e: Entry, more: Partial<Entry>) => { const x = { ...e, ...more }; return call('calendar.save', { id: x.id, title: x.title, day: x.repeat === 'none' ? x.on : x.day, start: x.start, minutes: x.minutes, place: x.place, notes: x.notes, kind: x.kind, repeat: x.repeat, remind: x.remind, planned: false, task: x.task }).catch(complain) }

function Block({ e, lane, of }: { e: Entry; lane: number; of: number }) {
  const [moved, move] = useState(0), grip = useRef({ y: 0, on: false, far: false })
  const top = (e.start! + moved) / 60 * HOUR, height = Math.max(22, e.minutes / 60 * HOUR - 3), low = e.minutes < 50
  return <button type="button" class={`block ${e.kind} ${e.planned ? 'planned' : ''} ${low ? 'low' : ''} ${moved ? 'held' : ''}`} style={{ top: top + 'px', height: height + 'px', left: `calc(${lane / of * 100}% + 2px)`, width: `calc(${100 / of}% - 6px)` }}
    onPointerDown={p => { if (e.repeat !== 'none') return; grip.current = { y: p.clientY, on: true, far: false }; p.currentTarget.setPointerCapture(p.pointerId) }}
    onPointerMove={p => { const g = grip.current; if (!g.on) return; const d = Math.round((p.clientY - g.y) / HOUR * 4) * 15; if (Math.abs(p.clientY - g.y) > 5) g.far = true; if (g.far) move(Math.max(-e.start!, Math.min(1440 - e.minutes - e.start!, d))) }}
    onPointerUp={() => { const g = grip.current; g.on = false; if (moved) { const start = e.start! + moved; shown.value = { ...shown.value!, events: shown.value!.events.map(x => x === e ? { ...e, start } : x).sort((a, b) => (a.start ?? -1) - (b.start ?? -1)) }; move(0); change(e, { start }) } }}
    onClick={() => { if (!grip.current.far) editing.value = e; grip.current.far = false }}>
    <span class="cut name">{e.title}</span><span class="mono cut">{hhmm(e.start! + moved)}{low ? '' : ' – ' + hhmm(e.start! + moved + e.minutes)}{e.place && !low ? ' · ' + e.place : ''}</span></button>
}
function Column({ date, events }: { date: Date; events: Entry[] }) {
  const now = useNow(), today = iso(now) === iso(date)
  return <div class={'column ' + (today ? 'today' : '')} onClick={c => { if (c.target !== c.currentTarget) return; const m = Math.floor((c.clientY - c.currentTarget.getBoundingClientRect().top) / HOUR * 2) * 30; editing.value = { on: iso(date), start: Math.max(0, m), minutes: 60 } }}>
    {lanes(events.filter(e => e.start !== null)).map(l => <Block key={l.e.id + l.e.on} {...l} />)}
    {today && <div class="nowline" style={{ top: (now.getHours() * 60 + now.getMinutes()) / 60 * HOUR + 'px' }} />}</div>
}
function Hours({ dates, events }: { dates: Date[]; events: Entry[] }) {
  const flow = useRef<HTMLDivElement>(null), key = dates.map(iso).join()
  useEffect(() => { const n = new Date(), first = Math.min(...events.filter(e => e.start !== null).map(e => e.start!), 540), at = dates.some(d => iso(d) === iso(n)) ? n.getHours() * 60 + n.getMinutes() - 90 : first - 30; if (flow.current) flow.current.scrollTop = Math.max(0, at / 60 * HOUR) }, [key])
  return <div class="hours" ref={flow}><div class="rule">{[...Array(24)].map((_, h) => <span class="mono" key={h} style={{ top: h * HOUR + 'px' }}>{h ? hhmm(h * 60) : ''}</span>)}</div>
    <div class="columns" style={{ gridTemplateColumns: `repeat(${dates.length},minmax(0,1fr))`, height: 24 * HOUR + 'px', backgroundSize: `100% ${HOUR}px` }}>{dates.map(d => <Column key={iso(d)} date={d} events={events.filter(e => e.on === iso(d))} />)}</div></div>
}
function Month({ events }: { events: Entry[] }) {
  const [a] = range(), today = iso(new Date()), month = day.value.getMonth()
  return <div class="month">{[...Array(7)].map((_, i) => <span class="dim wd" key={i}>{say(plus(a, i), { weekday: 'short' })}</span>)}
    {[...Array(42)].map((_, i) => { const d = plus(a, i), list = events.filter(e => e.on === iso(d)); return <button type="button" key={i} class={`cell ${d.getMonth() === month ? '' : 'other'} ${iso(d) === today ? 'today' : ''}`} onClick={() => { day.value = d; look.value = 'day'; load() }}><span class="mono num">{d.getDate()}</span>
      {list.slice(0, 3).map(e => <span class={'chip cut ' + e.kind} key={e.id}>{e.title}</span>)}{list.length > 3 && <span class="mono dim">+{list.length - 3}</span>}</button> })}</div>
}
/** A few days as a list, for a conversation. Always what the calendar holds now. */
export function Agenda({ first, last }: { first: string; last: string }) {
  const [s, set] = useState<Shown | null>(null), now = useNow(), m = now.getHours() * 60 + now.getMinutes(), today = iso(now)
  const fetch = () => call<Shown>('calendar.view', { first, last }).then(set).catch(() => {})
  useEffect(() => { fetch() }, [first, last]); void shown.value; useEffect(() => { fetch() }, [shown.value])
  if (!s) return <div class="agenda" />
  const days = [...new Set(s.events.map(e => e.on))], tasks = first <= today && today <= last ? s.tasks : []
  return <div class="agenda">{first === last && s.events.length > 0 && <Strand small events={s.events} date={from(first)} />}{days.map(d => <div key={d}>{first !== last && <h4>{d === today ? 'Today' : say(from(d), { weekday: 'long', day: 'numeric', month: 'short' })}</h4>}{s.events.filter(e => e.on === d).map(e => <div class={`slot ${e.kind} ${d === today && e.start !== null && e.start + e.minutes < m ? 'past' : ''}`} key={e.id}><span class="mono">{e.start === null ? 'All day' : hhmm(e.start)}</span><button type="button" class="grow cut" onClick={() => { editing.value = e }}>{e.title}</button><span class="mono dim">{e.start === null ? '' : long(e.minutes)}</span><IconButton icon="x" label={'Remove ' + e.title} onClick={() => call('calendar.remove', { id: e.id, day: e.repeat === 'none' ? null : e.on }).catch(complain)} /></div>)}</div>)}
    {!s.events.length && <p class="dim">Nothing planned.</p>}{tasks.length > 0 && <div><h4>To do</h4>{tasks.slice(0, 6).map(t => <div class="slot" key={t.id}><button type="button" class="ring" aria-label={'Done: ' + t.title} onClick={() => call('calendar.tick', { id: t.id }).catch(complain)}><Icon name="check" /></button><span class="grow cut">{t.title}</span></div>)}</div>}</div>
}
function Todos({ s }: { s: Shown }) {
  const [text, write] = useState(''), [due, date] = useState(''), today = iso(new Date())
  const add = () => { if (text.trim()) call('calendar.task', { title: text, due: due || null }).then(() => { write(''); date('') }).catch(complain) }
  return <section class="todos"><h3>To do</h3>
    <form class="adder" onSubmit={e => { e.preventDefault(); add() }}><input placeholder="Add something to do" aria-label="Add something to do" value={text} maxLength={160} onInput={e => write(e.currentTarget.value)} />{text && <input type="date" aria-label="Due" value={due} onInput={e => date(e.currentTarget.value)} />}</form>
    {s.tasks.map(t => <div class="todo" key={t.id}><button type="button" class="ring" aria-label={'Done: ' + t.title} title="Done" onClick={() => call('calendar.tick', { id: t.id }).catch(complain)}><Icon name="check" /></button><span class="grow">{t.title}{t.due && <small class={t.due < today ? 'bad' : t.due === today ? 'warn' : ''}>{t.due === today ? 'Today' : t.due < today ? 'Late, ' + say(from(t.due), { day: 'numeric', month: 'short' }) : say(from(t.due), { weekday: 'short', day: 'numeric', month: 'short' })}</small>}</span><IconButton icon="x" label={'Remove ' + t.title} onClick={() => call('calendar.drop_task', { id: t.id }).catch(complain)} /></div>)}
    {s.done.slice(0, 4).map(t => <div class="todo done" key={t.id}><button type="button" class="ring on" aria-label={'Not done: ' + t.title} title="Not done yet" onClick={() => call('calendar.tick', { id: t.id, done: false }).catch(complain)}><Icon name="check" /></button><span class="grow">{t.title}</span></div>)}
    {!s.tasks.length && !s.done.length && <p class="dim" style="font-size:13px;padding:6px 0">Say “put milk on my list”, or type it here.</p>}</section>
}
export function Editor() {
  const e = editing.value
  if (!e) return null
  const close = () => { editing.value = null }, fresh = !e.id
  const submit = (ev: Event) => {
    ev.preventDefault()
    const f = Object.fromEntries(new FormData(ev.currentTarget as HTMLFormElement) as any) as Record<string, string>
    if (!f.title.trim()) return
    close()
    call('calendar.save', { id: e.id ?? null, title: f.title, day: f.day, start: f.start || null, minutes: +f.minutes, place: f.place, notes: f.notes, kind: e.kind ?? 'event', repeat: f.repeat, remind: f.start ? +f.remind : 0, planned: false, task: e.task ?? null }).catch(complain)
  }
  const pick = (name: string, value: any, options: [any, string][]) => <select class="field" name={name} defaultValue={String(value)}>{(options.some(o => String(o[0]) === String(value)) ? options : [[value, long(+value)] as [any, string], ...options]).map(([v, t]) => <option key={v} value={v} selected={String(v) === String(value)}>{t}</option>)}</select>
  return <Over close={close} label={fresh ? 'New event' : 'Change event'}><form onSubmit={submit}><h2>{fresh ? 'New event' : 'Change event'}</h2>
    <label>What<input class="field" name="title" defaultValue={e.title} maxLength={120} autocomplete="off" /></label>
    <div class="trio"><label>Day<input class="field" type="date" name="day" defaultValue={e.repeat && e.repeat !== 'none' ? e.day : e.on} required /></label><label>From<input class="field" type="time" name="start" step={300} defaultValue={e.start == null ? '' : hhmm(e.start)} /></label>
      <label>For{pick('minutes', e.minutes ?? 60, [[15, '15 min'], [30, '30 min'], [45, '45 min'], [60, '1 h'], [90, '1 h 30 min'], [120, '2 h'], [180, '3 h'], [240, '4 h'], [480, '8 h']])}</label></div>
    <div class="trio two"><label>Repeats{pick('repeat', e.repeat ?? 'none', [['none', 'Never'], ['daily', 'Every day'], ['weekdays', 'Monday to Friday'], ['weekly', 'Every week'], ['monthly', 'Every month'], ['yearly', 'Every year']])}</label>
      <label>He reminds you{pick('remind', e.remind ?? 15, [[0, 'Not at all'], [5, '5 min before'], [15, '15 min before'], [30, '30 min before'], [60, '1 h before'], [1440, 'A day before']])}</label></div>
    <label>Place<input class="field" name="place" defaultValue={e.place} maxLength={120} autocomplete="off" /></label><label>Notes<textarea class="field" name="notes" rows={2} maxLength={2000}>{e.notes}</textarea></label>
    <div class="acts">{!fresh && <><Button kind="plain" danger onClick={() => { close(); call('calendar.remove', { id: e.id }).catch(complain) }}>{e.repeat !== 'none' ? 'Delete all' : 'Delete'}</Button>{e.repeat !== 'none' && <Button kind="plain" danger onClick={() => { close(); call('calendar.remove', { id: e.id, day: e.on }).catch(complain) }}>Only this day</Button>}</>}<span class="grow" /><Button kind="plain" data-safe onClick={close}>Cancel</Button><Button kind="main" type="submit">{fresh ? 'Add' : 'Save'}</Button></div></form></Over>
}
function Planner() {
  const [wish, write] = useState(''), [busy, wait] = useState(false), d = day.value, today = iso(d) === iso(new Date())
  if (!planning.value) return null
  const close = () => { planning.value = false }
  const go = () => { wait(true); call('calendar.plan', { day: iso(d), wishes: wish }).then(p => { look.value = 'day'; load(); toast('The day is planned', `${p.blocks.length} blocks. Drag them, or ask him to change something.`); close() }).catch(complain).finally(() => wait(false)) }
  return <Over close={close} label="Plan the day"><h2>Plan {today ? 'today' : say(d, { weekday: 'long', day: 'numeric', month: 'long' })}</h2><p>He works around your appointments, takes what is due from your list, and leaves room to breathe. An earlier plan for this day is replaced.</p>
    <label>What matters to you that day?<textarea class="field" rows={3} value={wish} maxLength={500} placeholder="Sleep in until 11, two hours for the game, gym in the evening" onInput={e => write(e.currentTarget.value)} /></label>
    <div class="acts"><Button kind="plain" data-safe onClick={close}>Cancel</Button><Button kind="main" icon="bolt" busy={busy} disabled={!live.value.chatOn} onClick={go}>{busy ? 'Planning' : 'Plan it'}</Button></div></Over>
}
export function Calendar() {
  const s = shown.value, d = day.value, l = look.value, step = (n: number) => { day.value = l === 'month' ? new Date(d.getFullYear(), d.getMonth() + n, 1) : plus(d, l === 'week' ? 7 * n : n); load() }
  useEffect(() => { load() }, [])
  const [a, b] = range(), events = s?.events ?? [], whole = events.filter(e => e.start === null), today = iso(d) === iso(new Date()), plan = l === 'day' && events.some(e => e.planned)
  const title = l === 'day' ? say(d, { weekday: 'long' }) : l === 'week' ? `${say(a, { day: 'numeric', ...(a.getMonth() !== b.getMonth() ? { month: 'short' } : {}) })} – ${say(b, { day: 'numeric', month: 'long' })}` : say(d, { month: 'long' })
  const under = l === 'day' ? say(d, { day: 'numeric', month: 'long', year: 'numeric' }) : l === 'month' || a.getFullYear() === b.getFullYear() ? String(d.getFullYear()) : a.getFullYear() + ' – ' + b.getFullYear()
  return <div class="page cal"><div class="main">
    <div class="calhead enter"><div class="grow"><h1>{title}</h1><p>{l === 'day' && today ? 'Today, ' : ''}{under}</p></div>
      <div class="row" style="gap:4px"><IconButton icon="left" label="Earlier" onClick={() => step(-1)} /><Button kind="plain" onClick={() => { day.value = new Date(new Date().toDateString()); load() }}>Today</Button><IconButton icon="right" label="Later" onClick={() => step(1)} /></div>
      <Segments label="Show" options={[['day', 'Day'], ['week', 'Week'], ['month', 'Month']]} value={l} change={v => { look.value = v; load() }} /></div>
    {l === 'day' && <div class="enter" style="--i:1"><Strand events={events} date={d} /></div>}
    {l === 'week' && <div class="weekhead enter" style="--i:1">{[...Array(7)].map((_, i) => { const x = plus(a, i); return <button type="button" key={i} class={iso(x) === iso(new Date()) ? 'today' : ''} onClick={() => { day.value = x; look.value = 'day'; load() }}><span>{say(x, { weekday: 'short' })} <b class="mono">{x.getDate()}</b></span><Strand small events={events.filter(e => e.on === iso(x))} date={x} /></button> })}</div>}
    {l !== 'month' && whole.length > 0 && <div class="whole">{whole.map(e => <button type="button" class={'chip ' + e.kind} key={e.id + e.on} onClick={() => { editing.value = e }}>{l === 'week' && <span class="mono dim">{say(from(e.on), { weekday: 'short' })}</span>}{e.title}</button>)}</div>}
    {l === 'month' ? <Month events={events} /> : <Hours dates={l === 'day' ? [d] : [...Array(7)].map((_, i) => plus(a, i))} events={events} />}</div>
    <aside class="enter" style="--i:2"><Button kind="main" icon="bolt" onClick={() => { planning.value = true }}>Plan {today || l !== 'day' ? 'my day' : 'this day'}</Button><Button icon="plus" onClick={() => { editing.value = { on: iso(d), start: today ? Math.min(1380, (new Date().getHours() + 1) * 60) : 600, minutes: 60 } }}>New event</Button>
      {plan && <Button kind="plain" onClick={() => call('calendar.clear_plan', { day: iso(d) }).catch(complain)}>Clear the plan</Button>}
      {s && <Todos s={s} />}<p class="dim hint">Or tell him: “dentist on Monday at 3”, “when am I free on Friday?”, “plan my day”.</p></aside>
    <Planner /></div>
}
