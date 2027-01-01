// Shared controls. Everything can be reached and used from the keyboard.
import { signal } from '@preact/signals'
import { Component } from 'preact'
import type { ButtonHTMLAttributes, ComponentChildren, CSSProperties } from 'preact'
import { createPortal } from 'preact/compat'
import { useEffect, useRef, useState } from 'preact/hooks'
import { Problem } from './bridge'

const PATHS: Record<string, string> = {
  home: 'M4 11 12 4l8 7M6 9.5V20h12V9.5', chat: 'M4 5h16v11H11l-4.5 4v-4H4z', memory: 'M12 4a4 4 0 0 0-4 4 4 4 0 0 0-1 7.8V17a3 3 0 0 0 5 2.2A3 3 0 0 0 17 17v-1.2A4 4 0 0 0 16 8a4 4 0 0 0-4-4zM12 4v15',
  music: 'M9 18V6l11-2v12M9 18a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0zM20 16a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0z', models: 'M12 3l8 4.5v9L12 21l-8-4.5v-9zM4 7.5l8 4.5 8-4.5M12 12v9',
  system: 'M3 13h4l3-8 4 14 3-6h4', settings: 'M4 7h9M17 7h3M4 17h3M11 17h9M13 7a2 2 0 1 0 4 0 2 2 0 1 0-4 0M7 17a2 2 0 1 0 4 0 2 2 0 1 0-4 0',
  mic: 'M12 3.5a2.8 2.8 0 0 1 2.8 2.8v5a2.8 2.8 0 0 1-5.6 0v-5A2.8 2.8 0 0 1 12 3.5zM5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21', send: 'M12 19V5M6 11l6-6 6 6', stop: 'M7 7h10v10H7z',
  play: 'M8 5v14l11-7z', pause: 'M8 5v14M16 5v14', next: 'M6 5l10 7-10 7zM19 5v14', back: 'M18 5L8 12l10 7zM5 5v14', heart: 'M12 20S4 15 4 9.2A4.2 4.2 0 0 1 12 7a4.2 4.2 0 0 1 8 2.2C20 15 12 20 12 20z',
  no: 'M5 5l14 14M19 12a7 7 0 1 1-14 0 7 7 0 0 1 14 0z', queue: 'M4 7h12M4 12h12M4 17h7M17 14v6l4-3z', video: 'M4 6h16v12H4zM10 9.5v5l4-2.5z', volume: 'M4 10v4h3l5 4V6L7 10zM16 9.5a4 4 0 0 1 0 5M18.5 7a8 8 0 0 1 0 10', muted: 'M4 10v4h3l5 4V6L7 10zM16 10l4 4M20 10l-4 4',
  plus: 'M12 5v14M5 12h14', x: 'M6 6l12 12M18 6L6 18', search: 'M10.5 17a6.5 6.5 0 1 0 0-13 6.5 6.5 0 0 0 0 13zM15.5 15.5L20 20', copy: 'M9 9h11v11H9zM5 15H4V4h11v1', check: 'M5 12.5l4.5 4.5L19 7.5', again: 'M20 12a8 8 0 1 1-2.5-5.8M20 4v5h-5',
  trash: 'M5 7h14M10 7V4h4v3M7 7l1 13h8l1-13', edit: 'M5 19h3.5L19 8.5 15.5 5 5 15.5z', clip: 'M19 11l-7.5 7.5a4.2 4.2 0 0 1-6-6L13 5a2.8 2.8 0 0 1 4 4l-7.5 7.5a1.4 1.4 0 0 1-2-2L14 8', save: 'M12 4v11M7 10.5l5 5 5-5M5 20h14',
  speak: 'M5 9.5v5M9 6.5v11M13 9v6M17 5v14M21 10v4', file: 'M6 3h8l4 4v14H6zM14 3v4h4', image: 'M4 5h16v14H4zM4 16l5-5 4 4 2.5-2.5L20 17', folder: 'M3 6h6l2 2h10v11H3z', warn: 'M12 4L2.5 20h19zM12 10v5M12 17.5v.2', ask: 'M12 20a8 8 0 1 0 0-16 8 8 0 0 0 0 16zM9.800 9.800a2.200 2.200 0 1 1 3.300 1.900c-.8.5-1.100.9-1.100 1.800M12 16.200v.1', down: 'M6 9l6 6 6-6',
  panel: 'M4 5h16v14H4zM9.5 5v14', min: 'M5 12h14', max: 'M6 6h12v12H6z', bolt: 'M13 3L5 14h6l-1 7 8-11h-6z', eye: 'M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12zM12 14.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5z',
  archive: 'M4 5h16v4H4zM5.5 9v10h13V9M10 13h4', calendar: 'M4 6.5h16V20H4zM4 10.5h16M8.5 4v4M15.5 4v4', post: 'M3.5 6h17v12.5h-17zM3.5 7l8.5 6.5L20.5 7', left: 'M14.5 6l-6 6 6 6', right: 'M9.5 6l6 6-6 6',
  clock: 'M12 20a8 8 0 1 0 0-16 8 8 0 0 0 0 16zM12 7.5V12l3 2', globe: 'M12 20a8 8 0 1 0 0-16 8 8 0 0 0 0 16zM4 12h16M12 4c3 3 3 13 0 16M12 4c-3 3-3 13 0 16', key: 'M14.5 9.5a4 4 0 1 0-4 4L4 20M7 17l2 2', out: 'M14 4h6v6M20 4l-9 9M18 14v6H4V6h6', star: 'M12 3l2.3 6.7L21 12l-6.7 2.3L12 21l-2.3-6.7L3 12l6.7-2.3z', flag: 'M6 21V4M6 5h11l-2.5 4L17 13H6', idea: 'M9 17.5h6M10 20.5h4M8.5 14.5a6 6 0 1 1 7 0c-.6.5-.8 1.2-.8 2h-5.4c0-.8-.2-1.5-.8-2z', bubble: 'M12 5c5 0 8.5 2.7 8.5 6.2S17 17.4 12 17.4c-.8 0-1.600-.1-2.300-.2L5 20l.9-3.900C4.300 15 3.500 13.200 3.500 11.200 3.500 7.700 7 5 12 5z', list: 'M9 6.500h11M9 12h11M9 17.500h11M4 6.500l.8.800L6.300 5.800M4 12l.8.800 1.500-1.500M4 17.500l.8.800 1.500-1.500', path: 'M4 12h16M6.500 9.500v5M12 7v10M17.500 9.500v5', sound: 'M5 9.500v5M9 6.500v11M13 9v6M17 5v14M21 10v4', chart: 'M5 20V11M10 20V5M15 20v-7M20 20V8', board: 'M3.500 5h17v11h-17zM8 20l2-4M16 20l-2-4M7 11.500c2-3 3.500 2 5.500-1s3 0 4.500-.5', code: 'M8.500 7L3.500 12l5 5M15.500 7l5 5-5 5', widget: 'M4 4h7v7H4zM13 13h7v7h-7zM16.500 4v7M13 7.500h7M4 13h7v7H4z', link: 'M7 7.500a3 3 0 1 0 0 .100M17 16.500a3 3 0 1 0 0 .100M9 9.500l6 5.500', move: 'M12 3v18M3 12h18M12 3l-2.500 2.500M12 3l2.500 2.500M12 21l-2.500-2.500M12 21l2.500-2.500M3 12l2.500-2.500M3 12l2.500 2.500M21 12l-2.500-2.500M21 12l-2.500 2.500', turn: 'M19 8a8 8 0 1 0 1 5M19.500 3.500V8H15', size: 'M4 14v6h6M20 10V4h-6M4 20l7-7M20 4l-7 7', group: 'M4 4h5M4 4v5M20 4h-5M20 4v5M4 20h5M4 20v-5M20 20h-5M20 20v-5M8.500 8.500h7v7h-7z', walk: 'M12 4.500a1.300 1.300 0 1 0 0 .100M12 8l-2.500 5 3.500 2.500V21M9.500 13L7 20.500M12 8l4 3.500',
}
export function Icon({ name, fill }: { name: string; fill?: boolean }) {
  return <svg width="17" height="17" style="flex:none" viewBox="0 0 24 24" fill={fill ? 'currentColor' : 'none'} stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d={PATHS[name]} /></svg>
}

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & { 'data-safe'?: boolean; icon?: string; kind?: 'main' | 'plain' | ''; big?: boolean; danger?: boolean; busy?: boolean }
export function Button({ icon, kind = '', big, danger, busy, children, class: more, ...rest }: ButtonProps) {
  return <button type="button" {...rest} disabled={rest.disabled || busy} class={`btn ${kind} ${big ? 'big' : ''} ${danger ? 'danger' : ''} ${more ?? ''}`}>
    {busy ? <i class="spin" /> : icon && <Icon name={icon} />}{children}</button>
}
export function IconButton({ icon, label, fill, ...rest }: ButtonHTMLAttributes<HTMLButtonElement> & { icon: string; label: string; fill?: boolean }) {
  return <button type="button" {...rest} class={'icon ' + (rest.class ?? '')} title={label} aria-label={label}><Icon name={icon} fill={fill} /></button>
}
export function Switch({ on, change, label, disabled }: { on: boolean; change: (v: boolean) => void; label: string; disabled?: boolean }) {
  return <button type="button" role="switch" aria-checked={on} aria-label={label} disabled={disabled} class="switch" onClick={() => change(!on)} />
}
export function Range({ value, max = 100, min = 0, step = 1, change, live, label, style }: { value: number; max?: number; min?: number; step?: number; change: (v: number) => void; live?: (v: number) => void; label: string; style?: CSSProperties }) {
  const [held, hold] = useState<number | null>(null), shown = held ?? value
  return <input type="range" class="range" aria-label={label} min={min} max={max || 1} step={step} value={shown} style={{ ...style, '--p': 100 * (shown - min) / ((max || 1) - min) + '%' } as any}
    onInput={e => { const v = +e.currentTarget.value; hold(v); live?.(v) }} onChange={e => { change(+e.currentTarget.value); hold(null) }} />
}
export function Segments<T extends string>({ options, value, change, label }: { options: [T, string][]; value: T; change: (v: T) => void; label: string }) {
  return <div class="seg" role="group" aria-label={label}>{options.map(([key, name]) => <button key={key} type="button" aria-pressed={key === value} onClick={() => change(key)}>{name}</button>)}</div>
}
export const Line = ({ value, ion }: { value: number | null; ion?: boolean }) =>
  <div class={`line ${ion ? 'ion' : ''} ${value === null ? 'wait' : ''}`} role="progressbar" aria-valuenow={value === null ? undefined : Math.round(value * 100)} aria-valuemin={0} aria-valuemax={100}><i style={value === null ? {} : { transform: `scaleX(${Math.max(0, Math.min(1, value))})` }} /></div>
