// What runs by itself: tasks with their steps, automations with an editor, workspaces, and everything that can be taken back.
import { signal } from '@preact/signals'
import { useEffect, useState } from 'preact/hooks'
import { call, on } from '../bridge'
import { size, when } from '../format'
import { ask, Button, complain, Empty, Group, Icon, IconButton, Line, Segments, Switch, toast } from '../ui'

interface Step { n: number; do: string; where: string; after: number[]; state: string; tries: number; result: string; note: string; doing: string }
interface Job { id: number; title: string; request: string; state: string; source: string; made: number; changed: number; result: string; progress: number; question: string; waits: string; changes: boolean; steps: Step[] }
interface Flow { id: string; name: string; on: boolean; when: string; at: string; days: number[]; minutes: number; percent: number; program: string; folder: string; project: string; like: string; only_from: string; only_until: string; only_with: string; do: string; last: number; count: number; told: string; next: number | null }
interface Page { jobs: Job[]; flows: Flow[]; kinds: Record<string, { name: string; needs: string }>; spaces: { name: string; at: number; windows: { name: string; open: string[] }[] }[]; acts: { batch: string; job: number; at: number; words: string; undone: boolean }[]; coming: any[]; projects: string[] }
const data = signal<Page | null>(null)
const take = (p: Page) => { data.value = p; return p }
const load = () => call<Page>('app.tasks').then(take).catch(complain)
on('jobs', (jobs: Job[]) => {
  const p = data.value, over = (j?: Job) => !!j && ['done', 'failed', 'cancelled'].includes(j.state)
  if (!p) return
  data.value = { ...p, jobs }
  if (jobs.some(j => over(j) && !over(p.jobs.find(o => o.id === j.id)))) load()      // what it changed can be taken back now
})
 on('coming', coming => { if (data.value) data.value = { ...data.value, coming } })

const STATE: Record<string, string> = { running: 'Running', paused: 'Paused', asks: 'Needs you', done: 'Done', failed: 'Not finished', cancelled: 'Cancelled' }
const PLACE: Record<string, [string, string]> = { screen: ['panel', 'On the screen'], files: ['folder', 'Files'], online: ['globe', 'Online'], words: ['edit', 'Writing'] }
const order = (id: number, how: string, words = '') => call<Page>('app.task', { id, how, words }).then(take).catch(complain)
const back = (batch = '') => call('app.take_back', { batch }).then(r => { take(r); toast(r.done.length ? 'Taken back' : 'Nothing taken back', [...r.done, ...r.stays].join(' '), !r.done.length) }).catch(complain)

