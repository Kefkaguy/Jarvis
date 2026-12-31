// The launcher: first installation, and afterwards the place to start, repair, update and go back.
import { effect, signal } from '@preact/signals'
import { render } from 'preact'
import { useEffect, useState } from 'preact/hooks'
import { call, connect, on, Problem } from './bridge'
import { Core, Phase } from './core'
import css from './style.css'
import { gib, plural, size, span, when } from './format'
import { install, loadParts, overview, Part } from './store'
import { Meet } from './meet'
import { PartRow } from './pages/models'
import { ask, Button, complain, Dialogs, Group, Icon, Line, Segments, toast, Toasts, Trouble } from './ui'
import { WindowBar } from './window'

const STEPS = ['Awakening', 'You', 'This PC', 'Intelligence', 'Components', 'Installation', 'Diagnostics', 'Ready']
const step = signal(0), manage = signal(false), pc = signal<any>(null), profile = signal('balanced'), advice = signal<Record<string, any>>({}), own = signal<any>(null)
const skip = signal<string[] | null>(null), plan = signal<any>(null), phase = signal<Phase>('loading'), checks = signal<Record<string, any>>({}), trouble = signal<Problem | null>(null), leaving = signal(false)
on('diagnose', r => { checks.value = { ...checks.value, [r.id]: r } })

async function advise(p: string) {
  if (!advice.value[p]) await call('models.advise', { profile: p }).then(a => { advice.value = { ...advice.value, [p]: a } }).catch(x => { trouble.value = x })
}
async function detect() {
  trouble.value = null; phase.value = 'thinking'
  try { pc.value = await call('models.detect') } catch (p) { trouble.value = p as Problem }
  phase.value = trouble.value ? 'error' : 'idle'
  advise('balanced').then(() => Promise.all([advise('performance'), advise('maximum')]))
}
/** The standard parts are all switched on. Only what this graphics card has no room for starts switched off. */
const unwanted = () => skip.value ?? (overview.value?.parts ?? []).filter(p => !p.required && !p.installed && !p.fits).map(p => p.id)
function prepare() {
  plan.value = null; trouble.value = null
  const o = own.value
  call('models.plan', { profile: profile.value, skip: unwanted(), ...(o ? { repo: o.repo, quant: o.quant } : {}) }).then(p => { plan.value = p }).catch(p => { trouble.value = p })
}
async function begin() {
  try {
    await call('models.choose', { profile: profile.value, finished: false })
    await call('models.install', { parts: plan.value.parts })
    step.value = 5; loadParts()
  } catch (p) { trouble.value = p as Problem }
}
async function examine() {
  checks.value = {}; phase.value = 'working'
  try {
    const good = await call<boolean>('models.diagnose')
    phase.value = good ? 'idle' : 'error'
    if (good) await call('models.choose', { finished: true })
    return good
  } catch (p) { complain(p as Problem); phase.value = 'error'; return false }
}
function launch() {
  leaving.value = true; phase.value = 'acting'
  call('app.launch').catch(p => { complain(p); leaving.value = false; phase.value = 'error' })
}

