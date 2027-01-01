// The Mindspace: the page around the space to fly through. What can be put in, what is chosen, the three spaces, and the conversation with Jarvis about it.
import { signal } from '@preact/signals'
import { render } from 'preact'
import { useEffect, useMemo, useRef, useState } from 'preact/hooks'
import { ear, quietly, tone } from '../ambient'
import { call, on } from '../bridge'
import { when } from '../format'
import { viewer } from '../stage'
import { go as goTo, page, prefs, quiet, set as keep_, show } from '../store'
import { colour } from '../themes'
import { COLOURS, kindOf, KINDS, Ring, Thing, Unfolded } from '../things'
import { asked, Button, complain, Icon, IconButton, Segments, Switch, toast } from '../ui'

interface Link { a: string; b: string; label: string }
interface Known { nodes: any[]; edges: any[] }
const REMEMBERED: [string, string, string][] = [['project', 'Projects', '#58c8ff'], ['task', 'Tasks', '#ffb454'], ['decision', 'Decisions', '#b59cff'], ['aim', 'Aims', '#7ddba0'], ['memory', 'Memories', '#7fb8e8'], ['day', 'Days', '#e0a768'], ['talk', 'Conversations', '#8fb59c']]
const VIEWS: [string, string][] = [['gold', 'Golden galaxy'], ['nebula', 'Nebula'], ['sea', 'Deep sea'], ['ember', 'Ember'], ['calm', 'Calm']]
const arriving = signal<Record<string, number>>({})
on('asset', e => { const now = { ...arriving.value }; if (e.done >= e.size && e.size) delete now[e.id]; else now[e.id] = e.size ? e.done / e.size : 0; arriving.value = now })
/** Where he was asked to go, also from another page. It is kept until the galaxy is there. */
const ahead = signal<{ focus: string[]; choose: any } | null>(null), changed = signal(0)
on('galaxy', e => { if (e.kind === 'changed') changed.value++; else if (e.kind === 'go') { ahead.value = { focus: e.focus ?? [], choose: e.choose }; changed.value++; if (e.focus?.length && page.value !== 'studio') goTo('studio') } })
const SAMPLE = ['Show me my newest idea', 'I have an idea: …', 'What should I do first?']

