// What he knows as a web that can be held: projects, memories, days and conversations. Lines come from what belongs to a project and from what means the same.
import { useEffect, useRef, useState } from 'preact/hooks'
import { call } from './bridge'
import { when } from './format'
import { show, tell } from './store'
import { colour } from './themes'
import { Button, complain, Empty, IconButton } from './ui'

interface Node { id: string; kind: string; name: string; text: string; at: number; sub: string; x: number; y: number; vx: number; vy: number; r: number; deg: number }
interface Edge { a: number; b: number; w: number }
const KINDS: [string, string, string][] = [['project', 'Projects', 'ion'], ['memory', 'Memories', 'bone'], ['day', 'Days', 'amber'], ['talk', 'Conversations', 'good']]
export function Graph() {
  const canvas = useRef<HTMLCanvasElement>(null), [off, hide] = useState<string[]>(['talk']), [one, pick] = useState<Node | null>(null), [find, seek] = useState(''), [count, tell_] = useState<number | null>(null)
  const world = useRef({ nodes: [] as Node[], edges: [] as Edge[], x: 0, y: 0, zoom: 1, heat: 1, over: -1, held: -1, want: '' })
  const wake = useRef(() => { })
  world.current.want = find.trim().toLowerCase()
  useEffect(() => { wake.current() }, [find, one])
  useEffect(() => {
    let alive = true
    call('app.web').then(d => {
      if (!alive) return
      const seen = d.nodes.filter((n: any) => !off.includes(n.kind)), at = new Map<string, number>(seen.map((n: any, i: number) => [n.id, i])), w = world.current, old = new Map(w.nodes.map(n => [n.id, n]))
      w.edges = d.edges.filter((e: any) => at.has(e[0]) && at.has(e[1])).map((e: any) => ({ a: at.get(e[0])!, b: at.get(e[1])!, w: e[2] }))
      w.nodes = seen.map((n: any, i: number) => { const a = i * 2.39996, r = 16 * Math.sqrt(i + 1), was = old.get(n.id); return { ...n, x: was?.x ?? Math.cos(a) * r, y: was?.y ?? Math.sin(a) * r, vx: 0, vy: 0, deg: 0, r: 4 } })
      for (const e of w.edges) { w.nodes[e.a].deg++; w.nodes[e.b].deg++ }
      for (const n of w.nodes) n.r = (n.kind === 'project' ? 8 : 3.6) + Math.min(7, Math.sqrt(n.deg) * 1.5)
      w.heat = 1; tell_(w.nodes.length); wake.current()
    }).catch(complain)
    return () => { alive = false }
  }, [off])
  useEffect(() => {
    const c = canvas.current!, g = c.getContext('2d')!, w = world.current; let frame = 0, alive = true
    const size = () => { const d = devicePixelRatio; c.width = c.clientWidth * d; c.height = c.clientHeight * d; wake.current() }, watch = new ResizeObserver(size)
    const step = () => {
      const { nodes: n, edges, heat } = w
      for (let i = 0; i < n.length; i++) for (let j = i + 1; j < n.length; j++) { const dx = n[i].x - n[j].x, dy = n[i].y - n[j].y, d = dx * dx + dy * dy + 30; if (d > 90000) continue; const f = (n[i].r + n[j].r) * 46 / d / Math.sqrt(d); n[i].vx += dx * f; n[i].vy += dy * f; n[j].vx -= dx * f; n[j].vy -= dy * f }
      for (const e of edges) { const a = n[e.a], b = n[e.b], dx = b.x - a.x, dy = b.y - a.y, d = Math.hypot(dx, dy) || 1, f = (d - 54) * .012 * (.5 + e.w); a.vx += dx / d * f; a.vy += dy / d * f; b.vx -= dx / d * f; b.vy -= dy / d * f }
      n.forEach((p, i) => { p.vx -= p.x * .0016; p.vy -= p.y * .0022; if (i !== w.held) { p.x += p.vx * heat; p.y += p.vy * heat } p.vx *= .84; p.vy *= .84 })
      w.heat = Math.max(0, heat * .992 - .0006)
    }
    const draw = () => {
      if (!alive) return
      frame = 0
      if (w.heat > .02) for (let i = 0; i < 2; i++) step()
      const d = devicePixelRatio, W = c.clientWidth, H = c.clientHeight, chosen = w.over >= 0 ? w.over : w.nodes.findIndex(n => n.id === picked.current), near = new Set<number>()
      if (chosen >= 0) { near.add(chosen); for (const e of w.edges) { if (e.a === chosen) near.add(e.b); if (e.b === chosen) near.add(e.a) } }
      const fits = (n: Node) => !w.want || (n.name + ' ' + n.text).toLowerCase().includes(w.want), ink = Object.fromEntries(KINDS.map(([k, , v]) => [k, colour(v)])), bone = colour('bone'), line = colour('lift')
      g.setTransform(d, 0, 0, d, 0, 0); g.clearRect(0, 0, W, H); g.translate(W / 2 + w.x, H / 2 + w.y); g.scale(w.zoom, w.zoom)
      for (const e of w.edges) { const on = chosen < 0 || e.a === chosen || e.b === chosen; g.globalAlpha = (on ? chosen < 0 ? .16 : .6 : .04) * (.5 + e.w * .7); g.strokeStyle = on && chosen >= 0 ? ink.project : line; g.lineWidth = (.7 + e.w) / w.zoom; g.beginPath(); g.moveTo(w.nodes[e.a].x, w.nodes[e.a].y); g.lineTo(w.nodes[e.b].x, w.nodes[e.b].y); g.stroke() }
      const names: [number, number, number, number][] = []
      w.nodes.map((n, i) => ({ n, i })).sort((a, b) => b.n.r - a.n.r).forEach(({ n, i }) => {
        const on = fits(n) && (chosen < 0 || near.has(i)); g.globalAlpha = on ? 1 : .13; g.fillStyle = ink[n.kind] ?? bone; g.beginPath(); g.arc(n.x, n.y, n.r, 0, 7); g.fill()
        if (!on || !(n.kind === 'project' || near.has(i) || w.want || w.zoom > 1.5 || n.r > 8)) return
        const s = 12 / w.zoom; g.font = `${n.kind === 'project' ? 500 : 400} ${s}px Onest`; const t = n.name.length > 34 ? n.name.slice(0, 33) + '…' : n.name, l = g.measureText(t).width, box: [number, number, number, number] = [n.x - l / 2, n.y + n.r + 2, n.x + l / 2, n.y + n.r + 4 + s]
        if (i !== chosen && names.some(b => box[0] < b[2] && box[2] > b[0] && box[1] < b[3] && box[3] > b[1])) return
        names.push(box); g.globalAlpha = on ? .92 : .2; g.fillStyle = bone; g.textAlign = 'center'; g.textBaseline = 'top'; g.fillText(t, n.x, n.y + n.r + 3)
      })
      if (w.heat > .02) frame = requestAnimationFrame(draw)
    }
    wake.current = () => { if (!frame) frame = requestAnimationFrame(draw) }
    const at = (e: PointerEvent | WheelEvent | MouseEvent) => { const b = c.getBoundingClientRect(); return [(e.clientX - b.left - c.clientWidth / 2 - w.x) / w.zoom, (e.clientY - b.top - c.clientHeight / 2 - w.y) / w.zoom] }
    const hit = (e: MouseEvent) => { const [x, y] = at(e); let best = -1, far = 16 / w.zoom; w.nodes.forEach((n, i) => { const d = Math.hypot(n.x - x, n.y - y) - n.r; if (d < far) { far = d; best = i } }); return best }
    let from: number[] | null = null, moved = false
    const down = (e: PointerEvent) => { c.setPointerCapture(e.pointerId); from = [e.clientX, e.clientY]; moved = false; w.held = hit(e) }
    const move = (e: PointerEvent) => { if (from) { const dx = e.clientX - from[0], dy = e.clientY - from[1]; if (Math.abs(dx) + Math.abs(dy) > 3) moved = true; if (w.held >= 0) { const [x, y] = at(e), n = w.nodes[w.held]; n.x = x; n.y = y; w.heat = Math.max(w.heat, .4) } else { w.x += dx; w.y += dy } from = [e.clientX, e.clientY]; wake.current(); return } const o = hit(e); if (o !== w.over) { w.over = o; c.style.cursor = o < 0 ? 'grab' : 'pointer'; wake.current() } }
    const up = () => { if (!moved) { const n = w.held >= 0 ? w.nodes[w.held] : null; picked.current = n?.id ?? ''; pick(n) } from = null; w.held = -1 }
    const wheel = (e: WheelEvent) => { e.preventDefault(); const [x, y] = at(e), z = Math.max(.25, Math.min(5, w.zoom * Math.exp(-e.deltaY * .0013))); w.x -= x * (z - w.zoom); w.y -= y * (z - w.zoom); w.zoom = z; wake.current() }, leave = () => { w.over = -1; wake.current() }
    watch.observe(c); c.addEventListener('pointerdown', down); c.addEventListener('pointermove', move); c.addEventListener('pointerup', up); c.addEventListener('wheel', wheel, { passive: false }); c.addEventListener('pointerleave', leave)
    return () => { alive = false; cancelAnimationFrame(frame); watch.disconnect() }
  }, [])
  const picked = useRef('')
  return <div class="n-graph"><canvas ref={canvas} aria-label="Everything he knows and how it hangs together" />
    <div class="n-top"><input class="field" value={find} placeholder="Find in the web" aria-label="Find in the web" onInput={e => seek(e.currentTarget.value)} /><div class="k-kinds">{KINDS.map(([k, n, v]) => <button type="button" key={k} class="t-kind" aria-pressed={!off.includes(k)} onClick={() => hide(off.includes(k) ? off.filter(x => x !== k) : [...off, k])}><i class="p-dot" style={{ background: `var(--${v})` }} />{n}</button>)}</div><IconButton icon="again" label="Show all of it" onClick={() => { Object.assign(world.current, { x: 0, y: 0, zoom: 1, heat: .6 }); wake.current() }} /></div>
    {one && <aside class="n-one"><div class="row"><h3 class="grow">{one.name}</h3><IconButton icon="x" label="Close" onClick={() => { picked.current = ''; pick(null) }} /></div>{one.text !== one.name && <p>{one.text}</p>}<small class="dim">{[one.sub, one.at > 0 && when(one.at), `${one.deg} links`].filter(Boolean).join(' · ')}</small>
      <div class="row">{one.kind === 'talk' ? <Button icon="chat" onClick={() => show(one.id.slice(5))}>Open it</Button> : <Button icon="chat" onClick={() => tell(`What do you know about this: ${one.name}?`)}>Ask him about it</Button>}</div></aside>}
    {count === 0 && <div class="n-none"><Empty title="Nothing to connect yet"><p>It grows with what you tell him and what you work on.</p></Empty></div>}</div>
}