const CHECK: Record<string, string> = { ok: 'var(--ion)', warn: 'var(--amber)', fail: 'var(--coral)' }
function Machine() {
  const p = pc.value
  if (trouble.value) return <Trouble problem={trouble.value} retry={detect} />
  if (!p) return <div class="row soft"><i class="spin" />Reading the hardware</div>
  const card = p.graphics[0]
  return <><div style="display:flex;gap:52px;margin-bottom:26px;flex-wrap:wrap">{card && <div class="enter"><div class="bignum">{gib(card.vram)}<small>GB</small></div><div class="soft">Video memory</div></div>}<div class="enter" style="--i:2"><div class="bignum" style={card ? 'color:var(--silver)' : ''}>{gib(p.memory.total)}<small>GB</small></div><div class="soft">Memory</div></div></div>
    <div class="list">{[['Graphics', card?.name ?? 'No separate card', p.checks[3]], ['Processor', p.cpu.name.replace(/\(R\)|\(TM\)/g, ''), p.checks[1]], ['Storage', `${size(p.disk.free)} free on ${p.disk.drive}`, p.checks[4]], ['Microphone', p.microphones[0] ?? 'None connected', p.checks[5]], ['Acceleration', p.backends.filter((b: any) => b.on).map((b: any) => b.name).join(', '), null], ['Already here', p.runtimes.join(', ') || 'No other AI programs', null]].map((r: any, i) => <div class="item enter" style={{ '--i': i + 3, minHeight: '42px', padding: '7px 0' } as any} key={r[0]}><i style={{ width: '7px', height: '7px', borderRadius: '50%', background: r[2] ? CHECK[r[2].state] : 'var(--steel)' }} /><span class="dim" style="width:104px">{r[0]}</span><span class="grow cut" title={r[1]}>{r[1]}</span></div>)}</div>
    {p.checks.filter((c: any) => c.state !== 'ok').map((c: any) => <div class={'note ' + (c.state === 'fail' ? 'bad' : '')} style="margin-top:12px" key={c.id}><span><b>{c.name}.</b> {c.detail}</span></div>)}</>
}
function Profiles() {
  const list = advice.value, names = list.balanced?.profiles ?? { performance: { name: 'Performance', about: 'Quickest answers, least memory' }, balanced: { name: 'Balanced', about: 'The best mix of wit, speed and memory' }, maximum: { name: 'Maximum intelligence', about: 'The strongest model this PC can hold' } }
  const now = own.value ? null : list[profile.value]?.pick, [free, open] = useState(!!own.value), [repo, write] = useState(own.value?.repo ?? ''), [found, fill] = useState<any>(null), [busy, wait] = useState(false)
  const look = () => { wait(true); call('models.files', { repo }).then(f => { fill(f); const best = [...f.rows].reverse().find((r: any) => r.fit === 'card') ?? f.rows[0]; own.value = { repo: f.repo, quant: best.quant } }).catch(complain).finally(() => wait(false)) }
  return <div role="radiogroup" aria-label="Profile">{Object.entries<any>(names).map(([k, p]) => { const pick = list[k]?.pick, on = !free && k === profile.value; return <button type="button" role="radio" aria-checked={on} class="profile" key={k} onClick={() => { open(false); own.value = null; profile.value = k; advise(k) }}><div class="row"><i /><h3 class="grow">{p.name}{k === 'balanced' && <span class="tag ion" style="margin-left:10px">Recommended</span>}</h3><span class="mono dim">{pick ? `${pick.name}  ${size(pick.size)}` : trouble.value ? '' : '…'}</span></div><p>{p.about}</p>{on && now && <ul class="why enter" style="padding-left:26px">{list[k].why.map((w: string) => <li key={w}>{w}</li>)}</ul>}</button> })}
    <button type="button" role="radio" aria-checked={free} class="profile" onClick={() => open(true)}><div class="row"><i /><h3>Custom</h3></div><p>Any GGUF model from Hugging Face, in the size you choose</p></button>
    {free && <div class="enter" style="padding:14px 0 0 26px"><div class="row"><input class="field" value={repo} placeholder="unsloth/Qwen3.5-9B-GGUF" aria-label="Model page" onInput={e => write(e.currentTarget.value)} onKeyDown={e => e.key === 'Enter' && (e.preventDefault(), look())} /><Button busy={busy} disabled={!repo.trim()} onClick={look}>Look up</Button></div>
      {found && <><label class="row soft" style="margin-top:12px">Size<select class="field" value={own.value?.quant} onChange={e => { own.value = { repo: found.repo, quant: e.currentTarget.value } }}>{found.rows.map((r: any) => <option key={r.quant} value={r.quant} disabled={r.fit === 'no'}>{r.quant}, {size(r.size)}{r.fit === 'split' ? ', slower here' : r.fit === 'no' ? ', too big' : ''}</option>)}</select></label>{!found.facts.supported && <div class="note" style="margin-top:12px">The engine does not know this kind of model yet, so it would not start.</div>}</>}</div>}
    {trouble.value && <div style="margin-top:14px"><Trouble problem={trouble.value} retry={() => { trouble.value = null; advise(profile.value) }} /></div>}</div>
}
function Choose() {
  const o = overview.value, p = plan.value
  useEffect(() => { loadParts().then(prepare) }, [])
  if (trouble.value) return <Trouble problem={trouble.value} retry={prepare} />
  if (!o || !p) return <div class="row soft"><i class="spin" />Comparing with what is already here</div>
  const optional = o.parts.filter(x => !x.required && x.category !== 'Added models'), needed = o.parts.filter(x => x.required && x.id !== 'primary')
  return <><div class="facts" style="margin:0 0 24px"><div><b>{size(p.download)}</b><span>To download</span></div><div><b>{size(p.disk.free)}</b><span>Free on {p.disk.drive}</span></div><div><b>{p.parts.length - p.missing.length} of {p.parts.length}</b><span>Already here</span></div></div>
    <div class="list"><div class="item" style="min-height:48px"><div class="grow">{p.model ? p.model.repo.split('/')[1].replace(/-GGUF$/i, '') : 'Qwen3.5 9B'}<div class="sub">Primary intelligence, {p.model?.quant ?? 'Q4_K_M'}</div></div><Icon name="check" /></div>
      <div class="item" style="min-height:48px"><div class="grow">{plural(needed.length, 'core component')}<div class="sub">{needed.map(x => x.name).join(', ')}</div></div></div>
      {optional.map(x => <div class="item" style="min-height:48px" key={x.id}><div class="grow">{x.name}<div class="sub">{x.purpose}{x.personal ? '. For personal use only' : ''}{!x.fits && !x.installed ? '. Needs a graphics card with more memory' : ''}</div></div><span class="mono dim">{x.installed ? 'Here' : size(x.size)}</span><button type="button" role="switch" class="switch" aria-label={x.name} aria-checked={!unwanted().includes(x.id)} disabled={x.installed} onClick={() => { const off = unwanted(); skip.value = off.includes(x.id) ? off.filter(i => i !== x.id) : [...off, x.id]; prepare() }} /></div>)}</div>
    <div class="row" style="margin-top:14px"><span class="soft">Downloads at the same time</span><Segments label="Downloads" options={[['1', '1'], ['2', '2'], ['4', '4']]} value={String(o.options.parallel) as any} change={v => call('models.choose', { parallel: +v }).then(loadParts).catch(complain)} /></div></>
}
function Installing() {
  const i = install.value, o = overview.value
  useEffect(() => { if (!o) loadParts() }, [])
  if (!i || !o) return <div class="row soft"><i class="spin" />Starting</div>
  const rows = i.jobs.map(j => o.parts.find(p => p.id === j.id)).filter(Boolean) as Part[], order = { failed: 0, downloading: 1, verifying: 1, extracting: 1, configuring: 1, testing: 1, paused: 2, queued: 3, pending: 4, installed: 5 } as Record<string, number>
  rows.sort((a, b) => order[i.jobs.find(j => j.id === a.id)!.state] - order[i.jobs.find(j => j.id === b.id)!.state])
  return <><div class="row" style="align-items:flex-end;margin-bottom:16px"><div class="bignum">{Math.floor(i.progress * 100)}<small>%</small></div><span class="grow" /><div style="text-align:right" class="soft"><div class="mono">{size(i.done)} of {size(i.size)}</div><div class="mono dim">{i.speed > 0 ? `${size(i.speed)}/s` : i.paused ? 'Paused' : ''}{i.left ? `  ·  ${span(i.left)} left` : ''}</div><div class="dim" style="font-size:13px">{i.finished} of {i.count} components</div></div></div>
    <Line value={i.progress} ion /><div style="margin-top:18px;max-height:38vh;overflow:auto;padding-right:8px">{rows.map(p => <PartRow key={p.id} part={p} setup />)}</div></>
}
const NAMES: [string, string][] = [['engine', 'Inference engine'], ['memory', 'Memory'], ['voice', 'Voice'], ['hearing', 'Hearing'], ['wake', 'Wake word']]
const Checks = () => <div class="list">{NAMES.map(([k, n]) => { const c = checks.value[k]; return <div class="item" style="min-height:50px" key={k}><span style="width:18px;display:grid;place-items:center" class={c?.state === 'failed' ? 'bad' : 'ion'}>{!c ? <i style="width:6px;height:6px;border-radius:50%;background:var(--steel)" /> : c.state === 'testing' ? <i class="spin" /> : <span style="width:16px;display:block"><Icon name={c.state === 'failed' ? 'warn' : 'check'} /></span>}</span><div class="grow">{n}{c?.detail && <div class="sub">{c.detail}</div>}</div><span class="mono dim">{c?.seconds != null ? c.seconds + ' s' : ''}</span></div> })}</div>