export function Space() {
  const host = useRef<HTMLDivElement>(null), world = useRef<any>(null), [ready, set] = useState(false), [things, have] = useState<Thing[]>([]), [links, join] = useState<Link[]>([]), [places, put] = useState<Record<string, number[]>>({}), [hidden, veil] = useState<string[]>([]), [known, know] = useState<Known>({ nodes: [], edges: [] })
  const [chosen, pick] = useState<string[]>([]), [mode, turn] = useState(''), [joining, joins] = useState(false), [menu, open] = useState<{ x: number; y: number; at: number[] } | null>(null), [off, hide] = useState<string[]>(['talk']), [find, seek] = useState(''), [side, aside] = useState(true), [walking, walk] = useState(false), [help, tips] = useState(false), [where, stand] = useState<{ what: string; id: string }>({ what: 'galaxy', id: '' }), [view, adjust] = useState(false), map = useRef<HTMLCanvasElement>(null)
  const now = useRef({ things, links, chosen, places, known, side }); now.current = { things, links, chosen, places, known, side }
  const own = (id: string) => now.current.things.find(t => t.id === id), all = useRef<any[]>([])
  const load = () => call('space.load').then(d => { have(d.things); join(d.links); put(d.places); veil(d.hidden); return d }).catch(complain)
  const learn = () => call('app.web').then(know).catch(complain)

  // A card shows the thing as it is now, drawn anew whenever it changes.
  const draw = (id: string, box: HTMLElement) => { const t = own(id) ?? lent(all.current.find(n => n.id === id)); t && render(<Unfolded t={t} edit={(data, quietly) => change([{ id, data }], quietly)} fly={name => { const hit = all.current.find(n => n.title.toLowerCase() === name.toLowerCase()); hit ? fly([hit.id]) : add([{ kind: 'note', title: name, body: '' }], undefined, [[0, id, '']]) }} />, box) }
  /** Something he remembers, as a card for the time one looks at it. */
  const lent = (n: any) => n && { ...n, kind: n.kind === 'aim' ? 'goal' : n.kind, lent: true, data: {}, colour: '', group: '', made: 0, changed: 0, body: n.body === n.title ? '' : n.body } as any
  const change = (items: any[], quietly = false) => { have(l => l.map(t => { const i = items.find(x => x.id === t.id); return i ? { ...t, ...i, data: i.data ? { ...t.data, ...i.data } : t.data } : t })); return call('space.change', { items, quietly }).catch(p => { complain(p); load() }) }
  const choose = (id: string, more = false, single = false) => pick(was => {
    if (!id) return []
    const t = own(id), all = t?.group && !single ? now.current.things.filter(x => x.group === t.group).map(x => x.id) : [id]
    return more ? was.includes(id) ? was.filter(x => !all.includes(x)) : [...was, ...all] : was.includes(id) && was.length === all.length ? was : all
  })
  useEffect(() => {
    let gone = false
    Promise.all([viewer(), load()]).then(() => {
      if (gone) return
      const boxes = new Map<string, HTMLElement>()
      world.current = (window as any).__world(host.current, {
        calm: quiet.value, ion: colour('ion'), look: prefs.value.space_look ?? 'gold', move: prefs.value.space_move ?? 'fly', model: (d: any) => d.asset ? call('space.model', { asset: d.asset }) : call('app.model3d', { id: d.model }), sound: tone, ear,
        space: (what: string, id: string) => { stand({ what, id }); tone('space', { x: 0, y: 0, z: 0 }) }, enter: (id: string) => enter(id), map: chart, missing: (id: string, p: any) => complain(p), sides: () => [innerWidth > 900 && world.current?.where().what === 'galaxy' ? 262 : 20, now.current.side ? 346 : 0],
        card: (n: any, box: HTMLElement) => { boxes.set(n.id, box); draw(n.id, box) }, uncard: (id: string, box: HTMLElement) => { render(null, box); boxes.delete(id) }, redraw: (n: any) => queueMicrotask(() => { const b = boxes.get(n.id); b && draw(n.id, b) }),
        picked: choose, connect: (a: string, b: string) => tie(a, b), joining: (id: string) => joins(!!id), walking: walk, stand: (at: number[]) => call('spacetalk.stand', { at }).catch(() => { }),
        moved: (list: any[]) => { const mine = list.filter(i => i.own).map(({ id, at }) => ({ id, at })), rest = list.filter(i => !i.own); if (mine.length) change(mine); for (const r of rest) { put(p => ({ ...p, [r.id]: r.at.slice(0, 3) })); call('space.place', { id: r.id, at: r.at.slice(0, 3) }).catch(complain) } },
        make: (at: number[]) => { const b = host.current!.getBoundingClientRect(); open({ x: b.width / 2, y: b.height * .3, at }) },
      })
      ;(host.current as any).world = world.current
      set(true); ahead.value ? null : world.current.arrive()
      learn(); real()
    }).catch(complain)
    return () => { gone = true; quietly(false); world.current?.stop(); world.current = null }
  }, [])
  /** Models that stood here as windows become real ones, as far as their files can be had. */
  const real = async () => { for (const t of now.current.things.filter(x => x.kind === 'model' && x.data.sketch && !x.data.asset)) await call('space.real', { id: t.id }).then(r => r && have(l => l.map(x => x.id === r.id ? r : x))).catch(() => { }) }
  const tie = (a: string, b: string) => call('space.link', { a, b }).then(l => { join(l); world.current?.pulse(b); tone('join', { x: 0, y: 0, z: 0 }) }).catch(complain)
  const nodes = useMemo(() => [...things.map(t => ({ ...t, own: true, title: t.title || kindOf(t.kind)[1], hex: COLOURS[t.colour] ?? kindOf(t.kind)[3] })),
    ...known.nodes.map(n => ({ id: n.id, kind: n.kind, title: n.name, body: n.text, when: n.at, sub: n.sub, at: places[n.id], hex: REMEMBERED.find(k => k[0] === n.kind)?.[2] ?? '#fff' })).filter(n => !hidden.includes(n.id))], [things, known, places, hidden])
  all.current = nodes
  useEffect(() => { if (ready) world.current.set(nodes, [...links.map(l => ({ ...l, own: true })), ...known.edges.map((e: any) => ({ a: e[0], b: e[1] }))]) }, [ready, nodes, links])
  useEffect(() => { if (ready) world.current.select(chosen) }, [ready, chosen, nodes])
  const wanted = find.trim().toLowerCase()
  const fits = (n: any) => !off.includes(n.own ? 'own' : n.kind) && (!wanted || (n.title + ' ' + (n.body ?? '')).toLowerCase().includes(wanted))
  useEffect(() => { if (ready) world.current.filter(fits, !!wanted) }, [ready, off, find, nodes])
  useEffect(() => { if (ready) world.current.move(prefs.value.space_move ?? 'fly') }, [ready, prefs.value.space_move])
  const worn = useRef(prefs.value.space_look); useEffect(() => { if (ready && worn.current !== prefs.value.space_look) { worn.current = prefs.value.space_look; world.current.dress(prefs.value.space_look) } }, [ready, prefs.value.space_look])
  useEffect(() => { if (ready) quietly(!!prefs.value.space_sound) }, [ready, prefs.value.space_sound])
  const seen = changed.value
  useEffect(() => { if (ready && seen) load() }, [seen])
  useEffect(() => {
    const a = ahead.value; if (!ready || !a) return
    if (a.focus.length && !a.focus.every(i => nodes.some(n => n.id === i))) return       // it is on its way
    ahead.value = null; follow(a.focus, a.choose)
  }, [ready, ahead.value, nodes])

  const fly = (ids: string[]) => { const list = ids.filter(i => nodes.some(n => n.id === i)); if (list.length) { pick(list); world.current?.go(list) } }
  /** What he did is shown where it happened: one goes there, and things take their new places. */
  const follow = (focus: string[], what: any) => {
    if (what?.move) change(what.move.map((m: any) => ({ id: m.id, at: world.current.step(m.id, m.step) })).filter((m: any) => m.at))
    if (what?.arrange) return arrange(what.arrange, focus)
    fly(focus)
  }
  const enter = (id = now.current.chosen[0]) => { if (id) { pick([id]); world.current?.enter('focus', id) } else toast('Choose something first', 'Then E goes into it.') }
  const space = (what: string) => what === 'focus' ? enter() : world.current?.enter(what)
  /** The small map: a look from above, with them as an arrow. A click flies there. */
  const chart = (list: any[], at: any, yaw: number, shown: (n: any) => boolean) => {
    const c = map.current; if (!c) return; const g = c.getContext('2d')!, S = c.width, put_ = (x: number, z: number) => { const r = Math.hypot(x, z) || 1, k = S / 2 * .94 * Math.sqrt(Math.min(1, r / 112)) / r; return [S / 2 + x * k, S / 2 + z * k] }; g.clearRect(0, 0, S, S); g.globalCompositeOperation = 'lighter'
    for (const n of list) { if (!shown(n)) continue; g.globalAlpha = n.own || n.kind === 'project' ? 1 : .5; g.fillStyle = n.hex; g.beginPath(); const [x, y] = put_(n.pos.x, n.pos.z); g.arc(x, y, n.kind === 'project' ? 4.5 : n.own ? 3.4 : 1.7, 0, 7); g.fill() }
    g.globalCompositeOperation = 'source-over'; g.globalAlpha = 1; const [x, y] = put_(at.x, at.z); g.translate(x, y); g.rotate(-yaw); g.fillStyle = '#fff'; g.beginPath(); g.moveTo(0, -9); g.lineTo(6, 7); g.lineTo(0, 3.5); g.lineTo(-6, 7); g.fill(); g.setTransform(1, 0, 0, 1, 0, 0)
  }
  const arrange = (how: string, ids = chosen) => {
    const list = ids.map(own).filter(Boolean) as Thing[]; if (list.length < 2) return
    const spans = list.map(t => world.current.span(t.id)), far = how === 'row' ? spans.reduce((s, x) => s + x[0] + .8, 0) * .62 + 4 : 6 + Math.sqrt(list.length) * 5.5, mid = world.current.front(far), turn = world.current.facing(), a = turn[1], right = [Math.cos(a), 0, -Math.sin(a)], W = Math.max(...spans.map(s => s[0])) + .9, H = Math.max(...spans.map(s => s[1])) + .9, cols = Math.ceil(Math.sqrt(list.length * 1.4)); let run = -spans.reduce((s, x) => s + x[0] + .8, 0) / 2
    const at = list.map((_, i) => { let x = 0, y = 0; if (how === 'row') { x = run + spans[i][0] / 2; run += spans[i][0] + .8 } else if (how === 'circle') { const r = Math.max(W, H) * Math.max(1.05, list.length / 5.4), t = i / list.length * 2 * Math.PI - Math.PI / 2; x = Math.cos(t) * r; y = -Math.sin(t) * r * .78 } else { x = (i % cols - (Math.min(cols, list.length) - 1) / 2) * W; y = -(Math.floor(i / cols) - (Math.ceil(list.length / cols) - 1) / 2) * H } return [mid[0] + right[0] * x, mid[1] + y, mid[2] + right[2] * x, ...turn, list[i].at[6] ?? 1] })
    change(list.map((t, i) => ({ id: t.id, at: at[i] }))); pick(list.map(t => t.id)); setTimeout(() => world.current?.go(list.map(t => t.id)), 60)
  }
  const add = (items: any[], at?: number[], ties: any[] = []) => { const p = at ?? world.current.free(), t = world.current.facing(); return call<Thing[]>('space.add', { items: items.map((i, n) => ({ ...i, at: i.at ?? [p[0] + n * 5.4 * Math.cos(t[1]), p[1], p[2] - n * 5.4 * Math.sin(t[1]), ...t, 1] })), links: ties }).then(made => { have(l => [...l.filter(x => !made.some(m => m.id === x.id)), ...made]); pick(made.map(m => m.id)); tone('make', { x: 0, y: 0, z: 0 }); if (ties.length) load(); if (!items[0].at) setTimeout(() => world.current?.go(made.map(m => m.id)), 120); return made }).catch(p => { complain(p); return [] as Thing[] }) }
  const mine = () => now.current.chosen.map(own).filter(Boolean) as Thing[]
  const again = () => { const l = mine(); if (!l.length) return; const names = new Map<string, string>(), ids = l.map(t => t.id); add(l.map(t => { if (t.group && !names.has(t.group)) names.set(t.group, Math.random().toString(36).slice(2, 10)); return { kind: t.kind, title: t.title, body: t.body, data: t.data, colour: t.colour, group: t.group ? names.get(t.group) : '', at: t.at.length === 7 ? [t.at[0] + 1.6, t.at[1] - .7, t.at[2] + .5, ...t.at.slice(3)] : undefined } }), undefined, now.current.links.filter(k => ids.includes(k.a) && ids.includes(k.b)).map(k => [ids.indexOf(k.a), ids.indexOf(k.b), k.label])) }
  const drop = () => { const ids = mine().map(t => t.id), his = now.current.chosen.filter(i => !i.startsWith('o')); if (his.length) call('space.hide', { ids: his }).then(() => { pick([]); load(); toast('Out of this space', 'Jarvis still remembers it. Under View you can bring it back.') }).catch(complain); if (!ids.length) return; call('space.remove', { ids }).then(() => { pick([]); load(); toast(ids.length > 1 ? `${ids.length} things taken out` : 'Taken out', 'Ctrl Z brings it back.') }).catch(complain) }
  const undo = () => call('space.undo').then(ok => { toast(ok ? 'Taken back' : 'Nothing to take back'); if (ok) load() }).catch(complain)
  const group = () => { const l = mine(); if (l.length < 2) return; const one = l[0].group && l.every(t => t.group === l[0].group); change(l.map(t => ({ id: t.id, group: one ? '' : Math.random().toString(36).slice(2, 10) })).map((x, _, a) => ({ ...x, group: one ? '' : a[0].group }))); toast(one ? 'Group taken apart' : 'They move together now') }
  const tool = (m: string) => turn(world.current.mode(m))
  const connect = () => { const c = now.current.chosen; if (c.length === 2) tie(c[0], c[1]); else if (c.length) { world.current.join(c[0]); } else toast('Choose something first', 'Then press Connect and the other one.') }
  const add_ = () => { const b = host.current!.getBoundingClientRect(); open({ x: mouse.current[0] || b.width / 2, y: mouse.current[1] || b.height / 2, at: world.current.free() }) }
  const mouse = useRef([0, 0])
  useEffect(() => {
    const keys = (e: KeyboardEvent) => {
      if (asked() || !world.current) return
      const typing = (e.target as HTMLElement).closest?.('input,textarea,select'), take = () => { e.preventDefault(); e.stopPropagation() }
      if (e.key === 'Escape') { if (typing && !menu) { take(); (e.target as HTMLElement).blur() } else if (menu) { take(); open(null) } else if (view) { take(); adjust(false) } else if (joining) { take(); world.current.join('') } else if (mode) { take(); tool(mode) } else if (where.what !== 'galaxy') { take(); world.current.enter('galaxy') } else if (chosen.length) { take(); pick([]) } return }
      if (typing) return
      const way = world.current.walking || world.current.moving()       // on the way these keys are steps and no commands
      if (!way && e.shiftKey && e.code === 'KeyA' && !e.ctrlKey) { take(); add_() }
      else if (e.ctrlKey && e.code === 'KeyZ') { take(); undo() } else if (e.ctrlKey && e.code === 'KeyG') { take(); group() } else if (e.ctrlKey && e.code === 'KeyF') { take(); host.current?.parentElement?.querySelector<HTMLInputElement>('.g-find')?.focus() } else if (!way && e.ctrlKey && e.code === 'KeyD') { take(); again() } else if (!way && e.ctrlKey && e.code === 'KeyA') { take(); pick(things.map(t => t.id)) }
      else if (e.ctrlKey || e.altKey || e.metaKey) return
      else if (mode && e.code === 'KeyS') { take(); tool('scale') } else if (e.code === 'KeyG') { take(); tool('translate') } else if (e.code === 'KeyR') { take(); tool('rotate') } else if (e.code === 'KeyT') { take(); tool('scale') } else if (e.code === 'KeyC') { take(); connect() } else if (e.code === 'KeyF') { take(); chosen.length ? fly(chosen) : world.current.home() } else if (e.code === 'KeyE') { take(); enter() } else if (e.code === 'KeyV') { take(); world.current.walk() } else if (e.code === 'KeyO') { take(); keep_('space_move', prefs.value.space_move === 'orbit' ? 'fly' : 'orbit') } else if (e.key === 'Home') { take(); where.what === 'galaxy' ? world.current.home() : world.current.enter('galaxy') } else if (e.key === 'Delete') { take(); drop() }
    }
    addEventListener('keydown', keys, true); return () => removeEventListener('keydown', keys, true)
  })
  const one = chosen.length === 1 ? nodes.find(n => n.id === chosen[0]) as any : null, goals = things.filter(t => t.kind === 'goal').sort((a, b) => (a.data.progress ?? 0) >= 100 ? 1 : (b.data.progress ?? 0) >= 100 ? -1 : 0).slice(0, 6), some = mine()
  const focused = where.what === 'focus' ? nodes.find(n => n.id === where.id) as any : null, coming = Object.entries(arriving.value)
  return <div class={'page g-page in-' + where.what}><div ref={host} class="g-host" onPointerMove={e => { const b = host.current!.getBoundingClientRect(); mouse.current = [e.clientX - b.left, e.clientY - b.top] }} />
    {walking && <i class="g-cross" />}
    <div class="g-left" data-aside><h1>{focused ? focused.title : where.what === 'build' ? 'Workspace' : 'Mindspace'}</h1><input class="field g-find" value={find} placeholder="Find something" aria-label="Find in the Mindspace" onInput={e => seek(e.currentTarget.value)} onKeyDown={e => { if (e.key === 'Enter') { const hit = nodes.find(n => fits(n)); if (hit) fly([hit.id]) } }} />
      <div class="g-kinds">{[['own', 'Yours', '#ffd27a'], ...REMEMBERED].map(([k, n, c]) => <button type="button" key={k} class="t-kind" aria-pressed={!off.includes(k)} onClick={() => hide(off.includes(k) ? off.filter(x => x !== k) : [...off, k])}><i class="p-dot" style={{ background: c }} />{n}</button>)}</div>
      {goals.length > 0 && <div class="g-goals">{goals.map(t => <button type="button" key={t.id} aria-pressed={chosen.includes(t.id)} onClick={() => fly([t.id])}><Ring value={t.data.progress ?? 0} /><span class="cut grow">{t.title}</span>{t.data.due && <small>{t.data.due}</small>}</button>)}</div>}</div>
    <div class="g-where" data-aside><Segments label="Space" options={[['galaxy', 'Galaxy'], ['focus', 'Focus'], ['build', 'Workspace']]} value={where.what} change={space} /></div>
    <div class="g-map" data-aside><canvas ref={map} width={300} height={300} aria-label="Map. A click flies there" onClick={e => { const b = e.currentTarget.getBoundingClientRect(); const x = ((e.clientX - b.left) / b.width - .5) * 2 / .94, z = ((e.clientY - b.top) / b.height - .5) * 2 / .94, r = Math.hypot(x, z); world.current?.to(x * r * 112, z * r * 112) }} /></div>
    {coming.length > 0 && <div class="g-coming" data-aside>{coming.map(([id, p]) => <div key={id}><span>{id === 'list' ? 'Getting the list of free models, once' : 'The model is on its way'}</span><div class="line"><i style={{ transform: `scaleX(${p})` }} /></div></div>)}</div>}
    {view && <div class="g-view" data-aside><h3>How it looks</h3><div class="g-looks">{VIEWS.map(([k, n]) => <button type="button" key={k} class={'v-' + k} aria-pressed={(prefs.value.space_look ?? 'gold') === k} onClick={() => keep_('space_look', k)}><i />{n}</button>)}</div>
      <h3>How you move</h3><Segments label="How you move" options={[['fly', 'Fly'], ['orbit', 'Turn around it']]} value={prefs.value.space_move ?? 'fly'} change={v => keep_('space_move', v)} /><label class="row"><span class="grow">Sound of the space</span><Switch on={!!prefs.value.space_sound} change={v => keep_('space_sound', v)} label="Sound of the space" /></label>
      {hidden.length > 0 && <Button onClick={() => call('space.hide', { ids: [], back: true }).then(load).catch(complain)}>Show {hidden.length} hidden memories again</Button>}</div>}
    <div class="g-tools" data-aside><Button kind="main" icon="plus" onClick={() => { const b = host.current!.getBoundingClientRect(); open({ x: b.width / 2, y: b.height * .34, at: world.current.free() }) }}>Add<kbd>Shift A</kbd></Button>
      <span class="g-bits">{([['translate', 'move', 'Move (G)'], ['rotate', 'turn', 'Turn (R)'], ['scale', 'size', 'Size (S while a tool is on)']] as const).map(([m, i, l]) => <IconButton key={m} icon={i} label={l} aria-pressed={mode === m} disabled={!chosen.length && mode !== m} onClick={() => tool(m)} />)}</span>
      <span class="g-bits"><IconButton icon="link" label="Connect (C)" aria-pressed={joining} disabled={!chosen.length} onClick={connect} /><IconButton icon="group" label="Group, or take the group apart (Ctrl G)" disabled={some.length < 2} onClick={group} /><IconButton icon="copy" label="One more of it (Ctrl D)" disabled={!some.length} onClick={again} /><IconButton icon="trash" label="Take out (Delete)" disabled={!some.length} onClick={drop} /></span>
      <span class="g-bits"><IconButton icon="walk" label="Look with the mouse (V), Escape ends it" onClick={() => world.current.walk()} /><IconButton icon="again" label="Take back (Ctrl Z)" onClick={undo} /><IconButton icon="eye" label="View: look, movement, sound" aria-pressed={view} onClick={() => { adjust(!view); tips(false) }} /><IconButton icon="ask" label="How to get around" aria-pressed={help} onClick={() => { tips(!help); adjust(false) }} /></span></div>
    {help && <div class="g-help" data-aside><dl>{[['W A S D', 'Fly'], ['Space, Ctrl', 'Up and down'], ['Shift', 'Faster'], ['Pull the sky', 'Look around'], ['Right button', 'Turn around it'], ['Wheel', 'Towards the mouse'], ['V', 'Look with the mouse'], ['F', 'Fly to what is chosen'], ['E, double click', 'Go into it'], ['Home, Esc', 'Back to the middle'], ['Shift A', 'Add something'], ['G, R, S', 'Move, turn, size'], ['C', 'Connect']].map(([k, n]) => <div key={k}><dt>{k}</dt><dd>{n}</dd></div>)}</dl></div>}
    {joining && <div class="g-say" data-aside>Now press the one it belongs to</div>}
    {ready && !things.length && !menu && !known.nodes.length && <div class="g-say" data-aside>Press Shift A for your first idea, or tell Jarvis one</div>}
    {menu && <Add at={menu} close={() => open(null)} add={add} connect={connect} />}
    {side ? <aside class="g-side" data-aside><div class="g-top">{some.length > 1 ? <Several list={some} arrange={arrange} group={group} /> : one ? <One key={one.id} n={one} t={own(one.id)} links={links} nodes={nodes} change={change} fly={fly} unlink={(a, b) => call('space.link', { a, b, off: true }).then(join).catch(complain)} tie={tie} enter={() => enter(one.id)} hide={() => drop()} name={(l, label) => call('space.link', { a: l.a, b: l.b, label }).then(join).catch(complain)} keep={() => add([{ kind: 'note', title: one.title.slice(0, 90), body: one.body !== one.title ? one.body : '', data: { from: one.id } }], undefined, [[0, one.id, '']])} /> : null}</div>
      <Talk ids={chosen} chosen={chosen.map(i => nodes.find(n => n.id === i)).filter(Boolean) as any} here={() => world.current?.free()} done={r => load().then(() => { ahead.value = { focus: r.focus, choose: r.choose } })} close={() => aside(false)} /></aside>
      : <button type="button" class="g-open" data-aside onClick={() => aside(true)}><Icon name="chat" />Jarvis</button>}</div>
}