export const Empty = ({ title, children }: { title: string; children?: ComponentChildren }) => <div class="empty"><h3>{title}</h3>{children}</div>
/** Keeps a fault where it happened. The rest of the window goes on working, and the page can be tried again. */
export class Guard extends Component<{ children: ComponentChildren; name: string }, { lost: string }> {
  state = { lost: '' }
  componentDidCatch(e: any) { console.error(this.props.name, e?.stack ?? e); this.setState({ lost: String(e?.message ?? e) }) }
  render() { return this.state.lost ? <div class="page"><div class="scroll"><div class="sheet"><Empty title="This part did not open"><p>{this.state.lost}</p><Button icon="again" onClick={() => this.setState({ lost: '' })}>Try again</Button></Empty></div></div></div> : this.props.children }
}
export const Group = ({ title, children }: { title: string; children?: ComponentChildren }) => <div class="group"><h3>{title}</h3>{children && <span>{children}</span>}</div>
export const Trouble = ({ problem, retry }: { problem: Problem; retry?: () => void }) =>
  <div class="note bad" role="alert"><div class="grow"><b>{problem.message}</b>{problem.hint && <div>{problem.hint}</div>}</div>{retry && <Button icon="again" onClick={retry}>Retry</Button>}</div>

// Messages in the corner
interface Toast { id: number; title: string; text?: string; bad?: boolean }
export const toasts = signal<Toast[]>([])
let count = 0
export function toast(title: string, text = '', bad = false) {
  const id = ++count
  toasts.value = [...toasts.value.slice(-2), { id, title, text, bad }]
  setTimeout(() => toasts.value = toasts.value.filter(t => t.id !== id), bad ? 9000 : 4200)
}
export const complain = (p: Problem) => toast(p.message ?? 'That did not work.', p.hint, true)
export const Toasts = () => <div class="toasts" aria-live="polite">{toasts.value.map(t => <div key={t.id} class={'toast ' + (t.bad ? 'bad' : '')}><div class="grow"><div>{t.title}</div>{t.text && <div class="soft" style="font-size:13px">{t.text}</div>}</div><IconButton icon="x" label="Dismiss" onClick={() => toasts.value = toasts.value.filter(x => x.id !== t.id)} /></div>)}</div>

