// The side for things to use. What Jarvis makes to look at or play with moves here by itself and stays, while the conversation goes on, until the person closes it.
import { effect, signal } from '@preact/signals'
import { useRef } from 'preact/hooks'
import { Card } from './cards'
import { bring } from './files'
import { live, Message, messages, page, prefs, set, talk, width } from './store'
import { Icon, IconButton } from './ui'

interface Kept { id: string; c: any; title: string }
export const dock = signal<{ items: Kept[]; at: string } | null>(null)
const ICONS: Record<string, string> = { files: 'folder', photos: 'image', sketch: 'models', model_3d: 'models', collection_3d: 'models', calendar: 'calendar', job: 'bolt' }
const name = (c: any) => c.title || c.name || c.items?.[0]?.name || c.wanted || c.type.replace(/_/g, ' ').replace(/\b3d\b/i, '3D')
/** Something that can be used or turned, and not a question, a song or a place to allow something. */
export const lively = (c: any) => !!c && !['questions', 'music', 'drawing', 'picture'].includes(c.type) && !c.allow && !(c.type === 'files' && !c.items.length)
const known = new Set<string>()
export const put = (id: string, c: any) => { const items = [...(dock.value?.items ?? []).filter(i => i.id !== id), { id, c, title: name(c) }].slice(-8); known.add(id); dock.value = { items, at: id } }
export const shut = () => { dock.value = null }
bring.put = put
const drop = (id: string) => { const d = dock.value!, items = d.items.filter(i => i.id !== id); dock.value = items.length ? { items, at: d.at === id ? items[items.length - 1].id : d.at } : null }
/** The newest answer of the conversation in front. Older ones stay where they are until somebody opens them. */
effect(() => {
  const list: Message[] = page.value === 'chat' ? messages.value : talk.value.messages, m = list[list.length - 1]
  if (prefs.value.dock === false || m?.role !== 'assistant' || known.has(m.id) || !lively(m.facts.card)) return
  known.add(m.id)
  if (Date.now() / 1000 - m.at < 90) queueMicrotask(() => put(m.id, m.facts.card))
})
/** How much room it takes from the page. None while it lies over it in a narrow window, or while a film runs. */
export const taken = () => dock.value && !live.value.video && width.value > 1120 ? Math.min(prefs.value.dock_width ?? 460, width.value - 620) : 0

export function Dock() {
  const d = dock.value, box = useRef<HTMLElement>(null)
  if (!d || live.value.video) return null
  const one = d.items.find(i => i.id === d.at) ?? d.items[0], over = !taken()
  const pull = (e: PointerEvent) => {
    e.preventDefault(); const from = e.clientX, was = box.current!.offsetWidth; let now = was
    const move = (m: PointerEvent) => { now = Math.max(340, Math.min(width.value - 620, was + from - m.clientX)); prefs.value = { ...prefs.value, dock_width: now } }, up = () => { removeEventListener('pointermove', move); removeEventListener('pointerup', up); set('dock_width', Math.round(now)) }
    addEventListener('pointermove', move); addEventListener('pointerup', up)
  }
  return <aside ref={box} class={'d-dock' + (over ? ' d-over' : '')} aria-label="On the side">{!over && <div class="d-edge" role="separator" aria-orientation="vertical" aria-label="Width of the side" onPointerDown={pull} />}
    <header><div class="d-tabs" role="tablist">{d.items.map(i => <div key={i.id} class={'d-tab' + (i.id === d.at ? ' on' : '')} ref={e => { if (e && i.id === d.at) e.scrollIntoView({ block: 'nearest', inline: 'nearest' }) }}><button type="button" role="tab" aria-selected={i.id === d.at} title={i.title} onClick={() => { dock.value = { ...d, at: i.id } }}><Icon name={ICONS[i.c.type] ?? 'panel'} /><span class="cut">{i.title}</span></button>{d.items.length > 1 && <IconButton icon="x" label={`Close ${i.title}`} onClick={() => drop(i.id)} />}</div>)}</div><IconButton icon="x" label="Close the side" onClick={shut} /></header>
    <div class="d-body" key={one.id}><Card c={one.c} /></div></aside>
}
/** In the conversation: the card itself, or a word where it is now. */
export function Place({ m, last }: { m: Message; last: boolean }) {
  const c = m.facts.card, there = dock.value?.items.some(i => i.id === m.id)
  if (!lively(c)) return <Card c={c} used={!last && c.type === 'questions'} />
  if (there) return <button type="button" class="d-chip" onClick={() => { dock.value = { ...dock.value!, at: m.id } }}><Icon name={ICONS[c.type] ?? 'panel'} /><span class="cut grow">{name(c)}</span><small>{dock.value!.at === m.id ? 'On the right' : 'Show'}</small></button>
  return <div class="d-inline"><IconButton icon="panel" label="Move to the side" class="d-out" onClick={() => put(m.id, c)} /><Card c={c} /></div>
}
