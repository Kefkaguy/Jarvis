// Files as an answer: the folders of this PC as particles, alight where something was found, and the files themselves beneath.
import { signal } from '@preact/signals'
import { useEffect, useMemo, useRef, useState } from 'preact/hooks'
import { call } from './bridge'
import { size, when } from './format'
import { shape, start } from './morph'
import { Button, complain, Icon, IconButton, toast } from './ui'

const FOLDER = 'folder'
interface Found { id: number; name: string; folder: string; kind: string; size: number; at: number; match?: string; text?: string }
interface Label { name: string; path: string; at: number[]; hits: number; files: number; level: number }
const ICON: Record<string, string> = { document: 'file', picture: 'image', video: 'video', audio: 'music', code: 'bolt', model: 'models', archive: 'archive', folder: 'folder', program: 'panel', other: 'file' }
const MANY: Record<string, string> = { document: 'Documents', picture: 'Pictures', video: 'Videos', audio: 'Audio', code: 'Code', model: '3D', archive: 'Archives', folder: 'Folders', program: 'Programs', other: 'Other' }
const inside = (folder: string, top: string) => folder === top || folder.startsWith(top + '\\')

/** Only one tree lives at a time, and only while it can be seen. */
const alive = signal('')
export function Tree({ hits, place, focus, tall = 300, waiting }: { hits: number[]; place?: { at: string; go: (path: string) => void }; focus?: number | null; tall?: number; waiting?: boolean }) {
  const me = useMemo(() => 't' + Math.random(), []), box = useRef<HTMLDivElement>(null), canvas = useRef<HTMLCanvasElement>(null), cloud = useRef<ReturnType<typeof start>>(null)
  const [labels, name] = useState<Label[]>([]), spots = useRef<Record<string, number[]>>({}), tags = useRef<(HTMLElement | null)[]>([]), now = useRef<Label[]>([]), widths = useRef<number[]>([]), on = alive.value === me, at = place?.at ?? ''
  now.current = labels
  useEffect(() => {
    const eye = new IntersectionObserver(e => { if (e[0].isIntersecting) alive.value = me; else if (alive.value === me) alive.value = '' }, { threshold: .25 })
    eye.observe(box.current!); return () => { eye.disconnect(); if (alive.value === me) alive.value = '' }
  }, [])
  useEffect(() => {
    if (!on) return
    let gone = false
    call('app.filemap', { closed: true }).then(s => {
      if (gone || !canvas.current) return
      cloud.current = start(canvas.current, shape(s.points, s.wide), { sway: .1, tilt: .12, tell: where => { const used: number[][] = []; now.current.map((l, i) => ({ l, i })).sort((a, b) => (b.l.hits ? 1 : 0) - (a.l.hits ? 1 : 0) || a.l.level - b.l.level || b.l.files - a.l.files).forEach(({ l, i }) => { const t = tags.current[i]; if (!t) return; const [x, y, p] = where(l.at), w = (widths.current[i] ||= t.offsetWidth) / 2 + 3, clash = used.some(u => Math.abs(u[0] - x) < u[2] + w && Math.abs(u[1] - y) < 17); if (!clash) used.push([x, y, w]); t.style.transform = `translate(${x.toFixed(1)}px,${y.toFixed(1)}px) translate(-50%,-50%)`; t.style.opacity = clash ? '0' : String(Math.max(0, p * 3.2 - 2.2)) }) } })
    }).catch(() => { /* the list says the same */ })
    return () => { gone = true; cloud.current?.stop(); cloud.current = null; name([]) }
  }, [on])
  useEffect(() => {
    if (!on || waiting) return
    let gone = false
    const c = box.current!, wide = Math.min(3.2, c.clientWidth / c.clientHeight * 1.06)
    const turn = setTimeout(() => call('app.filemap', { hits, inside: at, wide }).then(s => { if (gone) return; widths.current = []; name(s.labels); spots.current = s.spots ?? {}; cloud.current?.become(shape(s.points, s.wide)) }).catch(() => { /* see above */ }), labels.length ? 0 : 900)
    return () => { gone = true; clearTimeout(turn) }
  }, [on, at, hits.join(), waiting])
  useEffect(() => { cloud.current?.light(focus ? spots.current[focus] : undefined) }, [focus])
  return <div class="t-stage" ref={box} style={{ height: tall + 'px' }} onPointerMove={() => cloud.current?.wake()}>
    {on && <canvas ref={canvas} aria-hidden="true" />}
    {on && labels.map((l, i) => <button type="button" key={l.path + i} ref={e => { tags.current[i] = e }} class={'t-tag l' + l.level + (l.hits ? ' lit' : '')} style="opacity:0" disabled={!place} title={l.path || undefined}
      onPointerEnter={() => cloud.current?.light(l.at)} onPointerLeave={() => cloud.current?.light()} onClick={() => place?.go(l.level ? l.path : '')}>{l.name}{l.hits > 0 && <b>{l.hits}</b>}</button>)}
  </div>
}

