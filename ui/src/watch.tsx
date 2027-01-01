// Jarvis at work: the window he uses, his mouse and his steps, live in the conversation.
import { signal } from '@preact/signals'
import { useEffect, useRef, useState } from "preact/hooks"
import { call, on } from './bridge'
import { complain, Icon, IconButton } from './ui'

interface Work { chat: string; title: string; steps: string[]; image: string; program: string; page: string; hidden: boolean; mouse: { x: number; y: number; label: string; n: number } | null; over: boolean }
export const work = signal<Work | null>(null)
/** Fifteen a second. Only the picture itself changes with it, the page around it is left alone. */
const frame = signal('')
function Film() { const img = useRef<HTMLImageElement>(null); useEffect(() => frame.subscribe(src => { if (img.current && src) img.current.src = src }), []); return <img ref={img} alt="" /> }
on('live', e => {
  if (e.kind === 'begin') { work.value = { chat: e.chat, title: e.title, steps: [], image: '', program: '', page: '', hidden: false, mouse: null, over: false }; return }
  const w = work.value
  if (!w || w.chat !== e.chat) return
  if (e.kind === 'step') work.value = { ...w, steps: [...w.steps, e.text] }
  if (e.kind === 'view') { if (e.image) frame.value = e.image; if (!!e.image !== !!w.image || e.program !== w.program || (e.title ?? '') !== w.page || !!e.private !== w.hidden) work.value = { ...w, image: e.image ? 'on' : e.private ? '' : w.image, program: e.program, page: e.title ?? '', hidden: !!e.private } }
  if (e.kind === 'mouse') work.value = { ...w, mouse: { x: e.x, y: e.y, label: e.label, n: (w.mouse?.n ?? 0) + 1 } }
  if (e.kind === 'end') { work.value = { ...w, over: true }; setTimeout(() => { if (work.value?.over && work.value.title === w.title) work.value = null }, 1800) }
})
export function Watch({ chat }: { chat: string }) {
  const w = work.value, [small, fold] = useState(false)
  const box = useRef<HTMLElement>(null), shown = !!w?.image && !small      // once when the picture appears, after that the person may scroll as they like
  useEffect(() => { if (shown) requestAnimationFrame(() => box.current?.scrollIntoView({ block: 'end', behavior: 'smooth' })) }, [shown])
  if (!w || w.chat !== chat || !w.steps.length && !w.image) return null
  return <section ref={box} class={'card watch' + (w.over ? ' ended' : '') + (w.image || w.hidden ? '' : ' plain')} aria-label="Jarvis at work"><header>{w.over ? <Icon name="check" /> : <i class="spin" />}<h3 class="grow cut">{w.over ? 'Done' : w.steps[w.steps.length - 1] ?? w.title}</h3>{!w.over && <button type="button" class="link" onClick={() => call('app.interrupt').catch(complain)}>Stop</button>}{(w.image || w.hidden) && <IconButton icon={small ? 'eye' : 'min'} label={small ? 'Show the screen' : 'Hide the screen'} onClick={() => fold(!small)} />}</header>
    {!small && (w.image || w.hidden) && <div class="w-screen"><div class="w-tab"><i /><i /><i /><span class="cut">{w.page || w.program}</span></div>{w.image ? <div class="w-view"><Film />{w.mouse && <div class="w-mouse" style={{ left: w.mouse.x * 100 + '%', top: w.mouse.y * 100 + '%' }}><svg width="22" height="24" viewBox="0 0 22 24"><path d="M3 2l15 9.2-6.6 1.3-3.6 6.2z" fill="var(--ion)" stroke="#06121b" stroke-width="1.4" stroke-linejoin="round" /></svg><em key={w.mouse.n} /><span class="cut">{w.mouse.label}</span></div>}</div> : <div class="w-view none"><span class="dim">{w.hidden ? 'A private window is not shown' : 'Opening'}</span></div>}</div>}
    {w.steps.length > 1 && !small && <ol>{w.steps.slice(-4).map((s, i, a) => <li key={w.steps.length - a.length + i} class={i === a.length - 1 && !w.over ? 'on' : ''}>{s}</li>)}</ol>}</section>
}
