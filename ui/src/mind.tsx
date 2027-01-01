// What he understands about the owner: entries with their source and how sure he is, projects, days, and the folders he may look into.
import { signal } from '@preact/signals'
import { useEffect, useState } from 'preact/hooks'
import { call, on } from './bridge'
import { Allow, FileList, Tree } from './files'
import { plural, span, when } from './format'
import { set as choose, tell } from './store'
import { ask, Button, complain, Empty, Group, Icon, IconButton, toast } from './ui'

interface Entry { id: number; kind: string; body: string; at: number; source: string; sure: number; until: number; project: number; proof: string; chat: string; heard: number; state: string; next: number; last: number }
interface Project { id: number; name: string; folder: string; about: string; state: string; last: number; seconds: number; week: number }
interface Mind { memories: Entry[]; projects: Project[]; days: { id: number; body: string; day: string; at: number }[]; now: number; folders: { path: string; files: number }[]; index: any; follows: boolean; recent: number[]; choices: Record<string, number[]>; usual: { path: string; name: string }[] }
export const mind = signal<Mind | null>(null)
export const learn = () => call<Mind>('app.mind', { all: true }).then(m => { mind.value = m }).catch(complain)
on('mind', () => { if (mind.value) learn() })

const KIND: [string, string][] = [['', 'Everything'], ['about', 'About you'], ['like', 'Likes'], ['decision', 'Decisions'], ['open', 'To finish'], ['goal', 'Aims'], ['manner', 'How he talks'], ['before', 'Earlier']]
const group = (e: Entry) => e.kind === 'note' || e.kind === 'learned' ? 'about' : e.kind
const day = (at: number) => new Date(at * 1000).toLocaleDateString('en-GB', { day: 'numeric', month: 'long' })
const source = (e: Entry) => e.source === 'told' ? 'You told him' : e.source === 'seen' ? 'He noticed it' : 'From what you said'
const STATE: Record<string, string> = { old: 'Replaced', done: 'Completed', dropped: 'Abandoned', archived: 'Archived', over: 'Over', doubt: 'Not sure', paused: 'Paused', waiting: 'Waiting' }
/** What can become of a task. Paused and waiting ones stay on the list. */
const TASK: [string, string][] = [['back', 'Active'], ['paused', 'Paused'], ['waiting', 'Waiting'], ['done', 'Completed'], ['dropped', 'Abandoned'], ['archived', 'Archived']]
const lives = (e: Entry) => e.state === '' || e.state === 'paused' || e.state === 'waiting'
const mend = (id: number, how: string, more = {}) => call('app.mend', { id, how, ...more }).then(learn).catch(complain)