/** Set by the side, which knows the cards. Importing it here would go round in a circle. */
export const bring: { put?: (id: string, c: any) => void } = {}
const import_ = (f: Found, c: any) => bring.put?.('file ' + f.id, c)
const pictures = new Map<number, Promise<string>>()
function Face({ f }: { f: Found }) {
  const [src, set] = useState('')
  useEffect(() => { let here = true; set(''); if (f.kind === 'picture') { let p = pictures.get(f.id); if (!p) pictures.set(f.id, p = call('app.thumb', { id: f.id }).catch(() => '')); p.then(d => here && d && set('data:image/jpeg;base64,' + d)) } return () => { here = false } }, [f.id])
  return <span class={'t-face k-' + f.kind}>{src ? <img src={src} alt="" draggable={false} /> : <Icon name={ICON[f.kind] ?? 'file'} />}</span>
}
const open = (f: Found, show = false) => call('app.file_open', { id: f.id, show }).then(r => r === 'shown' && !show && toast('Shown in its folder', 'Jarvis does not start programs from a list.')).catch(complain)

export function FileList({ items, near, point, most = 6 }: { items: Found[]; near?: (f: Found) => void; point?: (id: number | null) => void; most?: number }) {
  const [all, grow] = useState(false), rows = all ? items : items.slice(0, most)
  return <><div class="t-list">{rows.map((f, i) => <div class="t-row" key={f.id} style={{ '--i': Math.min(i, 8) } as any} onPointerEnter={() => point?.(f.id)} onPointerLeave={() => point?.(null)}>
    <button type="button" class="t-open" onClick={() => open(f)} title={`${f.folder}\\${f.name}`}><Face f={f} /><span class="t-words"><b>{f.name}</b>{f.match !== 'name' && f.text ? <span>{f.text}</span> : <span>{f.folder.split('\\').slice(-3).join(' / ')}</span>}</span></button>
    <span class="t-side"><span class="mono">{when(f.at)}</span><span class="mono">{f.kind === FOLDER ? 'Folder' : size(f.size)}</span></span>
    <span class="t-tools">{/\.(csv|tsv)$/i.test(f.name) && <IconButton icon="system" label="Show as a chart" onClick={() => call('app.chart_file', { id: f.id }).then(c => import_(f, c)).catch(complain)} />}{near && <IconButton icon="search" label="Similar files" onClick={() => near(f)} />}<IconButton icon="folder" label="Show in its folder" onClick={() => open(f, true)} /></span></div>)}</div>
    {items.length > most && !all && <button type="button" class="link t-more" onClick={() => grow(true)}>Show all {items.length}</button>}</>
}

