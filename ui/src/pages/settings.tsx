import { ComponentChildren } from 'preact'
import { useEffect, useState } from 'preact/hooks'
import { meeting } from '../meet'
import { ACTIONS, chosen, held, written } from '../keys'
import { colour, THEMES } from '../themes'
import { call } from '../bridge'
import { size, when } from '../format'
import { Names, ScreenTab } from '../beside'
import { act, memory, prefs, set } from '../store'
import { ask, Button, complain, Group, Range, Segments, Switch, toast, IconButton } from '../ui'

const Set = ({ title, about, children }: { title: string; about?: string; children: ComponentChildren }) => <div class="item"><div class="grow"><div>{title}</div>{about && <div class="sub">{about}</div>}</div>{children}</div>
const Flag = ({ k, title, about, off }: { k: string; title: string; about?: string; off?: boolean }) => <Set title={title} about={about}><Switch label={title} on={!!prefs.value[k]} disabled={off} change={v => set(k, v)} /></Set>
const TABS = ['Voice', 'Listening', 'Screen', 'Personality', 'Appearance', 'Desktop', 'Performance', 'Privacy', 'Permissions', 'Shortcuts', 'Updates'] as const

export function Settings() {
  const [tab, open] = useState<typeof TABS[number]>('Voice'), p = prefs.value, [voices, hear] = useState<any>(null), [about, load] = useState<any>(null), [allowed, permit] = useState<any[]>([])
  const updates = () => call('updates.about').then(load).catch(complain)
  useEffect(() => { call('app.voices').then(hear).catch(complain); call('app.permissions').then(permit).catch(complain); updates() }, [])
  const file = () => call('app.setup_file').then(path => path && call('updates.install_file', { path })).catch(complain)
  return <div class="page"><div class="scroll"><div class="sheet"><div class="head enter"><div class="grow"><h1>Settings</h1><p>Changes apply at once.</p></div></div>
    <div class="pair enter" style="--i:1"><nav aria-label="Settings">{TABS.map(t => <button type="button" key={t} aria-current={t === tab} onClick={() => open(t)}>{t}</button>)}</nav><div class="list" key={tab}>
      {tab === 'Voice' && <><Set title="English" about={voices?.english ?? ''}><Button onClick={() => call('app.sample', { language: 'English' }).catch(complain)}>Listen</Button></Set>
        {voices?.russian.map((v: any) => <Set key={v.key} title={'Russian, ' + v.name} about={v.chosen ? 'In use' : ''}><Button onClick={() => call('app.voice', { key: v.key }).then(hear).catch(complain)}>{v.chosen ? 'Listen' : 'Use'}</Button></Set>)}
        <Set title="Loudness of his voice"><Range label="Voice loudness" min={20} max={100} value={p.voice_volume ?? 100} change={v => set('voice_volume', v)} style={{ width: '160px' }} /></Set>
        <Flag k="speak" title="Speak answers aloud" about="When off, he answers in writing only" /><Flag k="speak_typed" title="Also speak when I type a command" /></>}
      {tab === 'Listening' && <><Flag k="wake" title="Listen for his name" about="Checked on this PC, nothing is recorded" /><Names /><Flag k="overhear" title="Notice his name in the middle of a sentence" />
        <Set title="Keep listening after an answer" about="Without saying his name"><span class="mono" style="width:34px;text-align:right">{p.window} s</span><Range label="Seconds" max={30} value={p.window ?? 8} change={v => set('window', v)} style={{ width: '150px' }} /></Set>
        <Set title="Microphone" about="Follows Windows when set to automatic"><select class="field" style="width:240px" value={p.microphone ?? ''} onChange={e => set('microphone', e.currentTarget.value)}><option value="">Automatic</option>{(p.microphones ?? []).map((m: string) => <option key={m}>{m}</option>)}</select></Set>
        <Flag k="hotkey" title="Ctrl + Alt + J from any program" /></>}
      {tab === 'Screen' && <ScreenTab />}
      {tab === 'Personality' && <><Set title="What he calls you" about={memory.value.name || 'Not set'}><Button onClick={() => ask({ title: 'What should he call you?', yes: 'Save', fields: [{ key: 'name', label: 'Name', value: memory.value.name, max: 50 }], done: v => v.name.trim() && call('app.remember', { kind: 'name', body: v.name }).catch(complain) })}>Change</Button></Set>
        <Flag k="checkin" title="Ask what I am working on when he starts" /><Flag k="occasional" title="Offer help now and then" about="Never during games, calls or full-screen programs" /><Flag k="reminders" title="Suggest a break after a long session" />
        <Set title="Break after"><span class="mono" style="width:54px;text-align:right">{p.minutes} min</span><Range label="Minutes" min={15} max={240} step={5} value={p.minutes ?? 60} change={v => set('minutes', v)} style={{ width: '150px' }} /></Set>
        <Set title="Personal setup" about="Your activities, apps and playlists"><Button onClick={() => act('setup')}>Open</Button></Set></>}
      {tab === 'Appearance' && <><div class="v-themes" role="radiogroup" aria-label="Theme">{THEMES.map(t => { const c = (n: string, d: string) => t.colours[n] ?? d; return <button type="button" role="radio" key={t.id} aria-checked={(p.theme ?? 'void') === t.id} onClick={() => set('theme', t.id)}><span style={{ background: c('void', '#070809') }}><i style={{ background: c('graphite', '#111316') }} /><i style={{ background: c('ion', '#58c0ff') }} /><i style={{ background: c('bone', '#eceef0') }} /></span>{t.name}</button> })}</div>
        <Set title="Own accent colour" about="For the core, buttons and everything that is lit"><input type="color" class="v-colour" aria-label="Accent colour" value={p.accent || colour('ion')} onChange={e => set('accent', e.currentTarget.value)} />{p.accent && <Button kind="plain" onClick={() => set('accent', '')}>As in the theme</Button>}</Set>
        <Flag k="opening" title="Start with a little ceremony" about="The core builds itself when the window opens. Any key ends it" /><Flag k="dock" title="Put things to use on the right" about="What he makes for you moves to the side and stays until you close it" /><Flag k="motion" title="Motion" about="Page transitions and small movements. Windows' own setting is respected as well" /><Set title="Intelligence core" about="Light uses fewer lines and half the frames"><Segments label="Core" options={[['full', 'Full'], ['light', 'Light']]} value={p.core ?? 'full'} change={v => set('core', v)} /></Set></>}
      {tab === 'Performance' && <><Set title="Memory" about={({ fast: 'Models stay ready for 20 quiet minutes', balanced: 'Models rest on the SSD after 3 quiet minutes. Waking takes about 3 seconds and begins when you speak or type', light: 'Models rest after 40 seconds. Best while gaming' } as any)[p.memory ?? 'balanced']}><Segments label="Memory" options={[['fast', 'Fast'], ['balanced', 'Balanced'], ['light', 'Light']]} value={p.memory ?? 'balanced'} change={v => set('memory', v)} /></Set>
        <Flag k="startup" title="Start with Windows, quietly in the tray" /><Flag k="stay" title="Keep listening when the window is closed" /><Set title="Downloads at the same time"><Segments label="Downloads" options={[['1', '1'], ['2', '2'], ['4', '4']]} value={String(p.parallel ?? 2) as any} change={v => set('parallel', +v)} /></Set></>}
      {tab === 'Privacy' && <><Set title="Keep conversations"><select class="field" style="width:150px" value={String(p.keep ?? 0)} onChange={e => set('keep', +e.currentTarget.value)}><option value="0">Until deleted</option><option value="365">One year</option><option value="90">90 days</option><option value="30">30 days</option><option value="7">7 days</option></select></Set>
        <Flag k="savechat" title="Keep what is said aloud and on the command page" about="When off, those conversations are gone with the next start" />
        <Flag k="live" title="Show his work in the conversation" about="The window he uses and his mouse, while he does something for you. Nothing is stored" />
        <Flag k="diary" title="Note what I am doing" about="One sentence every few hours in Memory, Activity" off={p.look === false} />
        <Set title="Note it every"><Segments label="Hours between notes" options={[['1', '1 h'], ['2', '2 h'], ['3', '3 h'], ['6', '6 h']]} value={String(p.diary_hours ?? 2) as any} change={v => set('diary_hours', +v)} /></Set>
        <Flag k="learn" title="Learn my taste in music" about="From songs, likes and what you say you like" /><Flag k="awareness" title="Know which programs are open" about="Ten minutes in memory, never stored" /><Flag k="arrivals" title="Notice downloads and installations" about="Names and sizes in your Downloads folder, and Windows' list of programs" /><Flag k="care" title="Look after the PC" about="Say when a program crashed, a drive was plugged in or the disk is full" /><Flag k="flows" title="Automations" about="When off, nothing starts by itself. You find them under Tasks" /><Flag k="tracking" title="Remember which apps I use and for how long" /><Flag k="projects" title="Recognise which project I work on" about="Compares the title of the window in front with your file names, never keeps it" off={!p.tracking} />
        <Set title="Delete all conversations"><Button danger onClick={() => ask({ title: 'Delete all conversations?', text: 'They cannot be brought back.', yes: 'Delete all', done: () => call('chats.clear').then(() => toast('Conversations deleted')).catch(complain) })}>Delete</Button></Set>
        <p class="dim" style="font-size:13px;padding:14px 0">Speech, language and vision run on this PC. The internet is used for music, weather, downloads and searches. A search gets short words from your question, never your files, pictures or what is on your screen. Names of programs he does not know and of artists in your library are looked up once.</p></>}
      {tab === 'Permissions' && <><Set title="Files and folders" about="What he may find, read and work in"><Button onClick={() => { meeting.value = 'access' }}>Choose</Button></Set>{allowed.map(a => <Set key={a.id} title={a.name} about={a.about}><Segments label={a.name} options={a.choices} value={a.value} change={v => call('app.permit', { id: a.id, value: v }).then(permit).catch(complain)} /></Set>)}<p class="dim" style="font-size:13px;padding:14px 0">Always, whatever is chosen here: he asks before spending money, never types passwords or card numbers, and deleted files go to the Recycle Bin.</p></>}
      {tab === 'Shortcuts' && <Keys />}
      {tab === 'Desktop' && <Desktop />}
      {tab === 'Updates' && about && <><Set title={'Jarvis ' + about.version} about={about.packaged ? 'Installed copy' : 'Developer copy, run from its source folder'}><Button onClick={file}>Install from a file</Button></Set>
        <Set title="Update address" about={about.source || 'None. There is no release server yet, enter one if you publish your own'}><Button kind="plain" onClick={() => ask({ title: 'Update address', text: 'A page that answers with version, url and sha256.', yes: 'Save', fields: [{ key: 'address', label: 'Address', value: about.source, placeholder: 'https://' }], done: v => call('updates.source', { address: v.address }).then(updates).catch(complain) })}>Change</Button>{about.source && <Button onClick={() => call('updates.check').then(r => toast(r.state === 'new' ? 'Version ' + r.version + ' is available' : 'This is the latest version', r.notes)).catch(complain)}>Check</Button>}</Set>
        <Set title="Backups" about="Memory, conversations, music library, settings and program files. The last five are kept"><Button onClick={() => call('updates.back_up').then(() => { toast('Backup made'); updates() }).catch(complain)}>Back up now</Button></Set>
        {about.backups.map((b: any) => <Set key={b.name} title={b.why} about={`${when(b.at)} · version ${b.version} · ${size(b.size)}`}><Button kind="plain" onClick={() => ask({ title: 'Go back to this backup?', text: 'Jarvis closes and starts again with the memory, conversations and library from then. Today’s state is saved first.', yes: 'Go back', done: () => call('app.restore', { name: b.name }).catch(complain) })}>Restore</Button></Set>)}
        <Group title="What is new" />{about.notes.map((n: any) => <div key={n.version} style="padding:4px 0 14px"><h3>{n.version}, {n.title}</h3><ul style="margin:6px 0 0;padding-left:18px;color:var(--silver)">{n.items.map((i: string) => <li key={i}>{i}</li>)}</ul></div>)}
        <Button kind="plain" onClick={() => call('app.launcher').catch(complain)}>Open the launcher</Button></>}
    </div></div></div></div></div>
}

