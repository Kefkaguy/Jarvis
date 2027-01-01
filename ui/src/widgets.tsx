// The command page before anything is said. Each small panel says by itself how much it matters now, and the page shows what matters most, or what the owner has chosen.
import { signal } from '@preact/signals'
import { useEffect, useState } from 'preact/hooks'
import { call, on } from './bridge'
import { gib, size, when } from './format'
import { learn, mind } from './mind'
import { hhmm, iso, next } from './pages/calendar'
import { post } from './pages/mail'
import { act, go, heads, live, memory, openChat, prefs, set, show, system, tell } from './store'
import { complain, Icon, IconButton, Line } from './ui'

const jobs = signal<any[]>([]), coming = signal<any[]>([])
on('jobs', j => { jobs.value = j }); on('coming', c => { coming.value = c })
const order = (id: number, how: string) => call('app.task', { id, how }).then(p => { jobs.value = p.jobs }).catch(complain)
interface Widget { id: string; name: string; /** 0: nothing to say. 1: nice to have. Above 5: it is happening now. */ score: () => number; body: () => any }
const going = () => jobs.value.filter(j => ['running', 'asks', 'paused'].includes(j.state)), soon = () => next.value.filter(e => e.on === iso(new Date())).length
const reminders = () => (memory.value.pages.Scheduled ?? []).filter(r => r[3] === 'forget')
const project = () => mind.value?.projects.find(p => p.id === mind.value!.now) ?? mind.value?.projects.find(p => mind.value!.recent.includes(p.id))
const Fact = ({ name, children }: any) => <div class="fact">{name}{children}</div>, Go = ({ to, children }: any) => <button type="button" class="link" onClick={() => go(to)}>{children}</button>
export const WIDGETS: Widget[] = [
  { id: 'task', name: 'Doing now', score: () => going().some(j => j.state === 'asks') ? 10 : going().length || live.value.task ? 9 : 0, body: () => <>{live.value.task && <Fact name={<><i class="spin" /><span class="cut">{live.value.task}</span></>} />}{going().slice(0, 2).map(j => <div class="g-job" key={j.id}><div class="row"><button type="button" class="cut grow" onClick={() => go('tasks')}>{j.title}</button>{j.state === 'running' ? <IconButton icon="pause" label="Pause" onClick={() => order(j.id, 'pause')} /> : j.state === 'paused' ? <IconButton icon="play" label="Go on" onClick={() => order(j.id, 'resume')} /> : null}<IconButton icon="x" label="Cancel" onClick={() => order(j.id, 'cancel')} /></div><Line value={j.steps.length ? j.progress : null} ion />
    <small class="cut">{j.state === 'asks' ? j.question : j.steps.find((s: any) => s.state === 'running')?.do ?? (j.state === 'paused' ? 'Paused' : 'Planning')}</small></div>)}</> },
  { id: 'downloads', name: 'Arriving', score: () => coming.value.length ? 8 : 0, body: () => coming.value.slice(0, 3).map(c => <Fact key={c.name} name={<span class="cut">{c.name}</span>}><b class="mono">{size(c.size)}</b></Fact>) },
  { id: 'next', name: 'Next', score: () => next.value.length ? 5 + Math.min(2, soon()) : 0, body: () => next.value.slice(0, 3).map(e => <Go to="calendar" key={e.id + e.on}><span class="cut grow">{e.title}</span><span class="mono dim">{e.start === null ? 'All day' : (e.on === iso(new Date()) ? '' : 'Tmrw ') + hhmm(e.start)}</span></Go>) },
  { id: 'reminders', name: 'Reminders', score: () => reminders().length ? 5 : 0, body: () => reminders().slice(0, 3).map(r => <Fact key={r[4]} name={<span class="cut">{r[0]}</span>} />) },
  { id: 'project', name: 'Your project', score: () => project() ? mind.value!.now ? 6 : 3 : 0, body: () => { const p = project()!, open = mind.value!.memories.filter(e => e.project === p.id && e.kind === 'open' && !['done', 'dropped', 'archived', 'over', 'old'].includes(e.state)); return <><Go to="memory"><span class="cut grow">{p.name}</span><span class="mono dim">{when(p.last)}</span></Go>{open.slice(0, 2).map(e => <Fact key={e.id} name={<span class="cut">{e.body}</span>} />)}<button type="button" class="link" onClick={() => tell(`Where did we leave off with ${p.name}?`)}>Where did we leave off?</button></> } },
  { id: 'mail', name: 'Mail', score: () => post.value?.unread ? 4 : 0, body: () => <Go to="mail"><span class="grow">Unread</span><span class="mono ion">{post.value?.unread}</span></Go> },
  { id: 'music', name: 'Music', score: () => live.value.track ? 2 : 0, body: () => <div class="g-job"><div class="row"><span class="cut grow">{live.value.track}</span><IconButton icon={live.value.play === 'Pause' ? 'pause' : 'play'} label={live.value.play} onClick={() => act('toggle')} /><IconButton icon="next" label="Another one" onClick={() => act('next')} /></div><small class="cut">{live.value.artist}</small></div> },
  { id: 'chats', name: 'Recent conversations', score: () => heads.value.length ? 2.5 : 1, body: () => <>{heads.value.slice(0, 3).map(c => <button type="button" class="link" key={c.id} onClick={() => show(c.id)}><span class="cut grow">{c.title}</span><span class="mono dim">{when(c.used)}</span></button>)}<button type="button" class="link" onClick={() => { openChat.value = null; show(null) }}>New conversation</button></> },
  { id: 'pc', name: 'This PC', score: () => { const s = system.value; return !s ? 1 : s.ram.used / s.ram.total > .88 || s.now.cpu > 90 ? 7 : 2 }, body: () => { const s = system.value, card = s?.card; return <><Fact name="Model"><b class="cut" style="max-width:130px" title={live.value.model}>{live.value.chatOn ? live.value.model.split(/[-_ ]Q\d/i)[0] || 'None' : 'Off'}</b></Fact>{card && <Fact name="Video memory"><b class="mono">{gib(card.used)} / {gib(card.vram)} GB</b></Fact>}{s && <Fact name="Memory"><b class="mono">{gib(s.ram.used)} / {gib(s.ram.total)} GB</b></Fact>}<Go to="system">System</Go></> } },
  { id: 'speed', name: 'Last answer', score: () => system.value?.speed ? .6 : 0, body: () => { const v = system.value?.speed; return v ? <><Fact name="Speed"><b class="mono">{v.rate} tokens/s</b></Fact><Fact name="Read the question"><b class="mono">{v.first} ms</b></Fact></> : <Fact name="No answer yet" /> } },
  { id: 'clock', name: 'Clock', score: () => .5, body: () => <div class="g-clock">{new Date().toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })}</div> }]

