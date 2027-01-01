import { useEffect, useMemo, useRef, useState } from 'preact/hooks'
import { Days, Everything, FilesAllowed, Known, learn, mind, Projects } from '../mind'
import { call } from '../bridge'
import { act, memory, Row } from '../store'
import { meeting } from '../meet'
import { ask, Button, complain, Empty, Group, IconButton, Segments, toast } from '../ui'

type Tab = 'Notes' | 'Projects' | 'Days' | 'Files' | 'Scheduled' | 'Music memory' | 'Activity' | 'Apps' | 'Chat' | 'Map'
const TABS: [Tab, string][] = [['Notes', 'You'], ['Projects', 'Projects'], ['Days', 'Days'], ['Files', 'Files'], ['Scheduled', 'Reminders'], ['Activity', 'Activity'], ['Apps', 'Apps'], ['Music memory', 'Music'], ['Chat', 'Older'], ['Map', 'Map']]
const ABOUT: Record<Tab, string> = {
  Notes: 'What he knows about you, where he has it from and how sure he is. Correct him here or just tell him.', Projects: 'What you work on, with what was decided and what is unfinished. Found in your folders or named by you.',
  Days: 'A few sentences about each day, written the day after from what really happened.', Files: 'The folders he may look into. The index stays on this PC.',
  Scheduled: 'He says these aloud when the time comes, while Jarvis is open.', 'Music memory': 'Songs and moods he connects with what you do.',
  Activity: 'What you told him, what he saw on your screen every few hours, and the apps you used if tracking is on.', Apps: 'Say what you use an app for, so he understands what you are doing.', Chat: 'Spoken exchanges from earlier versions. New ones are under Conversations.', Map: 'How the things he remembers hang together.',
}
const WIPES: Partial<Record<Tab, [string, string]>> = { Notes: ['notes', 'notes and reminders'], Scheduled: ['notes', 'notes and reminders'], 'Music memory': ['music', 'everything learned about your music'], Projects: ['projects', 'all projects and working times'], Activity: ['activity', 'all recorded activity and the diary'], Chat: ['chat', 'all saved spoken exchanges'] }
const REMOVE = ['forget', 'forget_song', 'forget_app', 'unassign']

