// Projects as a board: what is open, what waits, what is done. A card is moved by pulling it over, and he knows it from then on.
import { useState } from 'preact/hooks'
import { call } from './bridge'
import { span, when } from './format'
import { learn, mind } from './mind'
import { tell } from './store'
import { ask, Button, complain, Empty, Icon, IconButton, Line } from './ui'

const COLUMNS: [string, string, string][] = [['', 'back', 'Active'], ['waiting', 'waiting', 'Waiting'], ['paused', 'paused', 'Paused'], ['done', 'done', 'Completed']]
export function Board() {
  const m = mind.value, [only, choose] = useState(0), [held, hold] = useState(0), [over, aim] = useState('')
  if (!m) return null
  const tasks = m.memories.filter(e => e.kind === 'open' && ['', 'waiting', 'paused', 'done'].includes(e.state)), mine = tasks.filter(t => !only || t.project === only), name = (id: number) => m.projects.find(p => p.id === id)?.name
  const move = (id: number, how: string) => call('app.mend', { id, how }).then(learn).catch(complain)
  const add = () => ask({ title: only ? `New task for ${name(only)}` : 'New task', yes: 'Add', fields: [{ key: 'body', label: 'What is to be done?', area: true, max: 300 }], done: v => v.body.trim() && call('app.task_keep', { body: v.body, project: only }).then(learn).catch(complain) })
  const shown = m.projects.filter(p => p.state !== 'no').sort((a, b) => (b.id === m.now ? 1 : 0) - (a.id === m.now ? 1 : 0) || b.last - a.last).slice(0, 12)
  if (!shown.length && !tasks.length) return <Empty title="No projects yet"><p>Tell him what you are making, or allow him the folders it lies in.</p></Empty>
  return <div class="q-board"><div class="q-projects">{shown.map(p => { const all = tasks.filter(t => t.project === p.id), done = all.filter(t => t.state === 'done').length; return <button type="button" key={p.id} class="q-project" aria-pressed={only === p.id} onClick={() => choose(only === p.id ? 0 : p.id)}><b class="cut">{p.name}</b><small>{m.now === p.id ? 'Now' : when(p.last)}{p.week >= 60 && `, ${span(p.week)} this week`}</small><Line value={all.length ? done / all.length : 0} ion /><small class="mono">{all.length ? `${done} / ${all.length}` : 'no tasks'}</small></button> })}</div>
    <div class="row q-head">{only > 0 ? <><h3 class="grow">{name(only)}</h3><Button icon="chat" onClick={() => tell(`Where did we leave off with ${name(only)}?`)}>Where did we leave off?</Button></> : <span class="grow dim">All projects. Choose one to see only its tasks.</span>}<Button kind="main" icon="plus" onClick={add}>New task</Button></div>
    <div class="q-columns">{COLUMNS.map(([state, how, title]) => { const rows = mine.filter(t => t.state === state).sort((a, b) => b.at - a.at).slice(0, 40); return <section key={title} class={over === title && held ? 'q-over' : ''} onDragOver={e => { e.preventDefault(); aim(title) }} onDragLeave={() => aim('')} onDrop={() => { if (held) move(held, how); hold(0); aim('') }}><h3>{title}<small class="mono">{rows.length}</small></h3>
      {rows.map(t => <article key={t.id} draggable class={held === t.id ? 'q-held' : ''} onDragStart={() => hold(t.id)} onDragEnd={() => hold(0)}><p>{t.body}</p><div class="row"><small class="cut grow">{!only && name(t.project)}</small>{state !== 'done' && <IconButton icon="check" label="Completed" onClick={() => move(t.id, 'done')} />}{state === 'done' && <IconButton icon="again" label="Open again" onClick={() => move(t.id, 'back')} />}</div></article>)}{!rows.length && <p class="dim q-none">Pull a task here</p>}</section> })}</div></div>
}
