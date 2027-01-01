import { effect } from '@preact/signals'
import { render } from 'preact'
import { useEffect, useState } from 'preact/hooks'
import { call, connect, on } from './bridge'
import { Core } from './core'
import css from './style.css'
import { act, copy, go, install, live, loadHeads, loadTalk, loadParts, loadPrefs, memory, page, palette, prefs, quiet, set, show, talk, wide } from './store'
import { asked, complain, Dialogs, Guard, Icon, IconButton, Over, toast, Toasts } from './ui'
import { WindowBar } from './window'
import { Home } from './pages/home'
import { Chat } from './pages/chat'
import { Memory } from './pages/memory'
import { Tasks } from './pages/tasks'
import { Calendar, Editor, loadNext } from './pages/calendar'
import { loadPost, Mail, post } from './pages/mail'
import { Connect, Importer, Music, Player, Queue } from './pages/music'
import { Models } from './pages/models'
import { System } from './pages/system'
import { Settings } from './pages/settings'
import { Meet, meeting } from './meet'
import { setup, Welcome } from './pages/setup'
import { signal } from '@preact/signals'
import { Compact, compact } from './compact'
import { Dock, dock, shut, taken } from './dock'
import { chosen, pressed, written } from './keys'
import { Opening, opening, wanted } from './opening'
import { Space } from './pages/space'
import { wear } from './themes'

const PAGES: [string, string, string, () => any][] = [['home', 'Command', 'home', Home], ['chat', 'Conversations', 'chat', Chat], ['calendar', 'Calendar', 'calendar', Calendar], ['mail', 'Mail', 'post', Mail], ['memory', 'Memory', 'memory', Memory], ['tasks', 'Tasks', 'check', Tasks], ['studio', 'Mindspace', 'star', Space], ['music', 'Music', 'music', Music], ['models', 'Models', 'bolt', Models], ['system', 'System', 'system', System], ['settings', 'Settings', 'settings', Settings]]
const paths = signal<any>(null)
on('paths', p => { paths.value = p?.paths?.length ? p : null })

function Palette() {
  const [query, find] = useState(''), [at, move] = useState(0)
  if (!palette.value) return null
  const close = () => { palette.value = false; find(''); move(0) }
  const all: [string, string, () => void, string?][] = [...PAGES.map(([k, n, i], x) => [n, i, () => go(k), x < 9 ? 'Ctrl ' + (x + 1) : undefined] as any), ['New conversation', 'plus', () => show(null), written(chosen.value.new)], [live.value.wake === 'off' ? 'Switch microphone on' : 'Switch microphone off', 'mic', () => act('mute'), written(chosen.value.mic)],
    ['Talk to Jarvis', 'speak', () => act('record')], ['Small window', 'min', () => call('app.compact', { on: true }).catch(complain), written(chosen.value.compact)], ['Desktop panel', 'panel', () => set('hud', !prefs.value.hud), written(chosen.value.hud)], ['New mood', 'bolt', () => act('reset')], ['Verify and repair', 'check', () => call('app.launcher')]]
  const q = query.trim().toLowerCase(), found = all.filter(a => a[0].toLowerCase().includes(q)), rows = q ? [...found, [`Ask Jarvis “${query.trim()}”`, 'send', () => { go('home'); call('app.submit', { text: query.trim() }).then(r => { if (r?.chat) loadTalk(r.chat) }).catch(complain) }] as any] : found, i = Math.min(at, rows.length - 1)
  const run = (row: any) => { close(); row[2]() }
  return <Over close={close} class="palette" label="Search"><input value={query} placeholder="Go to, or ask Jarvis" aria-label="Search" onInput={e => { find(e.currentTarget.value); move(0) }} onKeyDown={e => { if (e.key === 'ArrowDown') { e.preventDefault(); move((i + 1) % rows.length) } if (e.key === 'ArrowUp') { e.preventDefault(); move((i - 1 + rows.length) % rows.length) } if (e.key === 'Enter') run(rows[i]) }} />
    <div class="opts" role="listbox">{rows.map((r: any, k: number) => <button type="button" role="option" aria-selected={k === i} key={r[0]} onMouseMove={() => move(k)} onClick={() => run(r)}><Icon name={r[1]} />{r[0]}{r[3] && <kbd>{r[3]}</kbd>}</button>)}</div></Over>
}
const Found = () => { const p = paths.value; return p && <div class="drawer" style="width:440px"><div class="row" style="margin-bottom:6px"><h2 class="grow">{p.exact ? 'Found' : 'Closest names'}</h2><IconButton icon="x" label="Close" onClick={() => paths.value = null} /></div><p class="dim" style="font-size:13px;margin-bottom:12px">{p.copied ? 'The path is on the clipboard.' : 'Choose one to copy its path, or say “copy the second one”.'}{p.partial ? ' Not every folder could be searched.' : ''}</p>{p.paths.map((path: string, i: number) => <button type="button" class="song" key={path} onClick={() => copy(path, 'Path copied')}><span class="mono dim" style="width:16px">{i + 1}</span><span class="grow" style="overflow-wrap:anywhere">{path}</span></button>)}</div> }