function First() {
  const i = install.value, s = step.value, blocked = pc.value?.checks.some((c: any) => c.state === 'fail')
  useEffect(() => {
    if (s === 0) { const t = setTimeout(() => { step.value = 1; detect() }, 2600); return () => clearTimeout(t) }
    if (s === 6) examine().then(good => { if (good) setTimeout(() => { step.value = 7 }, 900) })
  }, [s])
  useEffect(() => { if (s === 5 && i && i.count && !i.busy && !i.failed.length && !i.paused && i.finished === i.count) { const t = setTimeout(() => { step.value = 6 }, 700); return () => clearTimeout(t) } }, [i, s])
  useEffect(() => { if (s === 5 && plan.value && !plan.value.missing.length && !(i?.count)) step.value = 6 }, [s])
  const head = [['', ''], ['', ''], ['Let me see where I will live.', 'Measured on this PC just now. Nothing leaves it.'], ['How shall I think?', 'I compared the current models with this PC. You can change your mind later.'], ['What I need', 'Everything runs here, on your own hardware.'], i?.failed.length ? ['Something went wrong', 'Finished parts are safe. Retry the ones that failed.'] : i?.paused ? ['Paused', 'Continue whenever you like, nothing is lost.'] : ['Building me', 'You can keep using the PC. If you close this window, it continues where it stopped.'], phase.value === 'error' ? ['Not quite there', 'One part does not work yet.'] : ['A last look', 'Every part has to prove that it works.'], ['All systems ready.', 'It is a pleasure to meet you.']][s]
  if (s === 0) return <div style="position:absolute;inset:0;display:grid;place-items:end center;padding-bottom:17vh"><div style="text-align:center"><h1 class="enter" style="--i:14;font-size:40px">Hello. I am Jarvis.</h1><p class="enter" style="--i:26;margin-top:10px">Give me a moment to look around.</p></div></div>
  if (s === 1) return <Meet first onDone={() => { step.value = 2 }} />
  return <div class="stage"><div class="left"><div class="trail">{STEPS.slice(1).map((t, k) => <div key={t} class={k + 1 < s ? 'past' : k + 1 === s ? 'now' : ''}><i />{t}</div>)}</div></div>
    <div class="right" key={s}><h1 class="enter">{head[0]}</h1><p class="enter" style="--i:1">{head[1]}</p><div class="body enter" style="--i:2">{s === 2 ? <Machine /> : s === 3 ? <Profiles /> : s === 4 ? <Choose /> : s === 5 ? <Installing /> : s === 6 ? <Checks /> : null}</div>
      <div class="acts enter" style="--i:3">
        {(s === 3 || s === 4) && <Button kind="plain" big onClick={() => { trouble.value = null; step.value = s - 1 }}>Back</Button>}
        {s === 2 && <Button kind="main" big disabled={!pc.value || blocked} onClick={() => { step.value = 3 }}>Continue</Button>}{s === 2 && blocked && <Button kind="plain" onClick={detect}>Check again</Button>}
        {s === 3 && <Button kind="main" big disabled={!own.value && !advice.value[profile.value]?.pick} onClick={() => { step.value = 4 }}>Continue</Button>}
        {s === 4 && <Button kind="main" big disabled={!plan.value} onClick={begin}>{plan.value?.missing.length ? 'Install' : 'Check everything'}</Button>}
        {s === 5 && (i?.failed.length ? <Button kind="main" big icon="again" onClick={() => call('models.resume').catch(complain)}>Retry</Button> : i?.paused ? <Button kind="main" big icon="play" onClick={() => call('models.resume').catch(complain)}>Continue</Button> : <Button big icon="pause" onClick={() => call('models.pause').catch(complain)}>Pause</Button>)}
        {s === 6 && phase.value === 'error' && <><Button kind="main" big onClick={() => call('models.repair').then(r => { if (r.broken.length) step.value = 5; else examine().then(g => { if (g) step.value = 7 }) }).catch(complain)}>Repair</Button><Button kind="plain" big onClick={launch}>Start anyway</Button></>}
        {s === 7 && <Button kind="main" big busy={leaving.value} onClick={launch}>Launch Jarvis</Button>}
        {(s === 5 || s === 6) && <Button kind="plain" onClick={() => call('app.show_log').catch(complain)}>Open the log</Button>}</div></div></div>
}

