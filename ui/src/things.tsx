// What a thing of the galaxy is once one stands before it: a list to tick off, a board to draw on, a video, a chart. Everything here can be used where it stands.
import { useEffect, useRef, useState } from 'preact/hooks'
import { call } from './bridge'
import { Card } from './cards'
import { Chart } from './charts'
import { Markdown } from './markdown'
import { colour } from './themes'
import { Button, complain, Icon, IconButton, toast } from './ui'

export interface Thing { id: string; kind: string; title: string; body: string; data: any; at: number[]; colour: string; group: string; made: number; changed: number }
export const KINDS: [string, string, string, string][] = [       // kind, name, icon, the colour of its star
  ['idea', 'Idea', 'idea', '#ffd27a'], ['goal', 'Goal', 'flag', '#7ddba0'], ['thought', 'Thought', 'bubble', '#b59cff'], ['note', 'Note', 'file', '#cfe3f5'], ['tasks', 'Tasks', 'list', '#8fe0c8'], ['timeline', 'Timeline', 'path', '#9db8ff'],
  ['model', '3D model', 'models', '#7fd0ff'], ['image', 'Image', 'image', '#ffb3a1'], ['document', 'Document', 'file', '#dfe6ee'], ['folder', 'Folder', 'folder', '#f0c987'], ['website', 'Website', 'globe', '#79c7ff'], ['video', 'Video', 'video', '#ff8f8f'], ['audio', 'Audio', 'sound', '#f2a6e0'],
  ['chart', 'Chart', 'chart', '#8be3ef'], ['whiteboard', 'Whiteboard', 'board', '#ffffff'], ['code', 'Code snippet', 'code', '#a6e36f'], ['widget', 'Widget', 'widget', '#ffc46b']]