function Several({ list, arrange, group }: { list: Thing[]; arrange: (how: string) => void; group: () => void }) {
  const one = list[0].group && list.every(t => t.group === list[0].group)
  return <section class="g-one"><h3>{list.length} things</h3><p class="dim cut">{list.map(t => t.title || kindOf(t.kind)[1]).join(', ')}</p><div class="row" style="flex-wrap:wrap;gap:8px"><Button onClick={() => arrange('row')}>Row</Button><Button onClick={() => arrange('grid')}>Grid</Button><Button onClick={() => arrange('circle')}>Circle</Button><Button icon="group" onClick={group}>{one ? 'Ungroup' : 'Group'}</Button></div></section>
}
function One({ n, t, links, nodes, change, fly, unlink, tie, enter, hide, name, keep }: { n: any; t?: Thing; links: Link[]; nodes: any[]; change: (i: any[], q?: boolean) => void; fly: (ids: string[]) => void; unlink: (a: string, b: string) => void; tie: (a: string, b: string) => void; enter: () => void; hide: () => void; name: (l: Link, label: string) => void; keep: () => void }) {
  const near = links.filter(l => l.a === n.id || l.b === n.id).map(l => ({ l, o: nodes.find(x => x.id === (l.a === n.id ? l.b : l.a)) })).filter(x => x.o), fresh = t && Date.now() / 1000 - t.made < 6 && !t.title, box = useRef<HTMLInputElement>(null)
  useEffect(() => { if (fresh) { box.current?.focus(); box.current?.select() } }, [])
  if (!t) return <section class="g-one"><h3>{n.title}</h3>{n.body && n.body !== n.title && <p class="text">{n.body}</p>}<small class="dim">{[n.sub, n.when > 0 && when(n.when)].filter(Boolean).join(' · ')}</small><div class="row">{n.kind === 'talk' && <Button icon="chat" onClick={() => show(n.id.slice(5))}>Open it</Button>}<Button icon="star" onClick={enter}>Go into it</Button><Button onClick={keep}>Make it mine</Button><IconButton icon="no" label="Out of this space, he still remembers it" onClick={hide} /></div></section>
  const plain = ['idea', 'goal', 'thought', 'note', 'tasks'].includes(t.kind)
  return <section class="g-one"><div class="row"><Icon name={kindOf(t.kind)[2]} />{plain ? <select class="g-kind" value={t.kind} aria-label="What it is" onChange={e => { const kind = e.currentTarget.value; change([{ id: t.id, kind, data: kind === 'goal' ? { progress: t.data.progress ?? 0 } : kind === 'tasks' ? { items: t.data.items ?? [] } : {} }]) }}>{KINDS.filter(k => ['idea', 'goal', 'thought', 'note', 'tasks'].includes(k[0])).map(k => <option value={k[0]} key={k[0]}>{k[1]}</option>)}</select> : <small class="dim grow">{kindOf(t.kind)[1]}</small>}<span class="grow" /><button type="button" class="link" onClick={enter}>Go into it</button></div>
    <input ref={box} class="g-title" defaultValue={t.title} key={'t' + t.title} aria-label="Name" maxLength={160} placeholder="Name it" onBlur={e => e.currentTarget.value.trim() !== t.title && change([{ id: t.id, title: e.currentTarget.value.trim() }])} onKeyDown={e => e.key === 'Enter' && e.currentTarget.blur()} />
    <textarea class="field" defaultValue={t.body} key={'b' + t.body} rows={t.body ? Math.min(9, 2 + Math.ceil(t.body.length / 42)) : 2} placeholder="Write about it. # makes a heading, - a list, [[name]] a connection" aria-label="Words" onBlur={e => { const body = e.currentTarget.value; if (body === t.body) return; change([{ id: t.id, body }]); for (const m of body.matchAll(/\[\[([^\]]{2,80})\]\]/g)) { const hit = nodes.find(x => x.title.toLowerCase() === m[1].trim().toLowerCase()); if (hit && hit.id !== t.id && !links.some(l => [l.a, l.b].includes(hit.id) && [l.a, l.b].includes(t.id))) tie(t.id, hit.id) } }} />
    {t.kind === 'goal' && <input class="field" defaultValue={t.data.due ?? ''} key={'d' + t.data.due} placeholder="Until when" aria-label="Until when" onBlur={e => e.currentTarget.value !== (t.data.due ?? '') && change([{ id: t.id, data: { due: e.currentTarget.value } }])} />}
    <div class="g-colours"><button type="button" class="g-dot" aria-label="Its own colour" aria-pressed={!t.colour} style={{ background: kindOf(t.kind)[3] }} onClick={() => change([{ id: t.id, colour: '' }])} />{Object.entries(COLOURS).map(([c, v]) => <button type="button" key={c} class="g-dot" aria-label={c} aria-pressed={t.colour === c} style={{ background: v }} onClick={() => change([{ id: t.id, colour: c }])} />)}</div>
    {near.length > 0 && <div class="g-links">{near.map(({ l, o }) => <div class="row" key={l.a + l.b}><i class="p-dot" style={{ background: o.hex }} /><button type="button" class="link cut grow" onClick={() => fly([o.id])}>{o.title}</button><input class="g-why" defaultValue={l.label} placeholder="why" aria-label={`Why it belongs to ${o.title}`} maxLength={60} onBlur={e => e.currentTarget.value !== l.label && name(l, e.currentTarget.value)} /><IconButton icon="x" label="Take the connection away" onClick={() => unlink(l.a, l.b)} /></div>)}</div>}</section>
}
function Talk({ ids, chosen, here, done, close }: { ids: string[]; chosen: Thing[]; here: () => number[]; done: (r: any) => void; close: () => void }) {
  const [said, hear] = useState<{ who: string; body: string; did?: string }[]>([]), [text, type] = useState(''), [busy, wait] = useState(false), end = useRef<HTMLDivElement>(null)
  useEffect(() => { call('space.load').then(d => hear(d.said)).catch(() => { }) }, [changed.value])
  useEffect(() => { end.current?.scrollTo({ top: 1e9, behavior: quiet.value ? 'auto' : 'smooth' }) }, [said, busy])
  const send = (words: string) => { const message = words.trim(); if (!message || busy) return; type(''); wait(true); hear(l => [...l, { who: 'user', body: message }]); call('spacetalk.say', { message, chosen: ids, here: here() }).then(r => { hear(l => [...l, { who: 'assistant', body: r.say, did: /^(changed|put|took|connected|made|“)/.test(r.did) ? r.did : '' }]); done(r) }).catch(complain).finally(() => wait(false)) }
  return <section class="g-talk"><header><h3 class="grow">Jarvis</h3><IconButton icon="x" label="Close the side" onClick={close} /></header><div class="g-said" ref={end}>{!said.length && <div class="g-try">{SAMPLE.map(s => <button type="button" key={s} onClick={() => s.includes('…') ? type(s.replace('…', '')) : send(s)}>{s}</button>)}</div>}{said.map((s, i) => <p key={i} class={'text ' + s.who}>{s.body}{s.did && i === said.length - 1 && <button type="button" class="link" onClick={() => call('space.undo').then(() => hear(l => l.map((x, n) => n === i ? { ...x, did: '' } : x))).catch(complain)}>Take it back</button>}</p>)}{busy && <p class="assistant"><i class="spin" /></p>}</div>
    {chosen.length > 0 && <small class="g-about cut"><Icon name={kindOf(chosen[0].kind)[2]} />{chosen.length > 1 ? `${chosen.length} things` : chosen[0].title || kindOf(chosen[0].kind)[1]}</small>}
    <form onSubmit={e => { e.preventDefault(); send(text) }}><input class="field grow" value={text} placeholder={chosen.length ? 'What shall be different?' : 'Ask, or tell him what to do here'} aria-label="Say something to Jarvis about the Mindspace" onInput={e => type(e.currentTarget.value)} /><IconButton icon="send" label="Send" type="submit" disabled={!text.trim() || busy} /></form></section>
}