export function Memory() {
  const [tab, open] = useState<Tab>('Notes'), [query, find] = useState(''), m = memory.value, over = ['Notes', 'Projects', 'Days', 'Files'].includes(tab)
  useEffect(() => { act('refresh'); learn() }, [])
  useEffect(() => { learn() }, [m])
  const rows = useMemo(() => (m.pages[tab] ?? []).filter(r => !['wipe', 'note', 'alarm', 'settings', 'record', 'mute'].includes(r[3] ?? '')), [m, tab])
  const wanted = query.toLowerCase(), shown = wanted ? rows.filter(r => r[3] !== 'head' && (r[0] + ' ' + r[1]).toLowerCase().includes(wanted)) : rows
  const add = () => tab === 'Scheduled' ? ask({ title: 'New reminder', yes: 'Remind me', fields: [{ key: 'body', label: 'What about?' }, { key: 'minutes', label: 'In how many minutes?', type: 'number', value: '30' }], done: v => v.body.trim() && call('app.remember', { kind: 'alarm', body: v.body, minutes: +v.minutes || 30 }).catch(complain) })
    : ask({ title: 'New note', yes: 'Remember', fields: [{ key: 'body', label: 'What should he remember?', area: true }], done: v => v.body.trim() && call('app.remember', { kind: 'note', body: v.body }).catch(complain) })
  const assign = (r: Row) => ask({ title: r[0], text: 'What do you do in this app?', yes: 'Save', fields: [{ key: 'activity', label: 'Activity, empty for none', value: r[2] === 'Change' ? r[1] : '', max: 60 }], done: v => call('app.assign', { exe: r[4], activity: v.activity }).catch(complain) })
  const wipe = WIPES[tab]
  const [habits, know] = useState<any[]>([]), told = (h: any) => call('app.habit', h).then(know).catch(complain)
  useEffect(() => { call('app.habits').then(know).catch(complain) }, [m])
  const teach = (h: any) => ask({ title: 'When you say something', yes: 'Save', fields: [{ key: 'when', label: 'When', area: true, value: h.when, max: 120 }, { key: 'does', label: 'He does', area: true, value: h.does, max: 300 }, { key: 'varies', label: 'He asks first about, empty for never', value: h.varies, max: 120 }], done: v => v.when.trim() && v.does.trim() && told({ id: h.id, when: v.when, does: v.does, varies: v.varies }) })
  return <div class="page"><div class="scroll"><div class="sheet">
    <div class="head enter"><div class="grow"><h1>Memory</h1><p>{ABOUT[tab]}</p></div>
      {tab === 'Notes' && <Button onClick={() => { meeting.value = true }}>Questions about you</Button>}{(tab === 'Notes' || tab === 'Scheduled') && <Button kind="main" icon="plus" onClick={add}>{tab === 'Notes' ? 'New note' : 'New reminder'}</Button>}</div>
    <div class="row enter" style="--i:1;margin-bottom:22px"><Segments label="Kind of memory" options={TABS.filter(t => t[0] !== 'Chat' || m.pages.Chat?.length)} value={tab} change={t => { open(t); find('') }} /><span class="grow" />{<input class="field" style="width:190px" placeholder={over ? 'Search everything' : 'Search'} aria-label="Search memory" value={query} onInput={e => find(e.currentTarget.value)} />}</div>
    {tab === 'Notes' && habits.length > 0 && !query && <div style="margin-bottom:26px"><Group title="Habits you taught him" /><div class="list">{habits.map(h => <div class="item" key={h.id}><div class="grow"><div class="text">When {h.shown}: {h.does}</div><div class="sub">{h.varies ? `Asks each time: ${h.asks}` : 'Does it without asking'}{h.uses?.length ? ` · last time ${h.uses[h.uses.length - 1].said || 'the same'}` : ''}</div></div><div class="tools"><IconButton icon="edit" label="Change" onClick={() => teach(h)} /><IconButton icon="trash" label="Forget this habit" onClick={() => told({ id: h.id, drop: true })} /></div></div>)}</div></div>}
    {over && query.trim().length > 1 ? <Everything query={query} /> : tab === 'Notes' ? <Known /> : tab === 'Projects' ? <Projects /> : tab === 'Days' ? <Days /> : tab === 'Files' ? <FilesAllowed /> : tab === 'Map' ? <Map /> : shown.length ? <div class="list">{shown.map((r, i) => r[3] === 'head' ? <Group key={'h' + i} title={r[0]} /> : <div class="item" key={r[4] ?? i}><div class="grow"><div class="text" style="overflow-wrap:anywhere;white-space:pre-wrap">{r[0]}</div>{r[1] && <div class="sub">{r[1].replace(/ · (note|alarm|chat)$/, '')}</div>}</div>
      {r[3] === 'assign' && <Button kind="plain" onClick={() => assign(r)}>{r[2]}</Button>}
      {REMOVE.includes(r[3] ?? '') && <div class="tools"><IconButton icon="trash" label={'Forget ' + r[0].slice(0, 40)} onClick={() => act(r[3]!, r[4])} /></div>}</div>)}</div>
      : <Empty title={query ? 'Nothing found' : ({ Scheduled: 'No reminders', 'Music memory': 'Nothing learned yet', Activity: 'Nothing recorded', Apps: 'Looking for your apps', Chat: 'Nothing kept', Map: '' } as Record<string, string>)[tab]}>{!query && tab === 'Activity' && <p>Switch on activity tracking in Settings, or tell him what you are doing.</p>}</Empty>}
    <div class="row" style="margin-top:36px"><Button kind="plain" icon="save" onClick={() => call('app.export').then(p => p && toast('Saved', p)).catch(complain)}>Export everything</Button><span class="grow" />
      {wipe && (rows.length > 0 || over && !!mind.value?.memories.length) && <Button kind="plain" danger onClick={() => ask({ title: `Erase ${wipe[1]}?`, text: 'This cannot be undone.', yes: 'Erase', done: () => call('app.wipe', { what: wipe[0] }).catch(complain) })}>Erase {wipe[1]}</Button>}
      <Button kind="plain" danger onClick={() => ask({ title: 'Erase everything he knows about you?', text: 'Your name, notes, reminders, activity and learned music. Conversations, calendar, mail and your music library stay.', yes: 'Erase everything', done: () => call('app.wipe', { what: 'all' }).then(() => toast('Memory erased')).catch(complain) })}>Erase all</Button></div>
  </div></div></div>
}