/** One line for each action. A click waits for the next keys that are pressed. */
function Keys() {
  const [wait, listen] = useState(''), mine = chosen.value
  const keep = (id: string, keys: string) => { const all = { ...mine, [id]: keys }, twice = ACTIONS.find(a => a.id !== id && keys && mine[a.id] === keys); if (twice) return toast('These keys are taken', `They are for “${twice.name}”.`, true); set('keys', JSON.stringify(Object.fromEntries(ACTIONS.filter(a => all[a.id] !== a.keys).map(a => [a.id, all[a.id]])))) }
  useEffect(() => {
    if (!wait) return
    const take = (e: KeyboardEvent) => { e.preventDefault(); e.stopPropagation(); if (e.key === 'Escape') return listen(''); if (e.key === 'Backspace') { keep(wait, ''); return listen('') } const keys = held(e); if (!keys) return; const every = ACTIONS.find(a => a.id === wait)!.everywhere; if (!/Ctrl|Alt|Win/.test(keys) && (every || !/^(Shift\+)?F\d+$/.test(keys))) return toast('Add Ctrl or Alt', 'Otherwise it would go off while you write.', true); keep(wait, keys); listen('') }
    addEventListener('keydown', take, true); return () => removeEventListener('keydown', take, true)
  }, [wait, mine])
  const Row = ({ a }: { a: typeof ACTIONS[number] }) => <Set title={a.name}><button type="button" class={'v-key' + (wait === a.id ? ' on' : '')} onClick={() => listen(wait === a.id ? '' : a.id)}>{wait === a.id ? 'Press the keys' : mine[a.id] ? <kbd>{written(mine[a.id])}</kbd> : 'None'}</button>{mine[a.id] !== a.keys && <IconButton icon="again" label={`Back to ${written(a.keys)}`} onClick={() => keep(a.id, a.keys)} />}</Set>
  return <><Group title="In this window" />{ACTIONS.filter(a => !a.everywhere).map(a => <Row key={a.id} a={a} />)}<Set title="Go to a page"><kbd>Ctrl 1 – 9</kbd></Set><Group title="From any program" />{ACTIONS.filter(a => a.everywhere).map(a => <Row key={a.id} a={a} />)}
    <p class="dim" style="font-size:13px;padding:14px 0">Backspace takes a shortcut away, Escape leaves it as it was.{!prefs.value.hotkey && ' Talking from any program has to be switched on under Listening.'}</p></>
}
const PARTS: [string, string][] = [['clock', 'Time'], ['next', 'Next appointment'], ['task', 'Running tasks'], ['music', 'Music'], ['pc', 'PC load'], ['words', 'Words while speaking']]
/** What he shows outside his window, and on which screen. */
function Desktop() {
  const p = prefs.value, [screens, know] = useState<any[]>([]), on = (p.hud_parts ?? '').split(',').filter(Boolean), look = (to?: number) => call('app.displays', to === undefined ? {} : { to }).then(know).catch(complain)
  useEffect(() => { look() }, [])
  return <><Set title="Floating orb" about="Click to talk, double click to open him, pull it where you like"><Segments label="Floating orb" options={[['never', 'Off'], ['closed', 'When closed'], ['always', 'Always']]} value={p.orb ?? 'closed'} change={v => set('orb', v)} /></Set>
    <Flag k="hud" title="Panel on the desktop" about="Clear, and clicks go through it. It hides while a game or a film fills the screen" />{p.hud && <div class="chips" style="padding:4px 0 16px">{PARTS.map(([k, n]) => <button type="button" key={k} aria-pressed={on.includes(k)} onClick={() => set('hud_parts', (on.includes(k) ? on.filter((x: string) => x !== k) : [...on, k]).join())}>{n}</button>)}</div>}
    <Flag k="live_words" title="Show my words while I speak" about="He reads them as they come. The sentence itself is still heard once more at its end" />
    <Set title="Small window" about="A narrow strip above other programs"><Button onClick={() => call('app.compact', { on: true }).catch(complain)}>Make it small</Button></Set>
    <Group title="Screens" />{screens.map(s => <Set key={s.number} title={`${s.name}${s.main ? ', main screen' : ''}`} about={`${s.wide} × ${s.tall}`}>{screens.length > 1 && p.hud && <Button kind="plain" onClick={() => set('hud_screen', s.number)}>{p.hud_screen === s.number ? 'The panel is here' : 'Put the panel here'}</Button>}{s.here ? <span class="dim">He is here</span> : <Button onClick={() => look(s.number)}>Move him here</Button>}</Set>)}</>
}