function Task({ j }: { j: Job }) {
  const over = ['done', 'failed', 'cancelled'].includes(j.state), [open, show] = useState(!over), [words, say] = useState('')
  const act = data.value!.acts.find(a => a.job === j.id && !a.undone)
  return <section class={'j-task s-' + j.state}><div class="j-head"><button type="button" class="grow j-title" aria-expanded={open} onClick={() => show(!open)}><b>{j.title}</b><span><em class={'j-state s-' + j.state}>{STATE[j.state]}</em>{over ? when(j.changed) : j.waits ? 'Waits until the PC is free' : j.steps.length ? `${j.steps.filter(s => s.state === 'done').length} of ${j.steps.length} steps` : 'Planning'}{j.source && ' · by itself'}</span></button>
    <div class="row">{j.waits && <Button onClick={() => order(j.id, 'now')}>Do it now</Button>}{j.state === 'running' && <IconButton icon="pause" label="Pause" onClick={() => order(j.id, 'pause')} />}{['paused', 'failed'].includes(j.state) && <IconButton icon={j.state === 'failed' ? 'again' : 'play'} label={j.state === 'failed' ? 'Try the rest again' : 'Go on'} onClick={() => order(j.id, 'resume')} />}
      {!over && <IconButton icon="x" label="Cancel" onClick={() => order(j.id, 'cancel')} />}{over && act && <Button kind="plain" icon="again" onClick={() => back(act.batch)}>Undo</Button>}{over && <IconButton icon="trash" label="Remove from the list" onClick={() => order(j.id, 'remove')} />}</div></div>
    {!over && <Line value={j.steps.length ? j.progress : null} ion />}
    {j.state === 'asks' && <form class="j-ask" onSubmit={e => { e.preventDefault(); if (words.trim()) order(j.id, 'answer', words).then(() => say('')) }}><b>{j.question}</b><div class="row"><input class="field grow" autofocus value={words} placeholder="Your answer" aria-label="Your answer" onInput={e => say(e.currentTarget.value)} /><Button onClick={() => order(j.id, 'answer', 'yes')}>Yes</Button><Button onClick={() => order(j.id, 'answer', 'no')}>No</Button></div></form>}
    {open && <ol class="j-steps">{j.steps.map(s => <li key={s.n} class={'s-' + s.state}><i>{s.state === 'done' ? <Icon name="check" /> : s.state === 'failed' ? <Icon name="x" /> : s.state === 'running' ? <span class="spin" /> : null}</i><div class="grow"><div>{s.do}</div><small><Icon name={PLACE[s.where]?.[0] ?? 'bolt'} />{PLACE[s.where]?.[1]}{s.after.length > 0 && ` · after ${s.after.join(', ')}`}{s.tries > 1 && ` · try ${s.tries}`}{s.doing && s.state === 'running' && ` · ${s.doing}`}</small>{s.state === 'failed' && s.note && <p class="bad">{s.note}</p>}{s.result && s.state === 'done' && <p>{s.result.length > 260 ? s.result.slice(0, 260) + '…' : s.result}</p>}</div></li>)}</ol>}
    {over && j.result && <p class="j-result">{j.result}</p>}</section>
}
function Now() {
  const p = data.value!, [text, write] = useState(''), live = p.jobs.filter(j => !['done', 'failed', 'cancelled'].includes(j.state)), past = p.jobs.filter(j => !live.includes(j))
  const go = (e: Event) => { e.preventDefault(); const request = text.trim(); if (request) { write(''); call<Page>('app.task_new', { request }).then(take).catch(x => { write(request); complain(x) }) } }
  return <><form class="row j-new" onSubmit={go}><input class="field grow" value={text} maxLength={1200} placeholder="Look up three phones, compare them and write it into a file" aria-label="A new task" onInput={e => write(e.currentTarget.value)} /><Button kind="main" icon="play" type="submit" disabled={!text.trim()}>Start</Button></form>
    {p.coming.length > 0 && <div class="j-coming">{p.coming.map(c => <div class="row" key={c.name}><Icon name="save" /><span class="grow cut">{c.name}</span><span class="mono dim">{size(c.size)}{c.speed > 0 && `, ${size(c.speed)}/s`}</span></div>)}</div>}
    {live.length > 0 ? live.map(j => <Task key={j.id} j={j} />) : !past.length && <Empty title="Nothing is running"><p>Give him something with several parts. He plans it, works while you do something else, and checks every step.</p></Empty>}
    {past.length > 0 && <><Group title="Before"><button type="button" class="link" onClick={() => order(0, 'clear')}>Clear the list</button></Group>{past.map(j => <Task key={j.id} j={j} />)}</>}</>
}