export function Dashboard() {
  const [edit, change] = useState(false), [, tick] = useState(0), [grab, hold] = useState(''), auto = prefs.value.widget_way !== 'mine'
  useEffect(() => { call('app.tasks').then(p => { jobs.value = p.jobs; coming.value = p.coming }).catch(() => { }); if (!mind.value) learn(); const t = setInterval(() => tick(n => n + 1), 20000); return () => clearInterval(t) }, [])
  const mine = (prefs.value.widgets || WIDGETS.slice(0, 9).map(w => w.id).join()).split(',').map((id: string) => WIDGETS.find(w => w.id === id)).filter(Boolean) as Widget[]
  const rows = innerHeight < 800 ? 2 : 3, shown = auto ? WIDGETS.map(w => ({ w, s: w.score() })).filter(x => x.s >= 1).sort((a, b) => b.s - a.s).slice(0, rows * 2).map(x => x.w) : mine.filter(w => w.score() > 0 || edit).slice(0, 8)
  const keep = (list: Widget[]) => { set('widgets', list.map(w => w.id).join()); if (auto) set('widget_way', 'mine') }
  // The most important stands on the right, next to where the eyes go after the core.
  const side = (k: number) => shown.filter((_, i) => i % 2 === k)
  const Panel = ({ w }: { w: Widget }) => <section class={'g-widget' + (grab === w.id ? ' g-held' : '')} draggable={edit} onDragStart={() => hold(w.id)} onDragEnd={() => hold('')} onDragOver={e => edit && e.preventDefault()} onDrop={() => { const from = mine.find(x => x.id === grab); if (from && from !== w) { const list = mine.filter(x => x !== from); list.splice(list.indexOf(w), 0, from); keep(list) } }}>
    <h3>{w.name}{edit && <IconButton icon="x" label={`Take ${w.name} away`} onClick={() => keep(mine.filter(x => x !== w))} />}</h3>{w.score() > 0 ? w.body() : <div class="fact dim">Nothing at the moment</div>}</section>
  return <><aside class="l enter" style="--i:2">{side(1).map(w => <Panel key={w.id} w={w} />)}</aside><aside class="r enter" style="--i:3">{side(0).map(w => <Panel key={w.id} w={w} />)}</aside>
    <div class={'g-edit' + (edit ? ' on' : '')}>{edit && <><button type="button" aria-pressed={auto} onClick={() => set('widget_way', auto ? 'mine' : 'auto')}>{auto ? 'He chooses what matters now' : 'You choose'}</button>{!auto && WIDGETS.filter(w => !mine.includes(w)).map(w => <button type="button" key={w.id} onClick={() => keep([...mine, w])}><Icon name="plus" />{w.name}</button>)}</>}<IconButton icon={edit ? 'check' : 'edit'} label={edit ? 'Done' : 'Change these panels'} onClick={() => change(!edit)} /></div></>
}