/** Ctrl B: everything beside the content away, or back again. */
function panels() {
  const p = prefs.value, open = p.rail !== false || (page.value === 'chat' && p.chatlist !== false)
  set('rail', !open)
  if (page.value === 'chat') set('chatlist', !open)
}
let core: Core
function place() {
  const w = innerWidth - taken(), h = innerHeight, rail = wide.value ? 204 : 64, welcome = !!setup.value, asking = !welcome && meeting.value, home = page.value === 'home' && !welcome, track = !!live.value.track, talking = home && talk.value.messages.length > 0
  const x = welcome ? w * .235 : home ? rail + (w - rail) / 2 : rail > 100 ? 36 : 32, y = welcome ? h * .47 : talking ? Math.max(92, h * .135) : home ? h * (track ? .355 : .385) : 46, size = welcome ? Math.min(w * .19, h * .27) : talking ? Math.min(74, h * .085) : home ? Math.min((w - rail) * .235, h * (track ? .2 : .235)) : 15
  core.place = compact.value ? { x: 46, y: 50, size: 25 } : opening.value ? { x: innerWidth / 2, y: h * .42, size: Math.min(innerWidth * .2, h * .27) } : asking ? { x: 74, y: 78, size: 26 } : { x, y, size }
  document.body.style.setProperty('--cx', x + 'px'); document.body.style.setProperty('--cy', y + 'px')
  document.getElementById('backdrop')!.style.opacity = home || welcome || opening.value ? '1' : '.55'
  requestAnimationFrame(() => {
    const orb = document.querySelector<HTMLElement>('[data-orb]'), now = document.querySelector<HTMLElement>('[data-now]')
    if (orb) Object.assign(orb.style, { left: x - rail - size + 'px', top: y - size + 'px', width: size * 2 + 'px', height: size * 2 + 'px' })
    if (now) now.style.top = y + size * 1.28 + 'px'
  })
}
function App() {
  const s = live.value, Page = PAGES.find(p => p[0] === page.value)![3], busy = install.value?.busy
  useEffect(() => {
    const keys = (e: KeyboardEvent) => {
      if (setup.value || meeting.value) return
      if (e.key === 'Escape' && !asked() && !palette.value) { if (paths.value) paths.value = null; else if (page.value === 'home' && dock.value) shut(); else go('home') }
      const n = e.ctrlKey && !e.altKey && !e.shiftKey ? '123456789'.indexOf(e.key) : -1, what = pressed(e)
      if (n >= 0 && !what) { e.preventDefault(); go(PAGES[n][0]) }
      const does: Record<string, () => void> = { palette: () => { palette.value = !palette.value }, new: () => show(null), mic: () => act('mute'), panels, side: shut, settings: () => go('settings') }
      if (what && does[what]) { e.preventDefault(); does[what]() }
    }
    addEventListener('keydown', keys); return () => removeEventListener('keydown', keys)
  }, [])
  if (setup.value) return <><WindowBar /><Welcome /><Toasts /></>
  if (meeting.value) return <><WindowBar /><Meet only={meeting.value === 'access'} onDone={kept => { const only = meeting.value === 'access'; meeting.value = false; if (kept) only ? toast('Very well', 'I am getting to know the folders now. You can change this under Settings, Permissions.') : toast('I will remember that', 'You find it under Memory and in the calendar.') }} /><Toasts /></>
  if (compact.value) return <><Compact /><Toasts /></>
  const side = taken()
  return <div style={{ '--side': side + 'px' } as any} class={`shell ${side ? 'sided' : ''} ${side && innerWidth - side < 1180 ? 'tight' : ''} ${wide.value ? '' : 'slim'} ${s.track ? 'playing' : ''} ${quiet.value ? 'calm' : ''}`}><WindowBar />
    <div class="rail"><div class="brand"><span class="grow">Jarvis</span>{wide.value && <IconButton icon="panel" label="Close the side panel (Ctrl B)" onClick={() => set('rail', false)} />}</div>
      {!wide.value && prefs.value.rail === false && <button type="button" class="nav" title="Open the side panel (Ctrl B)" aria-label="Open the side panel" onClick={() => set('rail', true)}><Icon name="panel" /></button>}
      {PAGES.slice(0, -1).map(([k, n, i]) => <button type="button" class="nav" key={k} title={n} aria-current={page.value === k ? 'page' : undefined} onClick={() => go(k)}><Icon name={i} /><span class="word">{n}</span>{k === 'mail' && !!post.value?.unread && <span class="count mono ion">{post.value.unread}</span>}{k === 'models' && busy && <span class="count mono ion">{Math.floor(100 * install.value!.progress)}%</span>}</button>)}
      <div class="foot"><button type="button" class={'mic ' + s.wake} title={s.wake === 'off' ? 'Listen for Jarvis' : 'Stop listening'} onClick={() => act('mute')}><i /><span class="word">{{ on: 'Microphone on', starting: 'Starting', off: 'Microphone off' }[s.wake]}</span></button>
        <button type="button" class="nav" title="Settings" aria-current={page.value === 'settings' ? 'page' : undefined} onClick={() => go('settings')}><Icon name="settings" /><span class="word">Settings</span></button></div></div>
    <main style="position:relative;min-width:0" key={page.value}><Guard name={page.value}><Page /></Guard></main>
    <Guard name="side" key={dock.value?.at}><Dock /></Guard><div style="position:absolute;left:var(--rail);right:var(--side);bottom:0;top:0;pointer-events:none"><div style="display:contents"><div style="pointer-events:auto"><Player /></div><div style="pointer-events:auto"><Queue /><Found /></div></div></div>
    <Importer /><Connect /><Editor /><Dialogs /><Palette /><Toasts />{opening.value && <Opening />}</div>
}

connect(() => {
  const style = document.createElement('style'); style.textContent = css; document.head.append(style)
  document.body.innerHTML = '<div id="backdrop"></div><canvas id="core"></canvas><div id="root"></div><div class="reveal"></div>'
  core = new Core(document.querySelector('canvas')!)
  ;(window as any).__core = core
  effect(place)
  effect(() => { const s = live.value; core.phase = s.phase; core.progress = s.progress; core.suspended = !!s.suspended; if (s.bands?.length) core.bands.set(s.bands); else core.bands.fill(0) })
  effect(() => core.setLight(prefs.value.core === 'light'))
  effect(() => wear(prefs.value.theme ?? 'void', prefs.value.accent ?? '', core))
  addEventListener('resize', place)
  document.addEventListener('contextmenu', e => { if (!(e.target as HTMLElement).closest('.text,.md,input,textarea')) e.preventDefault() })
  render(<App />, document.getElementById('root')!)
  loadPrefs().then(() => { if (wanted(prefs.value.opening !== false) && !setup.value && !meeting.value) opening.value = true }); loadParts(); loadHeads(); loadNext(); loadPost(); act('ready')
  void memory
})