const DAY = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
const NEW: Partial<Flow> = { name: '', when: 'time', at: '18:00', days: [], minutes: 30, percent: 20, program: '', folder: '', project: '', like: '', only_from: '', only_until: '', only_with: '', do: '', on: true }
/** When, only if, then. Read from top to bottom it is the sentence he keeps. */
function Editor({ first, close }: { first: Partial<Flow>; close: () => void }) {
  const [f, put] = useState<Partial<Flow>>(first), p = data.value!, set = (x: Partial<Flow>) => put({ ...f, ...x }), needs = p.kinds[f.when!]?.needs, file = ['downloaded', 'file', 'installed', 'task'].includes(f.when!), [only, more] = useState(!!(f.only_from || f.only_until || f.only_with || (f.days?.length && f.when !== 'time')))
  const field = (key: keyof Flow, hint: string, style = '') => <input class="field" style={style} value={(f as any)[key] ?? ''} placeholder={hint} aria-label={hint} onInput={e => set({ [key]: e.currentTarget.value } as any)} />
  const days = <div class="picks j-days">{DAY.map((d, i) => <button type="button" key={d} aria-pressed={!!f.days?.includes(i)} onClick={() => set({ days: f.days?.includes(i) ? f.days.filter(x => x !== i) : [...(f.days ?? []), i] })}>{d}</button>)}</div>
  return <section class="j-editor"><div class="j-part"><h3>When</h3><div class="j-fields"><select class="field" value={f.when} aria-label="What starts it" onChange={e => set({ when: e.currentTarget.value })}>{Object.entries(p.kinds).map(([k, v]) => <option key={k} value={k}>{v.name}</option>)}</select>
      {needs === 'at' && <>{field('at', '18:00', 'width:90px')}{days}<small class="dim">No day chosen means every day.</small></>}
      {needs === 'minutes' && <label class="row"><input class="field mono" type="number" min={2} max={10080} style="width:90px" value={f.minutes} onInput={e => set({ minutes: +e.currentTarget.value })} />{f.when === 'every' ? 'minutes apart' : 'minutes away'}</label>}
      {needs === 'program' && field('program', 'Name of the program')}{needs === 'anyprogram' && field('program', 'Name of the program, empty for any')}{needs === 'folder' && <div class="row">{field('folder', 'documents/invoices', 'flex:1')}<Button onClick={() => call('app.folder_pick').then(x => x && set({ folder: x })).catch(complain)}>Choose</Button></div>}
      {needs === 'project' && <><input class="field" list="j-projects" value={f.project} placeholder="Name of the project" aria-label="Name of the project" onInput={e => set({ project: e.currentTarget.value })} /><datalist id="j-projects">{p.projects.map(x => <option key={x} value={x} />)}</datalist></>}
      {needs === 'percent' && <label class="row"><input class="field mono" type="number" min={5} max={90} style="width:90px" value={f.percent} onInput={e => set({ percent: +e.currentTarget.value })} />percent left</label>}{file && field('like', f.when === 'task' ? 'Only this task, empty for any' : 'Only names with this, or an ending like .pdf')}</div></div>
    <div class="j-part"><h3>Only if</h3><div class="j-fields">{only ? <><div class="row">Between {field('only_from', '08:00', 'width:90px')} and {field('only_until', '22:00', 'width:90px')}</div>{f.when !== 'time' && days}<div class="row">While {field('only_with', 'a program', 'width:200px')} is open</div></> : <button type="button" class="link" onClick={() => more(true)}>Add a condition</button>}</div></div>
    <div class="j-part"><h3>Then</h3><div class="j-fields"><textarea class="field" rows={3} maxLength={600} value={f.do} placeholder="Move the file to documents/pdf and tell me its name" aria-label="What he does" onInput={e => set({ do: e.currentTarget.value })} />{field('name', 'Name, two or three words')}</div></div>
    <div class="row"><Button kind="main" icon="check" onClick={() => call<Page>('app.flow', { data: f }).then(x => { take(x); close() }).catch(complain)}>Keep it</Button><Button onClick={close}>Cancel</Button></div></section>
}
function Flows() {
  const p = data.value!, [edit, open] = useState<Partial<Flow> | null>(null), [text, write] = useState(''), [busy, wait] = useState(false)
  const say = (e: Event) => { e.preventDefault(); if (!text.trim()) return; wait(true); call<Page>('app.flow', { text }).then(x => { take(x); write('') }).catch(complain).finally(() => wait(false)) }
  if (edit) return <Editor first={edit} close={() => open(null)} />
  return <><form class="row j-new" onSubmit={say}><input class="field grow" value={text} maxLength={700} placeholder="When a PDF is downloaded, move it to my documents" aria-label="Describe an automation" onInput={e => write(e.currentTarget.value)} /><Button kind="main" icon="plus" type="submit" busy={busy} disabled={!text.trim()}>Add</Button><Button icon="edit" onClick={() => open(NEW)}>Build it yourself</Button></form>
    {p.flows.length ? <div class="list">{p.flows.map(f => <div class="item" key={f.id}><div class="grow"><div class="text">{f.name}</div><div class="sub">{f.told}: {f.do}</div><div class="sub">{f.next ? `Next ${new Date(f.next * 1000).toLocaleString('en-GB', { weekday: 'short', hour: '2-digit', minute: '2-digit' })} · ` : ''}{f.count ? `ran ${f.count} times, last ${when(f.last)}` : 'has not run yet'}</div></div>
      <div class="tools"><IconButton icon="play" label="Try it now" onClick={() => call<Page>('app.flow', { id: f.id, run: true }).then(take).then(() => toast('Started', f.name)).catch(complain)} /><IconButton icon="edit" label="Change" onClick={() => open(f)} /><IconButton icon="trash" label="Delete" onClick={() => call<Page>('app.flow', { id: f.id, drop: true }).then(take).catch(complain)} /></div><Switch label={f.name} on={f.on} change={v => call<Page>('app.flow', { data: { ...f, on: v } }).then(take).catch(complain)} /></div>)}</div>
      : <Empty title="No automations yet"><p>Write what shall happen and when, or say it to him.</p></Empty>}</>
}
function Spaces() {
  const p = data.value!, [busy, wait] = useState('')
  const open = (name: string) => { wait(name); call('app.workspace', { name }).then(r => { take(r); toast(`${name} is back`, r.lost.length ? 'These did not open: ' + r.lost.join(', ') : '', r.lost.length > 0) }).catch(complain).finally(() => wait('')) }
  const save = (name = '') => ask({ title: 'Save this workspace', text: 'Which programs are open, with which folder or file, and where their windows stand. Private programs are left out.', yes: 'Save', fields: [{ key: 'name', label: 'Name', value: name, placeholder: 'Coding', max: 40 }], done: v => v.name.trim() && call<Page>('app.workspace', { name: v.name, how: 'save' }).then(take).catch(complain) })
  return <><div class="row" style="justify-content:flex-end;margin-bottom:12px"><Button kind="main" icon="save" onClick={() => save()}>Save what is open now</Button></div>
    {p.spaces.length ? <div class="list">{p.spaces.map(w => <div class="item" key={w.name}><div class="grow"><div class="text">{w.name}</div><div class="sub">{[...new Set(w.windows.map(x => x.name))].join(', ')} · {when(w.at)}</div></div><div class="tools"><IconButton icon="save" label="Save anew as it is now" onClick={() => save(w.name)} /><IconButton icon="trash" label="Delete" onClick={() => call<Page>('app.workspace', { name: w.name, how: 'drop' }).then(take).catch(complain)} /></div><Button busy={busy === w.name} onClick={() => open(w.name)}>Open</Button></div>)}</div>
      : <Empty title="No workspaces yet"><p>Arrange your windows, then save them under a name. “Open my coding workspace” brings them back.</p></Empty>}</>
}
function Acts() {
  const p = data.value!
  return p.acts.length ? <div class="list">{p.acts.map(a => <div class="item" key={a.batch}><div class="grow"><div class="text" style={a.undone ? 'color:var(--ash);text-decoration:line-through' : ''}>{a.words}</div><div class="sub">{when(a.at)}{a.undone && ' · taken back'}</div></div>{!a.undone && <Button icon="again" onClick={() => back(a.batch)}>Undo</Button>}</div>)}</div>
    : <Empty title="Nothing to take back"><p>Files and folders he makes, changes, moves or deletes appear here.</p></Empty>
}
/** A task in the conversation that ordered it, alive for as long as it runs. */
export function JobCard({ id, title }: { id: number; title: string }) {
  useEffect(() => { if (!data.value) load() }, [])
  const j = data.value?.jobs.find(x => x.id === id)
  return <div class="j-card">{j ? <Task j={j} /> : <section class="j-task"><b>{title}</b><p class="dim">{data.value ? 'No longer on the list' : 'One moment'}</p></section>}</div>
}
type Tab = 'now' | 'flows' | 'spaces' | 'acts'
const ABOUT: Record<Tab, string> = { now: 'What he is working on, step by step. It goes on after a restart.', flows: 'What he does by himself, and when.', spaces: 'Your windows as they stand, to bring back with one word.', acts: 'What he changed on this PC. Nothing newer is ever overwritten when you take something back.' }
export function Tasks() {
  const [tab, open] = useState<Tab>('now'), p = data.value
  useEffect(() => { load() }, [tab])
  const live = p?.jobs.filter(j => ['running', 'asks'].includes(j.state)).length
  return <div class="page"><div class="scroll"><div class="sheet"><div class="head enter"><div class="grow"><h1>Tasks</h1><p>{ABOUT[tab]}</p></div></div>
    <div class="row enter" style="--i:1;margin-bottom:22px"><Segments label="Kind" options={[['now', live ? `Tasks ${live}` : 'Tasks'], ['flows', 'Automations'], ['spaces', 'Workspaces'], ['acts', 'Undo']]} value={tab} change={open} /></div>
    {p && (tab === 'now' ? <Now /> : tab === 'flows' ? <Flows /> : tab === 'spaces' ? <Spaces /> : <Acts />)}</div></div></div>
}