export const COLOURS: Record<string, string> = { blue: '#58c0ff', teal: '#4fd8c4', green: '#7ddba0', amber: '#ffb454', red: '#ff7d6b', violet: '#b59cff', white: '#f4f7fa' }
export const kindOf = (k: string) => KINDS.find(x => x[0] === k) ?? KINDS[3]
type Edit = (data: any, quietly?: boolean) => void
/** Notes are written like in Obsidian: headings, lists, boxes to tick, and [[names]] that lead to another thing. */
function Words({ text, fly }: { text: string; fly: (name: string) => void }) {
  const parts = text.split(/(\[\[[^\]]{2,80}\]\])/g)
  if (parts.length < 2) return <div class="g-words text"><Markdown text={text} /></div>
  return <div class="g-words text">{parts.map((p, i) => p.startsWith('[[') ? <button type="button" key={i} class="g-wiki" onClick={() => fly(p.slice(2, -2).trim())}>{p.slice(2, -2)}</button> : p.trim() ? p.includes('\n') || /^\s*[#>-]/.test(p) ? <Markdown key={i} text={p} /> : <span key={i}>{p}</span> : ' ')}</div>
}
const open = (t: Thing) => call('space.open', { id: t.id }).then(r => r === 'shown' && toast('Shown in its folder', 'Programs are not started from here.')).catch(complain)
const size = (n: number) => n > 1e9 ? (n / 1e9).toFixed(1) + ' GB' : n > 1e6 ? (n / 1e6).toFixed(1) + ' MB' : Math.max(1, Math.round(n / 1e3)) + ' KB'

export function Ring({ value, big }: { value: number; big?: boolean }) { const r = 15, c = 2 * Math.PI * r; return <svg class={'g-ring' + (big ? ' big' : '')} viewBox="0 0 36 36" role="img" aria-label={`${value} percent`}><circle cx="18" cy="18" r={r} /><circle class="on" cx="18" cy="18" r={r} style={{ strokeDasharray: c, strokeDashoffset: c * (1 - value / 100) }} /><text x="18" y="21.500">{value}</text></svg> }

function List({ t, edit }: { t: Thing; edit: Edit }) {
  const [text, type] = useState(''), items: any[] = t.data.items ?? [], done = items.filter(i => i.done).length
  const add = (e: Event) => { e.preventDefault(); if (text.trim()) { edit({ items: [...items, { text: text.trim() }] }); type('') } }
  return <><div class="g-list">{items.map((i, n) => <div class="row" key={n + i.text}><button type="button" role="checkbox" aria-checked={!!i.done} class="a-tick grow" onClick={() => edit({ items: items.map((x, k) => k === n ? { ...x, done: !x.done } : x) }, true)}><i>{i.done && <Icon name="check" />}</i><span>{i.text}</span></button><IconButton icon="x" label={'Take out ' + i.text} onClick={() => edit({ items: items.filter((_, k) => k !== n) })} /></div>)}</div>
    <form onSubmit={add}><input class="field" value={text} placeholder="One more" aria-label="New entry" onInput={e => type(e.currentTarget.value)} /></form>{items.length > 0 && <div class="line"><i style={{ transform: `scaleX(${done / items.length})` }} /></div>}</>
}
function Times({ t, edit }: { t: Thing; edit: Edit }) {
  const items: any[] = t.data.items ?? [], [when, at] = useState(''), [text, type] = useState('')
  const add = (e: Event) => { e.preventDefault(); if (text.trim()) { edit({ items: [...items, { when: when.trim(), text: text.trim() }].sort((a, b) => /^\d{4}/.test(a.when ?? '') && /^\d{4}/.test(b.when ?? '') ? a.when.localeCompare(b.when) : 0) }); at(''); type('') } }
  return <><div class="g-times">{items.map((i, n) => <div key={n + i.text}><b class="mono">{i.when || '·'}</b><span>{i.text}</span><IconButton icon="x" label={'Take out ' + i.text} onClick={() => edit({ items: items.filter((_, k) => k !== n) })} /></div>)}</div><form class="row" onSubmit={add}><input class="field" style="width:104px" value={when} placeholder="When" aria-label="When" onInput={e => at(e.currentTarget.value)} /><input class="field grow" value={text} placeholder="What happens" aria-label="What happens" onInput={e => type(e.currentTarget.value)} /><button hidden type="submit" /></form></>
}
/** Strokes are kept as points, so that they stay sharp from every distance. */
function Board({ t, edit }: { t: Thing; edit: Edit }) {
  const canvas = useRef<HTMLCanvasElement>(null), lines = useRef<any[]>(t.data.lines ?? []), now = useRef<any>(null), [pen, take] = useState('white'), [wide, width] = useState(3)
  const W = 1200, H = 720, paint = () => { const c = canvas.current; if (!c) return; const g = c.getContext('2d')!; g.clearRect(0, 0, W, H); g.lineCap = g.lineJoin = 'round'; for (const l of [...lines.current, ...(now.current ? [now.current] : [])]) { g.globalCompositeOperation = l.c === 'rub' ? 'destination-out' : 'source-over'; g.strokeStyle = COLOURS[l.c] ?? '#fff'; g.lineWidth = l.w * 2; g.beginPath(); for (let i = 0; i < l.p.length; i += 2) i ? g.lineTo(l.p[i], l.p[i + 1]) : g.moveTo(l.p[0], l.p[1]); if (l.p.length === 2) g.lineTo(l.p[0] + .1, l.p[1]); g.stroke() } g.globalCompositeOperation = 'source-over' }
  useEffect(() => { lines.current = t.data.lines ?? []; paint() }, [t.data.lines])
  const at = (e: PointerEvent) => [Math.round(e.offsetX / canvas.current!.clientWidth * W), Math.round(e.offsetY / canvas.current!.clientHeight * H)]
  const begin = (e: PointerEvent) => { canvas.current!.setPointerCapture(e.pointerId); now.current = { c: pen, w: pen === 'rub' ? 18 : wide, p: at(e) }; paint() }, go = (e: PointerEvent) => { if (!now.current) return; const p = at(e), q = now.current.p; if (Math.abs(p[0] - q[q.length - 2]) + Math.abs(p[1] - q[q.length - 1]) > 3) { q.push(...p); paint() } }, end = () => { if (!now.current) return; lines.current = [...lines.current, now.current]; now.current = null; edit({ lines: lines.current }, true) }
  return <><canvas ref={canvas} class="g-board" width={W} height={H} onPointerDown={begin} onPointerMove={go} onPointerUp={end} onPointerCancel={end} aria-label="Draw here" />
    <div class="row g-pens">{['white', 'blue', 'green', 'amber', 'red'].map(c => <button type="button" key={c} class="g-dot" aria-label={c} aria-pressed={pen === c} style={{ background: COLOURS[c] }} onClick={() => take(c)} />)}<button type="button" class="link" aria-pressed={pen === 'rub'} onClick={() => take('rub')}>Rub out</button><input type="range" class="range" min={1} max={10} value={wide} aria-label="Width of the pen" style={{ width: '80px', '--p': (wide - 1) / 9 * 100 + '%' } as any} onInput={e => width(+e.currentTarget.value)} /><span class="grow" /><button type="button" class="link" onClick={() => { lines.current = lines.current.slice(0, -1); edit({ lines: lines.current }, true) }}>Undo</button></div></>
}
function Sound({ t }: { t: Thing }) { const [src, set] = useState(''), [busy, wait] = useState(false); return src ? <audio src={src} controls autoPlay style="width:100%" /> : <Button icon="play" busy={busy} onClick={() => { wait(true); call('space.sound', { id: t.id }).then(set).catch(complain).finally(() => wait(false)) }}>Play</Button> }
function Film({ t }: { t: Thing }) {
  const [on, play] = useState(false), v = t.data.video
  if (!v) return <div class="g-film"><Icon name="video" /><Button icon="play" onClick={() => open(t)}>Play</Button><small class="dim">{size(t.data.size ?? 0)}</small></div>
  return on ? <iframe class="g-frame" title={t.title} sandbox="allow-scripts allow-same-origin allow-presentation" allow="autoplay; fullscreen; encrypted-media" src={`https://www.youtube-nocookie.com/embed/${v}?autoplay=1&rel=0`} /> : <button type="button" class="g-film" aria-label="Play" onClick={() => play(true)}><i class="g-play"><Icon name="play" fill /></i></button>
}
/** A model of Sketchfab lives in its own closed frame and floats there without a background. Its picture stands for it until somebody wants to turn it. */
function Sketch({ t }: { t: Thing }) {
  const [src, set] = useState(''), [on, play] = useState(true)
  useEffect(() => { let here = true; t.data.picture && call('space.thumb', { url: t.data.picture }).then(s => here && set(s)).catch(() => { }); return () => { here = false } }, [t.data.picture])
  return <div class="g-sketch">{src && <img src={src} alt="" draggable={false} />}{on && <iframe class="g-frame" title={t.title} sandbox="allow-scripts allow-same-origin" allow="autoplay; fullscreen" referrerpolicy="no-referrer" src={`https://sketchfab.com/models/${t.data.sketch}/embed?autostart=1&autospin=0.15&transparent=1&dnt=1&ui_theme=dark&ui_infos=0&ui_stop=0&ui_inspector=0&ui_help=0&ui_settings=0&ui_vr=0&ui_ar=0&ui_annotations=0&ui_hint=0&ui_watermark=1`} />}</div>
}
function Shot({ t }: { t: Thing }) { const [src, set] = useState(t.data.src ?? ''); useEffect(() => { let here = true; if (t.data.src) set(t.data.src); else if (t.data.photo) call('app.photo', { id: t.data.photo }).then(d => here && set('data:image/jpeg;base64,' + d)).catch(() => { }); return () => { here = false } }, [t.data.src, t.data.photo]); return src ? <img class="g-shot" src={src} alt={t.title} draggable={false} /> : <p class="dim">This picture is not kept any more.</p> }
function Lines({ t, edit }: { t: Thing; edit: Edit }) { const [text, type] = useState(t.data.code ?? ''); useEffect(() => { type(t.data.code ?? '') }, [t.data.code]); return <><textarea class="g-code" spellcheck={false} value={text} aria-label="Code" rows={Math.min(22, Math.max(5, text.split('\n').length + 1))} placeholder="Write or paste code" onInput={e => type(e.currentTarget.value)} onBlur={() => text !== (t.data.code ?? '') && edit({ code: text })} onKeyDown={e => { if (e.key === 'Tab') { e.preventDefault(); const b = e.currentTarget, s = b.selectionStart; b.setRangeText('  ', s, b.selectionEnd, 'end'); type(b.value) } }} /><Button kind="plain" icon="copy" onClick={() => call('app.copy', { text }).then(() => toast('Copied'))}>Copy</Button></> }

function Inside({ t, edit, fly }: { t: Thing; edit: Edit; fly: (name: string) => void }) {
  const d = t.data, body = t.body && <Words text={t.body} fly={fly} />
  if ((t as any).lent) return body || null
  switch (t.kind) {
    case 'goal': return <div class="row g-goal"><Ring value={d.progress ?? 0} big /><div class="grow">{body}{d.due && <small class="dim">Until {d.due}</small>}<input type="range" class="range" min={0} max={100} step={5} value={d.progress ?? 0} aria-label="Progress" style={{ '--p': (d.progress ?? 0) + '%' } as any} onChange={e => edit({ progress: +e.currentTarget.value })} /></div></div>
    case 'tasks': return <>{body}<List t={t} edit={edit} /></>
    case 'timeline': return <>{body}<Times t={t} edit={edit} /></>
    case 'image': return <><Shot t={t} />{d.by && <small class="dim">{d.by}</small>}</>
    case 'document': return <>{d.text ? <pre class="g-text text">{d.text}</pre> : <p class="dim">{d.name}</p>}<div class="row"><Button icon="out" onClick={() => open(t)}>Open</Button><small class="dim">{size(d.size ?? 0)}</small></div></>
    case 'folder': return <><div class="g-files">{(d.entries ?? []).map((e: any) => <span key={e.name}><Icon name={e.folder ? 'folder' : 'file'} /><span class="cut">{e.name}</span></span>)}</div><Button icon="folder" onClick={() => open(t)}>Open the folder</Button></>
    case 'website': return <>{d.about && <p class="g-words">{d.about}</p>}{body}<div class="row"><Button icon="out" onClick={() => open(t)}>Open</Button><small class="dim cut">{d.host}</small></div></>
    case 'video': return <Film t={t} />
    case 'audio': return <>{body}<Sound t={t} /></>
    case 'chart': return d.card ? <Chart c={d.card} /> : null
    case 'whiteboard': return <Board t={t} edit={edit} />
    case 'code': return <Lines t={t} edit={edit} />
    case 'widget': return d.card ? <Card c={d.card} /> : null
    case 'model': return <><Sketch t={t} />{d.by && <small class="dim">{d.by}, Sketchfab</small>}</>
    default: return body || <p class="dim g-words">Tell Jarvis more about it, or write it in the panel.</p>
  }
}
export function Unfolded({ t, edit, fly }: { t: Thing; edit: Edit; fly: (name: string) => void }) {
  const lent = (t as any).lent, [, name, icon, own] = kindOf(lent ? ({ project: 'idea', task: 'tasks', goal: 'goal' } as any)[t.kind] ?? 'note' : t.kind)
  return <div class="g-in" style={{ '--own': (t as any).hex ?? COLOURS[t.colour] ?? own } as any}><header data-grip><Icon name={icon} /><h4 class="grow">{t.title || name}</h4></header><Inside t={t} edit={edit} fly={fly} />{lent && (t as any).sub && <small class="g-sub">{(t as any).sub}</small>}</div>
}
export { colour }