/** How sure he is, as a line that fills. */
const Sure = ({ e }: { e: Entry }) => <span class="k-sure" title={`${Math.round(e.sure * 100)} percent sure${e.heard > 1 ? `, heard ${e.heard} times` : ''}`}><i style={{ width: e.sure * 100 + '%' }} /></span>
function Line({ e, plain }: { e: Entry; plain?: boolean }) {
  const [more, open] = useState(false), m = mind.value!, p = m.projects.find(p => p.id === e.project), newer = e.next && m.memories.find(x => x.id === e.next), past = !lives(e) && e.state !== 'doubt'
  const edit = () => ask({ title: 'Correct him', yes: 'Save', fields: [{ key: 'body', label: 'What is right?', area: true, value: e.body }], done: v => v.body.trim() && call('app.rewrite', { id: e.id, body: v.body }).then(learn).catch(complain) })
  return <div class={'item k-item ' + (past ? 'past' : '')}><button type="button" class="grow k-body" aria-expanded={more} onClick={() => open(!more)}><span class="text">{e.body}</span>
    <span class="sub"><Sure e={e} />{e.state ? <b class={'k-state s-' + e.state}>{STATE[e.state]}</b> : ''}{source(e)}, {day(e.at)}{p && !plain ? ` · ${p.name}` : ''}{e.until && !past ? ` · until ${day(e.until)}` : ''}</span>
    {more && <span class="k-more">{e.proof && <span>“{e.proof}”</span>}{newer && <span>Now: {newer.body}</span>}{!e.proof && !newer && <span>{e.source === 'told' ? 'Your own words.' : 'Worked out from how you write and what you do.'}</span>}</span>}</button>
    <div class="tools">{e.kind === 'open' && e.state !== 'doubt' && <select class="field k-pick" aria-label="State of this task" value={e.state || 'back'} onChange={x => mend(e.id, x.currentTarget.value)}>{TASK.map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select>}{e.kind === 'open' ? (past ? null : <IconButton icon="edit" label="Correct" onClick={edit} />) : past ? <IconButton icon="again" label="This is still true" onClick={() => mend(e.id, 'back')} /> : <>{e.sure < 1 && <IconButton icon="check" label="That is right" onClick={() => mend(e.id, 'right')} />}<IconButton icon="edit" label="Correct" onClick={edit} /></>}
      <IconButton icon="trash" label="Forget for good" onClick={() => mend(e.id, 'forget')} /></div></div>
}

/** Shown until both are decided: without them he knows only what he is told. */
function Start() {
  const m = mind.value!, [folders, pick] = useState(false)
  if (m.folders.length && m.follows) return null
  return <div class="k-start"><div class="grow"><b>Let him follow your work</b><p>He can recognise your projects by the files you change and the window in front, and take up where you left off. Titles of windows are only compared with your file names and never kept.</p></div>
    <div class="row">{!m.folders.length && <Button icon="folder" onClick={() => pick(!folders)}>Choose folders</Button>}{!m.follows && <Button icon="eye" onClick={() => choose('tracking', true).then(() => choose('projects', true)).then(learn)}>Follow my work</Button>}</div>
    {folders && !m.folders.length && <div style="flex-basis:100%"><Allow usual={m.usual} done={() => { learn(); toast('He is looking through them now') }} /></div>}</div>
}
export function Known() {
  const m = mind.value, [kind, only] = useState('')
  if (!m) return null
  const rows = m.memories.filter(e => kind === 'before' ? !lives(e) && e.state !== 'doubt' : lives(e) && (!kind || group(e) === kind)), doubts = kind ? [] : m.memories.filter(e => e.state === 'doubt'), count = (k: string) => m.memories.filter(e => k === 'before' ? !lives(e) && e.state !== 'doubt' : lives(e) && (!k || group(e) === k)).length
  return <><Start />
    {doubts.filter(e => e.kind === 'open').map(e => <div class="k-doubt" key={e.id}><h3>“{e.body}”. Which one is that?</h3>{(m.choices[e.id] ?? []).map(id => m.memories.find(x => x.id === id)).filter(Boolean).map(x => <button type="button" key={x!.id} onClick={() => mend(x!.id, 'done').then(() => mend(e.id, 'forget'))}>{x!.body}<small>{m.projects.find(p => p.id === x!.project)?.name ?? 'No project'}</small></button>)}<button type="button" onClick={() => mend(e.id, 'done')}>Something else, just note it</button></div>)}
    {doubts.filter(e => e.kind !== 'open').map(e => { const old = m.memories.find(x => x.id === e.next); return <div class="k-doubt" key={e.id}><h3>Which is right?</h3><button type="button" onClick={() => mend(e.id, 'right').then(() => old && mend(old.id, 'replaced', { next: e.id }))}>{e.body}<small>{source(e)}, {day(e.at)}</small></button>{old && <button type="button" onClick={() => mend(old.id, 'right').then(() => mend(e.id, 'forget'))}>{old.body}<small>{source(old)}, {day(old.at)}</small></button>}</div> })}
    <div class="k-kinds">{KIND.filter(([k]) => !k || count(k)).map(([k, n]) => <button type="button" key={k} class="t-kind" aria-pressed={kind === k} onClick={() => only(k)}>{n}<small>{count(k)}</small></button>)}</div>
    {rows.length ? <div class="list">{rows.map(e => <Line key={e.id} e={e} />)}</div> : <Empty title="Nothing yet"><p>Talk with him, say “Jarvis, remember that…”, or add a note.</p></Empty>}</>
}

export function Projects() {
  const m = mind.value, [one, pick] = useState<any>(null)
  const show = (id: number) => one?.id === id ? pick(null) : call('app.project_open', { id }).then(pick).catch(complain)
  useEffect(() => { if (one) call('app.project_open', { id: one.id }).then(pick).catch(() => pick(null)) }, [m])
  if (!m) return null
  const change = (p?: Project) => ask({ title: p ? 'Change project' : 'New project', yes: 'Save', fields: [{ key: 'name', label: 'Name', value: p?.name, max: 60 }, { key: 'about', label: 'What is it?', value: p?.about, area: true, max: 300 }], done: v => v.name.trim() && call('app.project', { id: p?.id ?? 0, name: v.name, about: v.about }).then(learn).catch(complain) })
  return <><Start /><div class="row" style="justify-content:flex-end;margin-bottom:10px"><Button kind="plain" icon="plus" onClick={() => change()}>New project</Button></div>
    {m.projects.length ? <div class="k-projects">{m.projects.map(p => { const open = m.memories.filter(e => e.project === p.id && e.kind === 'open' && lives(e)), mine = one?.id === p.id; return <section class={'k-project ' + (mine ? 'on' : '')} key={p.id}>
      <button type="button" class="k-head" aria-expanded={mine} onClick={() => show(p.id)}><span class="grow"><b>{p.name}{m.now === p.id ? <em>Now</em> : m.recent.includes(p.id) && <em class="was">Recently</em>}</b><span>{p.about || (p.folder ? p.folder.split('\\').slice(-2).join(' / ') : 'Named by you')}</span></span>
        <span class="k-facts"><span class="mono">{when(p.last)}</span>{p.week >= 60 && <span class="mono">{span(p.week)} this week</span>}{open.length > 0 && <span class="ion">{open.length} to finish</span>}</span><Icon name="down" /></button>
      {mine && <div class="k-inside">{['open', 'decision', 'goal', 'learned', 'note'].map(k => { const rows = one.memories.filter((e: Entry) => e.kind === k && (lives(e) || k === 'open' && e.state === 'done')); return rows.length ? <div key={k}><Group title={{ open: 'To finish', decision: 'Decided', goal: 'Aims', learned: 'About it', note: 'Notes' }[k]!} /><div class="list">{rows.map((e: Entry) => <Line key={e.id} e={e} plain />)}</div></div> : null })}
        {one.files.length > 0 && <><Group title="Changed last" /><FileList items={one.files.map((f: any) => ({ id: f.id, name: f.name, folder: f.folder, kind: f.kind, size: f.size, at: f.at, match: 'name' }))} most={5} /></>}
        <div class="row k-foot"><Button icon="chat" onClick={() => tell(`Where did we leave off with ${p.name}?`)}>Where did we leave off?</Button><span class="grow" /><IconButton icon="edit" label="Change" onClick={() => change(p)} /><IconButton icon="no" label="This is no project" onClick={() => call('app.project', { id: p.id, state: 'no' }).then(learn).catch(complain)} /></div></div>}</section> })}</div>
      : <Empty title="No projects yet"><p>{m.folders.length ? 'He looks for them in your folders while nobody needs him.' : 'Allow him some folders, or tell him what you are making.'}</p></Empty>}</>
}

export function Days() {
  const m = mind.value, [busy, wait] = useState(false)
  if (!m) return null
  return <><Start /><div class="row" style="justify-content:flex-end;margin-bottom:10px"><Button kind="plain" icon="again" busy={busy} onClick={() => { wait(true); call('app.today').then(learn).catch(complain).finally(() => wait(false)) }}>Write about today</Button></div>
    {m.days.length ? <div class="k-days">{m.days.map(d => <article key={d.id}><h3>{new Date(d.at * 1000).toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long' })}</h3><p>{d.body}</p><IconButton icon="trash" label="Forget this day" onClick={() => mend(d.id, 'forget')} /></article>)}</div>
      : <Empty title="No days yet"><p>The first one is written tomorrow.</p></Empty>}</>
}

export function FilesAllowed() {
  const m = mind.value, [at, go] = useState('')
  useEffect(() => { const t = setInterval(() => { if (mind.value?.index?.busy || mind.value?.index?.left) learn() }, 2500); return () => clearInterval(t) }, [])
  if (!m) return null
  const put = (paths: string[]) => call('app.folders', { paths }).then(learn).catch(complain), x = m.index
  if (!m.folders.length) return <div class="card t-card"><Tree hits={[]} tall={220} waiting /><Allow usual={m.usual} done={() => learn()} /></div>
  return <><div class="card t-card"><Tree hits={[]} place={{ at, go }} tall={340} /></div>
    <p class="dim" style="margin:12px 2px 22px">{plural(x.files, 'file')} known, {x.read.toLocaleString('en-GB')} of them with what is written inside.{x.left > 0 ? ` ${x.left.toLocaleString('en-GB')} still to read, in the background.` : ''}{x.meaning ? '' : ' Search by meaning needs the part “Words and their meaning” under Models.'}</p>
    <div class="list">{m.folders.map(f => <div class="item" key={f.path}><Icon name="folder" /><div class="grow"><div class="text">{f.path.split('\\').pop()}</div><div class="sub">{f.path} · {plural(f.files, 'file')}</div></div><div class="tools" style="opacity:1"><IconButton icon="trash" label="Take this folder back" onClick={() => put(m.folders.filter(o => o !== f).map(o => o.path))} /></div></div>)}</div>
    <div class="row" style="margin-top:16px"><Button icon="plus" onClick={() => call('app.folder_pick').then(p => p && put([...m.folders.map(f => f.path), p])).catch(complain)}>Another folder</Button><Button kind="plain" onClick={() => call('app.everything').then(learn).catch(complain)}>The whole PC</Button></div></>
}

const WHERE: [string, string][] = [['memory', 'Remembered'], ['project', 'Projects'], ['day', 'Days'], ['talk', 'Conversations'], ['file', 'Files']]
/** One search over all of it, by meaning. */
export function Everything({ query }: { query: string }) {
  const [found, set] = useState<any[] | null>(null)
  useEffect(() => { let here = true; const t = setTimeout(() => call('app.search', { text: query }).then(f => here && set(f)).catch(complain), 180); return () => { here = false; clearTimeout(t) } }, [query])
  if (!found) return null
  if (!found.length) return <Empty title="Nothing found"><p>Try other words, he searches by meaning.</p></Empty>
  return <>{WHERE.map(([s, title]) => { const rows = found.filter(f => f.source === s); return rows.length ? <div key={s} style="margin-bottom:24px"><Group title={title} />{s === 'file' ? <FileList items={rows} /> : <div class="list">{rows.map(f => { const e = s === 'memory' && mind.value?.memories.find(x => String(x.id) === f.key); return e ? <Line key={f.id} e={e} /> : <div class="item" key={f.id}><div class="grow"><div class="text">{f.name && s !== 'talk' ? (s === 'day' ? day(f.at) : f.name) : f.text}</div><div class="sub">{f.name && s !== 'talk' ? f.text : day(f.at)}</div></div></div> })}</div>}</div> : null })}</>
}