const TABS: [string, string][] = [['start', 'Start'], ['parts', 'Components'], ['profile', 'Profile'], ['updates', 'Updates and backups'], ['check', 'Diagnostics']]
function Manage() {
  const [tab, open] = useState('start'), o = overview.value, i = install.value, [about, fill] = useState<any>(null), [repair, checking] = useState<any>(null), [log, read] = useState('')
  const updates = () => call('updates.about').then(fill).catch(complain)
  useEffect(() => { loadParts(); updates(); phase.value = 'idle'; return on('repair', checking) }, [])
  useEffect(() => { if (tab === 'check') call('models.log').then(read).catch(complain); if (tab === 'profile') { detect(); loadParts() } }, [tab])
  const verify = () => { checking({ progress: 0 }); phase.value = 'working'; call('models.repair').then(r => { toast(r.broken.length ? `Repairing ${plural(r.broken.length, 'component')}` : 'Everything is intact', `${r.checked} components read in full`); loadParts() }).catch(complain).finally(() => { checking(null); phase.value = 'idle' }) }
  const missing = o?.parts.filter(p => p.required && !p.installed) ?? []
  return <div class="stage" style="grid-template-columns:minmax(0,40%) minmax(0,1fr)"><div class="left"><div style="position:absolute;left:48px;bottom:44px;z-index:3"><nav class="pair" style="display:block;width:190px" aria-label="Launcher"><nav>{TABS.map(([k, n]) => <button type="button" key={k} aria-current={tab === k} onClick={() => open(k)} style="margin-left:-12px">{n}{k === 'parts' && i?.busy ? <span class="mono ion" style="margin-left:8px">{Math.floor(i.progress * 100)}%</span> : null}</button>)}</nav></nav></div></div>
    <div class="right" key={tab} style={tab === 'start' ? '' : 'justify-content:flex-start;max-width:820px;overflow:auto'}>
      {tab === 'start' && <><h1 class="enter">{missing.length ? 'Something is missing' : 'Good to see you.'}</h1><p class="enter" style="--i:1">{missing.length ? `${missing.map(p => p.name).join(', ')} has to be installed before Jarvis can start.` : `Jarvis ${about?.version ?? ''} is ready.`}</p>
        <div class="acts enter" style="--i:2">{missing.length ? <Button kind="main" big onClick={() => { call('models.install', { parts: missing.map(p => p.id) }).then(() => { open('parts'); loadParts() }).catch(complain) }}>Install {plural(missing.length, 'component')}</Button> : <Button kind="main" big busy={leaving.value} onClick={launch}>Launch Jarvis</Button>}<Button kind="plain" big onClick={() => open('check')}>Run diagnostics</Button></div>
        {!!o?.unfinished.length && !i?.busy && <div class="note" style="margin-top:28px;max-width:460px"><span class="grow"><b>An installation was interrupted.</b><br />It continues where it stopped.</span><Button onClick={() => call('models.install', { parts: o.unfinished }).then(() => { open('parts'); loadParts() }).catch(complain)}>Continue</Button></div>}</>}
      {tab === 'parts' && <><div class="row" style="margin-bottom:8px"><h2 class="grow">Components</h2>{i?.busy ? <Button icon="pause" onClick={() => call('models.pause').catch(complain)}>Pause all</Button> : i?.paused ? <Button icon="play" onClick={() => call('models.resume').catch(complain)}>Continue</Button> : null}<Button kind="plain" icon="again" onClick={() => call('models.updates').then(r => { toast(r.fresh.length ? 'Updates found' : 'Everything is current'); loadParts() }).catch(complain)}>Check for updates</Button></div>
        {i?.busy && <div style="margin:10px 0"><Line value={i.progress} ion /></div>}{o?.categories.map(c => { const rows = o.parts.filter(p => p.category === c); return rows.length ? <div key={c}><Group title={c} /><div class="list">{rows.map(p => <PartRow key={p.id} part={p} />)}</div></div> : null })}</>}
      {tab === 'profile' && <><h2 style="margin-bottom:14px">Profile</h2><Profiles /><div class="acts"><Button kind="main" disabled={!own.value && !advice.value[profile.value]?.pick} onClick={() => call('models.plan', { profile: profile.value, ...(own.value ? { repo: own.value.repo, quant: own.value.quant } : {}) }).then(async p => { await call('models.choose', { profile: profile.value }); if (p.missing.length) { await call('models.install', { parts: p.missing }); open('parts'); loadParts(); toast('Downloading', 'Switch to it under Models in Jarvis when it is ready.') } else toast('Already installed', 'Choose it under Models in Jarvis.') }).catch(complain)}>Use this profile</Button></div></>}
      {tab === 'updates' && about && <><h2>Jarvis {about.version}</h2><p style="font-size:13px">{about.packaged ? 'Installed copy' : 'Developer copy'}</p><div class="acts" style="margin:18px 0 8px"><Button onClick={() => call('app.setup_file').then(path => path && call('updates.install_file', { path })).catch(complain)}>Install from a file</Button>{about.source && <Button onClick={() => call('updates.check').then(r => toast(r.state === 'new' ? `Version ${r.version} is available` : 'This is the latest version', r.notes)).catch(complain)}>Check for updates</Button>}<Button kind="plain" onClick={() => call('updates.back_up').then(() => { toast('Backup made'); updates() }).catch(complain)}>Back up now</Button></div>
        <Group title="Backups">{about.backups.length ? 'The last five are kept' : 'None yet. One is made before every update'}</Group>{!!about.backups.length && <div class="list">{about.backups.map((b: any) => <div class="item" key={b.name}><div class="grow">{b.why}<div class="sub">{when(b.at)} · version {b.version} · {size(b.size)}</div></div><Button kind="plain" onClick={() => ask({ title: 'Go back to this backup?', text: 'Jarvis closes. Memory, conversations, library and settings return to that moment. Today’s state is saved first.', yes: 'Go back', done: () => call('updates.restore', { name: b.name, app: about.packaged && b.app }).then(() => { toast('Restored'); updates() }).catch(complain) })}>Restore</Button></div>)}</div>}
        <Group title="Release notes" />{about.notes.map((n: any) => <div key={n.version} style="margin-bottom:18px"><h3>{n.version}, {n.title}</h3><ul class="why" style="margin-top:4px">{n.items.map((t: string) => <li key={t}>{t}</li>)}</ul></div>)}</>}
      {tab === 'check' && <><div class="row" style="margin-bottom:14px"><h2 class="grow">Diagnostics</h2><Button busy={phase.value === 'working' && !repair} onClick={() => examine()}>Test every part</Button><Button busy={!!repair} onClick={verify}>Verify and repair</Button></div>{repair && <div style="margin-bottom:14px"><Line value={repair.progress} ion /><div class="mono dim" style="margin-top:6px">{repair.name}</div></div>}<Checks />
        <Group title="Installation log" /><pre class="mono text soft" style="white-space:pre-wrap;overflow-wrap:anywhere;margin:0;max-height:260px;overflow:auto">{log || 'Nothing has been logged yet.'}</pre><div class="acts" style="margin-top:14px"><Button kind="plain" onClick={() => call('app.show_log').catch(complain)}>Open the log file</Button><Button kind="plain" onClick={() => call('models.tidy').then(r => toast('Cleaned up', size(r.freed) + ' of leftovers removed')).catch(complain)}>Remove leftovers</Button></div></>}
    </div></div>
}

