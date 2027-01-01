// The names he listens to, and how he helps with what is on the screen.
import { signal } from '@preact/signals'
import { useEffect, useState } from 'preact/hooks'
import { call, on } from './bridge'
import { when } from './format'
import { prefs, set, tell } from './store'
import { ask, Button, complain, Group, Icon, IconButton, Segments, Switch, toast } from './ui'

interface Name { text: string; on: boolean; also: string[]; heard: number; of: number; wrong?: number }
/** What he could do with what is on the screen right now, and what he waits for. */
export const offers = signal<{ label: string; request: string; program: string }[]>([])
export const wishes = signal<{ id: number; wish: string; program: string; at: number }[]>([])
on('offers', o => { offers.value = o }); on('wishes', w => { wishes.value = w })

export function Names() {
  const [names, show] = useState<Name[]>([]), [busy, wait] = useState('')
  useEffect(() => { call('app.names').then(show).catch(complain) }, [])
  const add = () => ask({ title: 'Another name for him', text: 'One to three words you do not say otherwise. He tries it out with eight voices, which takes up to half a minute.', yes: 'Try it', fields: [{ key: 'name', label: 'Name', placeholder: 'Hey Alfred', max: 40 }],
    done: v => { if (!v.name.trim()) return; wait(v.name.trim()); call('app.name_add', { text: v.name }).then((n: Name[]) => { show(n); const own = n[n.length - 1]; toast(`He listens to “${own.text}”`, `${own.heard} of ${own.of} voices were understood${own.wrong ? '. It also sounds like everyday words, so he may react by mistake' : ''}`) }).catch(complain).finally(() => wait('')) } })
  const put = (n: Name, more: object) => call('app.name_set', { text: n.text, ...more }).then(show).catch(complain)
  return <div class="b-names"><div class="row"><div class="grow"><div>Names he listens to</div><div class="sub">Say any of them, at the start of a sentence or alone</div></div>{busy ? <span class="row dim"><i class="spin" />Trying “{busy}”</span> : <Button icon="plus" onClick={add}>Add a name</Button>}</div>
    {names.map(n => <div class="b-name" key={n.text}><span class="grow"><b>{n.text}</b>{n.of > 0 && <small>{n.heard} of {n.of} voices understood{n.wrong ? ', may react to other words' : ''}</small>}</span>{n.text !== 'Jarvis' && <IconButton icon="trash" label={'Remove ' + n.text} onClick={() => put(n, { drop: true })} />}<Switch label={'Listen for ' + n.text} on={n.on} change={v => put(n, { on: v })} /></div>)}</div>
}

const WAYS: [string, string][] = [['auto', 'As I ask'], ['explain', 'Explain'], ['guide', 'Guide me'], ['do', 'Do it']]
const WAY: Record<string, string> = { auto: '“How do I…” shows you, an order is carried out', explain: 'He tells you and marks what he speaks of. He presses nothing', guide: 'He shows one step at a time and waits for you', do: 'He does it himself, and asks before anything that matters' }
export const Way = ({ small }: { small?: boolean }) => <Segments label="How he helps" options={WAYS as any} value={prefs.value.way ?? 'auto'} change={v => set('way', v)} />

export function ScreenTab() {
  const p = prefs.value, [s, show] = useState<any>(null), [all, list] = useState<any[] | null>(null), [q, find] = useState('')
  const load = () => call('app.screens').then(x => { show(x); wishes.value = x.wishes }).catch(complain)
  useEffect(() => { load() }, [])
  const Flag = ({ k, title, about, off }: { k: string; title: string; about: string; off?: boolean }) => <div class="item"><div class="grow"><div>{title}</div><div class="sub">{about}</div></div><Switch label={title} on={!!p[k] && !off} disabled={off} change={v => set(k, v)} /></div>
  const out = (a: any, on: boolean) => call('app.keep_out', { name: a.name, exe: a.exe ?? '', on }).then(show).catch(complain)
  return <><div class="item"><div class="grow"><div>How he helps in a program</div><div class="sub">{WAY[p.way ?? 'auto']}</div></div><Way /></div>
    <Flag k="look" title="Look at the window in front" about="When you call him or ask about it. The picture is not stored and never leaves this PC" />
    <Flag k="along" title="Watch along" about="He reads what is new in the window in front, tells you when something went wrong and offers help that fits. Nothing is stored, and he stops while you are away" off={p.look === false} />
    {s && <><div class="item"><div class="grow"><div>{s.screens.length === 1 ? 'One screen' : s.screens.length + ' screens'}</div><div class="sub">{s.screens.map((m: any) => `${m.name[0].toUpperCase() + m.name.slice(1)}, ${m.size}`).join(' · ')}</div></div></div>
      {wishes.value.length > 0 && <><Group title="Waiting for" />{wishes.value.map(w => <div class="item" key={w.id}><div class="grow"><div class="text">{w.wish}</div><div class="sub">{w.program}, since {when(w.at)}</div></div><IconButton icon="x" label="Never mind" onClick={() => call('app.never_mind', { id: w.id }).then(x => { show(x); wishes.value = x.wishes }).catch(complain)} /></div>)}</>}
      <Group title="Programs he keeps out of" /><p class="dim" style="margin:0 0 10px;font-size:13.5px">He does not look at them, read them, note anything about them or press in them. Private browser windows and password managers are always left out.</p>
      <div class="picks b-apps">{s.hidden.map((a: any) => <button type="button" key={a.name} aria-pressed="true" title="Let him look again" onClick={() => out(a, false)}>{a.name}<Icon name="x" /></button>)}
        {s.open.map((a: any) => <button type="button" key={a.name} aria-pressed="false" onClick={() => out(a, true)}>{a.name}</button>)}<button type="button" aria-pressed="false" onClick={() => all ? list(null) : call('app.installed').then(list).catch(complain)}>{all ? 'Close the list' : 'Another program'}</button></div>
      {all && <div class="b-all"><input class="field" placeholder="Search" aria-label="Search programs" value={q} onInput={e => find(e.currentTarget.value)} /><div class="picks b-apps">{all.filter(a => a.name.toLowerCase().includes(q.toLowerCase().trim())).slice(0, 40).map(a => <button type="button" key={a.name} aria-pressed="false" onClick={() => out(a, true)}>{a.name}</button>)}</div></div>}</>}</>
}

/** Under the conversation on the command page: fitting help for what is on the screen. */
export function Offers() {
  if (!offers.value.length && !wishes.value.length) return null
  return <div class="b-offers enter">{offers.value.map(o => <button type="button" key={o.label} title={o.request} onClick={() => { offers.value = []; tell(o.request) }}><Icon name="eye" />{o.label}<small>{o.program}</small></button>)}
    {wishes.value.map(w => <button type="button" key={w.id} class="waits" title="Never mind" onClick={() => call('app.never_mind', { id: w.id }).then(x => { wishes.value = x.wishes }).catch(complain)}><i class="spin" /><span class="cut">{w.wish}</span><Icon name="x" /></button>)}</div>
}
