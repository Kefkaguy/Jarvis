// How he wakes. The core builds itself out of the dark, he says what he has found, and the room opens around it. Every line is true, and any key ends it.
import { signal } from '@preact/signals'
import { useEffect, useState } from 'preact/hooks'
import { call } from './bridge'
import { loadNext, next } from './pages/calendar'
import { live, memory, quiet } from './store'

export const opening = signal(false)
export function Opening() {
  const [lines, add] = useState<string[]>([]), [away, leave] = useState(false)
  const end = () => { leave(true); setTimeout(() => { opening.value = false }, 620) }
  useEffect(() => {
    let over = false; const put = (t: string) => !over && t && add(l => [...l, t]), timers = [setTimeout(end, 4300)]
    const found = Promise.all([call('app.folders').catch(() => null), loadNext()])
    timers.push(setTimeout(() => put(live.value.chatOn && live.value.model ? live.value.model.split(/[-_ ]Q\d/i)[0] : ''), 900), setTimeout(() => found.then(([f]) => put(f?.index?.files ? `${f.index.files.toLocaleString('en-GB')} files known` : '')), 1450), setTimeout(() => found.then(() => put(next.value[0] ? `Next: ${next.value[0].title}` : 'Nothing planned')), 2000))
    addEventListener('keydown', end); return () => { over = true; timers.forEach(clearTimeout); removeEventListener('keydown', end) }
  }, [])
  return <div class={'o-open' + (away ? ' o-away' : '')} onClick={end}><div class="o-words"><h1 aria-label="Jarvis">{[...'JARVIS'].map((c, i) => <span key={i} style={{ '--i': i } as any}>{c}</span>)}</h1><p>{memory.value.name ? `Good to see you, ${memory.value.name}.` : ''}</p><ul>{lines.map(l => <li key={l}>{l}</li>)}</ul></div></div>
}
export const wanted = (on: boolean) => on && !quiet.value && !document.hidden
