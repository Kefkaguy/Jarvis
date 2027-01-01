import { useEffect, useState } from 'preact/hooks'
import { call } from '../bridge'
import { gib, size } from '../format'
import { live, system } from '../store'
import { Button, complain, Group, Line, Segments, Spark } from '../ui'
import { Backups, Devices, Health, Sound, Storage } from './computer'

const DOT: Record<string, string> = { ready: 'var(--ion)', loading: 'var(--amber)', resting: 'var(--ash)', off: '#ffffff30' }, WORD: Record<string, string> = { ready: 'Running', loading: 'Loading', resting: 'Resting, starts when needed', off: 'Off' }
type Tab = 'now' | 'health' | 'storage' | 'sound' | 'devices' | 'backups'
const ABOUT: Record<Tab, string> = { now: 'Measured once a second while this page is open.', health: 'What slows this PC down, what crashed, and the way to the internet.', storage: 'What takes up the room, and what may go.', sound: 'How loud, how bright, and where the windows stand.', devices: 'What is plugged in and what is inside.', backups: 'Your folders, kept safe on another disk.' }
export function System() {
  const [tab, open] = useState<Tab>('now')
  return <div class="page"><div class="scroll"><div class="sheet"><div class="head enter"><div class="grow"><h1>System</h1><p>{ABOUT[tab]}</p></div></div>
    <div class="row enter" style="--i:1;margin-bottom:22px"><Segments label="Part" options={[['now', 'Now'], ['health', 'Health'], ['storage', 'Storage'], ['sound', 'Sound and screen'], ['devices', 'Devices'], ['backups', 'Backups']]} value={tab} change={open} /></div>
    {tab === 'now' ? <Now /> : tab === 'health' ? <Health open={t => open(t as Tab)} /> : tab === 'storage' ? <Storage /> : tab === 'sound' ? <Sound /> : tab === 'devices' ? <Devices /> : <Backups />}</div></div></div>
}
function Now() {
  const s = system.value, [services, fill] = useState<any[]>([]), [store, weigh] = useState<any>(null), card = s?.card
  useEffect(() => {
    const ask = () => call('monitor.services').then(fill).catch(() => {})
    ask(); call('monitor.storage').then(weigh).catch(complain)
    const t = setInterval(ask, 4000); return () => clearInterval(t)
  }, [])
  const past = s?.past ?? [], pick = (k: string) => past.map((p: any) => p[k]), all = store?.rows.reduce((a: number, r: any) => a + r.size, 0) || 1
  const Meter = ({ name, value, unit = '%', note, k, max }: any) => <div class="meter"><span class="soft">{name}</span><span class="big">{value ?? '–'}<small>{value == null ? '' : unit}</small></span><span class="mono dim">{note}</span><Spark values={pick(k)} max={max} color={k === 'gpu' || k === 'vram' ? 'var(--ion)' : 'var(--bone)'} /></div>
  return <>
    {s ? <div class="meters enter" style="--i:1">
      <Meter name="Graphics" k="gpu" value={s.now.gpu} note={card ? [card.heat != null && card.heat + ' °C', card.watts != null && card.watts + ' W'].filter(Boolean).join('  ·  ') || 'Not reported' : 'No card'} />
      <Meter name="Video memory" k="vram" value={card?.used != null ? gib(card.used) : null} unit=" GB" note={card ? 'of ' + gib(card.vram) + ' GB' : ''} />
      <Meter name="Processor" k="cpu" value={Math.round(s.now.cpu)} note="All cores" />
      <Meter name="Memory" k="ram" value={gib(s.ram.used)} unit=" GB" note={'of ' + gib(s.ram.total) + ' GB'} /></div> : <Line value={null} />}
    <div class="split enter" style="--i:2"><div><Group title="Services" /><div class="list">{services.map(v => <div class="item" key={v.id}><i style={{ width: '7px', height: '7px', borderRadius: '50%', background: DOT[v.state] }} /><div class="grow"><div>{v.name}</div><div class="sub cut">{WORD[v.state]}{v.layers ? ` · ${v.layers[0]} of ${v.layers[1]} layers on the card${v.idle ? ', resting' : ''}` : ''}</div></div>{v.ms != null && <span class="mono dim">{v.ms} ms</span>}</div>)}</div>
      <Group title="Last answer" /><div class="facts" style="margin-top:0"><div><b>{s?.speed?.rate ?? '–'}</b><span>Tokens a second</span></div><div><b>{s?.speed ? s.speed.first : '–'}</b><span>ms to read the question</span></div><div><b>{s?.speed?.words ?? '–'}</b><span>Tokens written</span></div></div></div>
      <div><Group title="Processes" /><div class="list">{s?.parts?.map((p: any) => <div class="item" style="min-height:44px" key={p.role}><span class="grow">{p.role}</span><span class="mono dim" style="width:56px;text-align:right">{p.cpu}%</span><span class="mono" style="width:72px;text-align:right">{size(p.memory)}</span></div>)}</div></div></div>
    {store && <><Group title="Storage">{size(store.disk.free)} free on {store.disk.drive}</Group><div class="line" style="height:8px;border-radius:3px;display:flex;gap:2px;background:none">{store.rows.map((r: any, i: number) => <span key={r.name} title={r.name} style={{ flex: Math.max(.004, r.size / all), background: ['#eceef0', 'var(--ion)', '#8d959e', '#5b626b', '#3e444b', '#2d3238'][i], borderRadius: '2px' }} />)}</div>
      <div class="list" style="margin-top:14px">{store.rows.map((r: any, i: number) => <div class="item" style="min-height:42px" key={r.name}><i style={{ width: '8px', height: '8px', borderRadius: '2px', background: ['#eceef0', 'var(--ion)', '#8d959e', '#5b626b', '#3e444b', '#2d3238'][i] }} /><span class="grow soft">{r.name}</span><span class="mono">{size(r.size)}</span></div>)}</div></>}
    <div class="row" style="margin-top:28px"><Button kind="plain" onClick={() => call('app.launcher').catch(complain)}>Diagnostics and repair</Button></div>
    {live.value.timing && <p class="mono dim" style="margin-top:12px">{live.value.timing}</p>}
  </>
}