/** Before he may look anywhere, the owner says where. */
export function Allow({ usual, done }: { usual: { path: string; name: string }[]; done: (folders: any[]) => void }) {
  const [list, set] = useState(usual.map(u => ({ ...u, on: true }))), [busy, wait] = useState(false)
  const more = () => call('app.folder_pick').then(p => p && set([...list.filter(l => l.path !== p), { path: p, name: p.split('\\').pop() || p, on: true }])).catch(complain)
  return <div class="t-allow"><p>Names, dates and what is written in documents go into an index that stays on this PC. Files that hold passwords or keys are never read, and you can take a folder back at any time.</p>
    <div class="picks">{list.map(l => <button type="button" role="checkbox" key={l.path} aria-checked={l.on} title={l.path} onClick={() => set(list.map(x => x === l ? { ...x, on: !x.on } : x))}>{l.name}</button>)}<button type="button" onClick={more}>Another folder</button></div>
    <div class="row" style="gap:8px"><Button kind="main" icon="check" busy={busy} onClick={() => { wait(true); call('app.everything').then(r => done(r.folders)).catch(complain).finally(() => wait(false)) }}>Allow the whole PC</Button><Button busy={busy} disabled={!list.some(l => l.on)} onClick={() => { wait(true); call('app.folders', { paths: list.filter(l => l.on).map(l => l.path) }).then(r => done(r.folders)).catch(complain).finally(() => wait(false)) }}>Only the chosen folders</Button></div></div>
}

export function Files({ c }: { c: any }) {
  const [card, show] = useState<any>(c), [past, keep] = useState<any[]>([]), [kind, only] = useState(''), [at, go] = useState(''), [focus, point] = useState<number | null>(null), [state, tell] = useState('')
  const items: Found[] = card.items, here = items.filter(f => (!kind || f.kind === kind) && (!at || inside(f.folder, at)))
  const kinds = Object.entries(items.reduce((n: Record<string, number>, f) => ({ ...n, [f.kind]: (n[f.kind] ?? 0) + 1 }), {})).sort((a, b) => b[1] - a[1])
  const near = (f: Found) => call('app.look', { like: f.id }).then(r => { keep([...past, card]); show({ ...r, title: f.name, like: true }); only(''); go('') }).catch(complain)
  const allowed = async () => {
    tell('Looking through your folders')
    for (let i = 0; i < 240; i++) {
      await new Promise(r => setTimeout(r, 700))
      const s = await call('app.folders').then(r => r.index).catch(() => null)
      if (s?.files) tell(`${s.files.toLocaleString('en')} files found`)
      if (s?.files && (!s.busy || s.left)) break      // names are known, reading goes on by itself
    }
    call('app.find', { request: card.request }).then(r => show(r)).catch(complain).finally(() => tell(''))
  }
  if (card.allow) return <section class="card t-card"><Tree hits={[]} tall={190} waiting />{state ? <div class="row t-state"><i class="spin" />{state}</div> : <Allow usual={card.allow} done={allowed} />}</section>
  return <section class="card t-card"><Tree hits={here.map(f => f.id)} place={{ at, go }} focus={focus} tall={items.length ? 300 : 170} />
    {(past.length > 0 || kinds.length > 1 || at) && <div class="row t-bar">{past.length > 0 && <IconButton icon="left" label="Back" onClick={() => { show(past[past.length - 1]); keep(past.slice(0, -1)) }} />}{card.like && <span class="cut t-like">Like <b>{card.title}</b></span>}
      {kinds.length > 1 && [['', items.length] as [string, number], ...kinds].map(([k, n]) => <button type="button" key={k} class="t-kind" aria-pressed={kind === k} onClick={() => only(k)}>{k ? MANY[k] ?? k : 'All'}<small>{n}</small></button>)}
      {at && <button type="button" class="t-kind" aria-pressed="true" onClick={() => go('')}>{at.split('\\').pop()}<Icon name="x" /></button>}</div>}
    {card.inside && !at && <p class="t-in">{card.count > items.length ? `The newest ${items.length} of ${card.count}` : `${card.count} in ${card.title}`}</p>}{here.length ? <FileList key={card.title + kind + at} items={here} near={near} point={point} /> : <p class="dim t-none">{items.length ? 'Nothing of it lies here.' : card.named ? 'Perhaps it lies in a folder I may not look into yet. You choose them under Settings, Permissions.' : 'Nothing like that in the folders I may look into.'}</p>}</section>
}