// Dialogs: one at a time, focus stays inside, Escape closes
interface Ask { title: string; text?: string; fields?: { key: string; label: string; value?: string; placeholder?: string; type?: string; area?: boolean; max?: number }[]; yes: string; danger?: boolean; done: (values: Record<string, string>) => void }
const asking = signal<Ask | null>(null)
export const ask = (a: Ask) => { asking.value = a }
export const asked = () => asking.value !== null
export function Over({ close, children, class: more = '', label }: { close: () => void; children: ComponentChildren; class?: string; label: string }) {
  const box = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const before = document.activeElement as HTMLElement | null
    box.current?.querySelector<HTMLElement>('input,textarea,[data-safe],.btn.main')?.focus()     // a stray Enter must not erase anything
    return () => before?.focus?.()
  }, [])
  const keys = (e: KeyboardEvent) => {
    if (e.key === 'Escape') { e.stopPropagation(); close() }
    if (e.key !== 'Tab') return
    const all = [...box.current!.querySelectorAll<HTMLElement>('button:not(:disabled),input,textarea,select,a')], edge = e.shiftKey ? all[0] : all[all.length - 1]
    if (document.activeElement === edge) { e.preventDefault(); (e.shiftKey ? all[all.length - 1] : all[0])?.focus() }
  }
  // Beside the page and not in it, because a list that fades at its edges would cut it off.
  return createPortal(<div class="over" onMouseDown={e => e.target === e.currentTarget && close()} onKeyDown={keys}><div ref={box} class={'dialog ' + more} role="dialog" aria-modal="true" aria-label={label}>{children}</div></div>, document.body)
}
export function Dialogs() {
  const a = asking.value
  if (!a) return null
  const submit = (e: Event) => {
    e.preventDefault()
    const values = Object.fromEntries(new FormData(e.currentTarget as HTMLFormElement) as any) as Record<string, string>
    asking.value = null; a.done(values)
  }
  return <Over close={() => asking.value = null} label={a.title}><form onSubmit={submit}><h2>{a.title}</h2>{a.text && <p>{a.text}</p>}
    {a.fields?.map(f => <label key={f.key}>{f.label}{f.area ? <textarea class="field" name={f.key} rows={4} maxLength={f.max ?? 600} placeholder={f.placeholder}>{f.value}</textarea>
      : <input class="field" name={f.key} type={(f.type ?? 'text') as 'text'} maxLength={f.max ?? 600} defaultValue={f.value} placeholder={f.placeholder} min={f.type === 'number' ? 1 : undefined} />}</label>)}
    <div class="acts"><Button kind="plain" data-safe onClick={() => asking.value = null}>Cancel</Button><Button kind="main" type="submit">{a.yes}</Button></div></form></Over>
}
export function Spark({ values, max = 100, color = 'var(--bone)' }: { values: (number | null)[]; max?: number; color?: string }) {
  const n = 90, pts = values.slice(-n), x = (i: number) => (n - pts.length + i) / (n - 1) * 100, y = (v: number | null) => 44 - Math.min(1, (v ?? 0) / max) * 42
  const d = pts.map((v, i) => `${i ? 'L' : 'M'}${x(i).toFixed(2)} ${y(v).toFixed(2)}`).join('')
  return <svg viewBox="0 0 100 46" preserveAspectRatio="none" aria-hidden="true"><path d="M0 45H100" stroke="var(--edge)" vector-effect="non-scaling-stroke" />{pts.length > 1 && <><path d={`${d}L100 45L${x(0)} 45Z`} fill={color} opacity=".07" /><path d={d} fill="none" stroke={color} stroke-width="1.4" vector-effect="non-scaling-stroke" stroke-linejoin="round" /></>}</svg>
}