let core: Core
function place() {
  const w = innerWidth, h = innerHeight, m = manage.value, hello = !m && step.value === 0, talk = !m && step.value === 1
  core.place = talk ? { x: 74, y: 78, size: 26 } : { x: hello ? w / 2 : w * (m ? .2 : .235), y: hello ? h * .4 : m ? h * .36 : h * .42, size: hello ? Math.min(w * .22, h * .27) : Math.min(w * (m ? .15 : .185), h * .26) }
  document.body.style.setProperty('--cx', core.place.x + 'px'); document.body.style.setProperty('--cy', core.place.y + 'px')
}
connect(async () => {
  const style = document.createElement('style'); style.textContent = css; document.head.append(style)
  document.body.innerHTML = '<div id="backdrop"></div><canvas id="core"></canvas><div id="root"></div><div class="reveal"></div>'
  core = new Core(document.querySelector('canvas')!)
  effect(() => {
    const i = install.value, building = !manage.value && step.value === 5
    core.phase = leaving.value ? 'acting' : building ? (i?.failed.length ? 'error' : i?.paused ? 'asleep' : 'loading') : i?.busy && manage.value ? 'working' : phase.value
    core.progress = building ? .06 + .94 * (i?.progress ?? 0) : manage.value || step.value !== 0 ? 1 : .55
  })
  effect(place); addEventListener('resize', place)
  document.addEventListener('contextmenu', e => { if (!(e.target as HTMLElement).closest('.text,input')) e.preventDefault() })
  const Root = () => <div class="launch"><WindowBar />{manage.value ? <Manage /> : <First />}<Dialogs /><Toasts /></div>
  await loadParts()
  const o = overview.value
  manage.value = !!o && (o.complete && (o.options.finished || !o.options.profile))
  if (!manage.value && o?.unfinished.length) {      // pick up an interrupted first installation
    step.value = 5; phase.value = 'loading'
    call('models.install', { parts: o.unfinished }).then(loadParts).catch(p => { trouble.value = p; step.value = 2; detect() })
  }
  render(<Root />, document.getElementById('root')!)
})