/** Shift A. Typing looks for what can be put in and for 3D models at the same time. */
function Add({ at, close, add, connect }: { at: { x: number; y: number; at: number[] }; close: () => void; add: (items: any[], at?: number[], ties?: any[]) => Promise<Thing[]>; connect: () => void }) {
  const [q, type] = useState(''), [what, need] = useState(''), [found, show_] = useState<any[]>([]), [seeking, seek] = useState(false), [shots, see] = useState<any[]>([]), [busy, wait] = useState(false), [pos, move] = useState(0), box = useRef<HTMLDivElement>(null), query = q.trim()
  const put = (items: any[]) => { close(); return add(items, at.at) }
  const file = (kind: string) => call<string[]>('space.pick', { kind }).then(async paths => { if (!paths.length) return; wait(true); const items = []; for (const path of paths) items.push(await call('space.file', { path })); put(items) }).catch(complain).finally(() => wait(false))
  const build = (name: string, params: object) => { wait(true); call(name, params).then(i => put([i])).catch(complain).finally(() => wait(false)) }
  const start = (k: string) => {
    if (k === 'connection') { close(); connect(); return }
    if (['document', 'audio', 'folder'].includes(k)) return file(k)
    if (['model', 'image', 'website', 'video', 'chart', 'widget'].includes(k)) { need(k); type(''); setTimeout(() => box.current?.querySelector('input')?.focus(), 0); return }
    put([{ kind: k, title: k === 'whiteboard' ? 'Whiteboard' : query && !KINDS.some(x => x[1].toLowerCase().includes(query.toLowerCase())) ? query : '', body: '', data: k === 'goal' ? { progress: 0 } : ['tasks', 'timeline'].includes(k) ? { items: [] } : {} }])
  }
  const rows = what ? [] : [...KINDS, ['connection', 'Connection', 'link', '#8fd3ff'] as any].filter(k => k[1].toLowerCase().includes(query.toLowerCase()))
  useEffect(() => { move(0); if (what && what !== 'model' || query.length < 2) { show_([]); return } let here = true; const t = setTimeout(() => { seek(true); call('space.models', { query }).then(r => here && show_(r)).catch(() => { }).finally(() => here && seek(false)) }, 300); return () => { here = false; clearTimeout(t) } }, [query, what])
  const pictures = () => { if (!query) return; wait(true); call('space.pictures', { query }).then(see).catch(complain).finally(() => wait(false)) }
  const enter = (e: Event) => { e.preventDefault(); if (!what) { if (rows[pos]) start(rows[pos][0]); else if (found[0]) real(found[0]) } else if (what === 'model') { found[0] && real(found[0]) } else if (what === 'image') pictures(); else if (query) what === 'website' || what === 'video' ? build('space.site', { address: query }) : build('space.make', { kind: what, request: query }) }
  const real = (m: any) => put([{ kind: 'model', title: m.name.length > 2 ? m.name : query, data: { asset: m.asset, by: m.by, licence: m.licence, url: m.url } }])
  const hint = ({ '': 'Add something, or search 3D models', model: 'What should stand there?', image: 'Search pictures on the web', website: 'Address of the site', video: 'Address of a YouTube video', chart: 'What should it compare?', widget: 'What do you need? A timer, a quiz …' } as any)[what]
  useEffect(() => { box.current?.querySelector('input')?.focus(); const out = (e: PointerEvent) => { if (!box.current?.contains(e.target as Node)) close() }; addEventListener('pointerdown', out, true); return () => removeEventListener('pointerdown', out, true) }, [])
  const W = host_width(), left = Math.max(12, Math.min(at.x - 30, W - 392)), top = Math.max(54, Math.min(at.y - 20, innerHeight - 520))
  return <div ref={box} class="g-add" data-aside style={{ left: left + 'px', top: top + 'px' }} role="dialog" aria-label="Add"><form onSubmit={enter} class="row">{what && <IconButton icon="left" label="Back" onClick={() => { need(''); type(''); see([]) }} />}<input class="grow" value={q} placeholder={hint} aria-label={hint} onInput={e => type(e.currentTarget.value)} onKeyDown={e => { if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); move((pos + (e.key === 'ArrowDown' ? 1 : -1) + rows.length) % Math.max(1, rows.length)) } if (e.key === 'Backspace' && !q && what) need('') }} />{(busy || seeking) && <i class="spin" />}</form>
    <div class="g-pick">{rows.length > 0 && <div class="g-what">{rows.map((k: any, i) => <button type="button" key={k[0]} aria-selected={i === pos && !!query} onClick={() => start(k[0])}><i style={{ color: k[3] }}><Icon name={k[2]} /></i>{k[1]}</button>)}</div>}
      {(what === 'image' || what === 'video' || what === 'chart') && <Button icon="folder" onClick={() => file(what)}>{what === 'chart' ? 'From a table on this PC' : 'From this PC'}</Button>}
      {seeking && !found.length && <small class="dim row"><i class="spin" />Looking through the free models</small>}
      {found.length > 0 && <div class="g-models">{found.map(m => <button type="button" key={m.asset} title={[m.name, m.by, m.licence].filter(Boolean).join(', ')} onClick={() => real(m)}>{m.picture ? <Thumb url={m.picture} /> : <i class="g-thumb g-own"><Icon name="models" /></i>}<span class="cut">{m.name}</span></button>)}</div>}
      {shots.length > 0 && <div class="g-models">{shots.map(p => <button type="button" key={p.id} title={p.title} onClick={() => put([{ kind: 'image', title: p.title, data: { photo: p.id, by: p.by, url: p.url } }])}><Photo id={p.id} /><span class="cut">{p.title}</span></button>)}</div>}
      {!what && query.length > 1 && !rows.length && <div class="chips"><button type="button" onClick={() => put([{ kind: 'idea', title: query, body: '' }])}>As an idea: {query.slice(0, 40)}</button><button type="button" onClick={() => put([{ kind: 'note', title: query, body: '' }])}>As a note</button></div>}</div></div>
}
const host_width = () => document.querySelector('.g-host')?.clientWidth ?? innerWidth
function Thumb({ url }: { url: string }) { const [src, set] = useState(''); useEffect(() => { let here = true; url && call('space.thumb', { url }).then(s => here && set(s)).catch(() => { }); return () => { here = false } }, [url]); return <i class="g-thumb" style={src ? { backgroundImage: `url(${src})` } : undefined} /> }
function Photo({ id }: { id: string }) { const [src, set] = useState(''); useEffect(() => { let here = true; call('app.photo', { id }).then(d => here && set('data:image/jpeg;base64,' + d)).catch(() => { }); return () => { here = false } }, [id]); return <i class="g-thumb" style={src ? { backgroundImage: `url(${src})` } : undefined} /> }