// A quiet picture of what belongs together. Drawn once per change, not animated for its own sake.
function Map() {
  const canvas = useRef<HTMLCanvasElement>(null), [near, point] = useState<string>(''), graph = memory.value.graph
  const spots = useRef<{ x: number; y: number; name: string; hub: string }[]>([])
  useEffect(() => {
    const c = canvas.current!, g = c.getContext('2d')!, w = c.clientWidth, h = c.clientHeight, d = devicePixelRatio
    c.width = w * d; c.height = h * d; g.scale(d, d); g.font = '13px Onest'; g.textBaseline = 'middle'
    const hubs = Object.entries(graph).filter(([, items]) => items.length); spots.current = []
    hubs.forEach(([name, items], k) => {
      const a = k / hubs.length * Math.PI * 2 - Math.PI / 2, one = hubs.length === 1, x = w / 2 + (one ? 0 : Math.cos(a) * w * .27), y = h / 2 + (one ? 0 : Math.sin(a) * h * .25)
      spots.current.push({ x, y, name, hub: name })
      items.slice(0, 14).forEach((item, j) => { const b = j * 2.4 + k, r = 42 + 60 * Math.sqrt((j + 1) / 14); spots.current.push({ x: x + Math.cos(b) * r, y: y + Math.sin(b) * r * .8, name: item, hub: name }) })
    })
    const chosen = spots.current.find(s => s.name === near)?.hub
    for (const s of spots.current) { const hub = spots.current.find(t => t.name === s.hub)!, on = !near || s.hub === chosen; g.strokeStyle = on && near ? '#58c0ff66' : '#ffffff1a'; g.beginPath(); g.moveTo(hub.x, hub.y); g.lineTo(s.x, s.y); g.stroke() }
    for (const s of spots.current) { const hub = s.name === s.hub, on = !near || s.hub === chosen; g.globalAlpha = on ? 1 : .3; g.fillStyle = hub ? '#58c0ff' : '#c9ced4'; g.beginPath(); g.arc(s.x, s.y, hub ? 4.5 : 2.5, 0, 7); g.fill(); if (hub || s.name === near) { g.fillStyle = '#eceef0'; g.textAlign = s.x > w * .8 ? 'right' : 'left'; g.fillText(s.name.slice(0, 60), s.x + (s.x > w * .8 ? -12 : 12), s.y) } }
  }, [graph, near])
  if (!Object.values(graph).some(v => v.length)) return <Empty title="Nothing to connect yet"><p>Notes, music and activity will gather here.</p></Empty>
  return <canvas ref={canvas} style="width:100%;height:min(520px,56vh);display:block" onPointerMove={e => { let best = 400, name = ''; for (const s of spots.current) { const d = (s.x - e.offsetX) ** 2 + (s.y - e.offsetY) ** 2; if (d < best) { best = d; name = s.name } } point(name) }} onPointerLeave={() => point('')} role="img" aria-label="Map of what Jarvis remembers" />
}
