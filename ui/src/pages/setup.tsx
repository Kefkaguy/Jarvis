// The first meeting: who you are, what you use, what he may listen to. Also reachable later from Settings.
import { signal } from '@preact/signals'
import { useEffect, useState } from 'preact/hooks'
import { call, on } from '../bridge'
import { act, live } from '../store'
import { meeting } from '../meet'
import { Button, Icon, IconButton, Switch } from '../ui'

interface App { exe: string; name: string; open: boolean }
interface Setup { name: string; interests: string; apps: Record<string, string>; detected: App[]; learn: boolean; tracking: boolean; wake: boolean; quiet: boolean; met?: boolean }
export const setup = signal<Setup | null>(null)
on('setup', s => { if (s.meet) meeting.value = s.meet; else setup.value = s })
on('inventory', found => { if (setup.value) setup.value = { ...setup.value, detected: found } })
on('suggested', r => { if (setup.value) setup.value = { ...setup.value, apps: { ...r.apps, ...setup.value.apps } } })
on('executable', exe => { if (setup.value) setup.value = { ...setup.value, apps: { ...setup.value.apps, [exe]: '' } } })
const STEPS = ['You', 'Interests', 'Apps', 'Music']
const HEAD = [['What should I call you?', 'I am Jarvis. I live on this PC and I am here when you need me.'], ['What do you enjoy?', 'Games, work, creative tools. It helps me understand what you are doing.'], ['Which apps go with what?', 'Pick what you use and say what for. Leave out what does not matter.'], ['Bring your music', 'Public Spotify or YouTube playlists, if you like. You can add them later as well.']]

export function Welcome() {
  const s = setup.value!, [step, go] = useState(s.met ? 2 : 0),      // name and interests are known from the first questions
    [links, paste] = useState(''), [query, find] = useState(''), edit = (change: Partial<Setup>) => { setup.value = { ...setup.value!, ...change } }
  useEffect(() => { document.querySelector<HTMLElement>('.stage input.field,.stage textarea')?.focus() }, [step])
  const finish = (skip: boolean) => {
    act('complete', JSON.stringify({ skip, name: s.name, interests: s.interests, apps: Object.fromEntries(Object.entries(s.apps).filter(e => e[1].trim())), learn: s.learn, tracking: s.tracking, wake: s.wake, links: links.split(/\s+/).filter(Boolean).map(link => ({ link, activity: '' })) }))
    setup.value = null
  }
  const next = () => { if (step === 3) return finish(false); if (step === 1 && s.interests.trim()) act('suggest', s.interests); go(step + 1) }
  const name = (exe: string) => s.detected.find(a => a.exe === exe)?.name ?? exe
  const free = s.detected.filter(a => !(a.exe in s.apps) && a.name.toLowerCase().includes(query.toLowerCase())).slice(0, 14)
  const Check = ({ k, label }: { k: 'wake' | 'tracking' | 'learn'; label: string }) => <div class="row" style="margin-top:20px"><Switch label={label} on={s[k]} change={v => edit({ [k]: v })} /><span class="soft">{label}</span></div>
  return <div class="stage"><div class="left"><div class="trail">{STEPS.map((t, i) => <div key={t} class={i < step ? 'past' : i === step ? 'now' : ''}><i />{t}</div>)}</div></div>
    <form class="right" key={step} onSubmit={e => { e.preventDefault(); next() }}><h1 class="enter">{step === 1 && s.name.trim() ? `What do you enjoy, ${s.name.trim()}?` : HEAD[step][0]}</h1><p class="enter" style="--i:1">{HEAD[step][1]}</p>
      <div class="body enter" style="--i:2">
        {step === 0 && <><input class="field" style="height:48px;font-size:17px" value={s.name} maxLength={50} placeholder="Your name" aria-label="Your name" onInput={e => edit({ name: e.currentTarget.value })} /><Check k="wake" label="Listen for “Jarvis”. It is checked on this PC and never recorded" /></>}
        {step === 1 && <textarea class="field" rows={5} style="font-size:16px" value={s.interests} maxLength={600} placeholder="I play Deadlock with friends, write code and make music…" aria-label="What you enjoy" onInput={e => edit({ interests: e.currentTarget.value })} />}
        {step === 2 && <><div class="list" style="max-height:190px;overflow:auto">{Object.entries(s.apps).map(([exe, activity]) => <div class="item" style="min-height:48px;padding:6px 0" key={exe}><span class="cut" style="width:38%">{name(exe)}</span><input class="field grow" value={activity} placeholder="Activity, for example gaming" maxLength={60} aria-label={'Activity for ' + name(exe)} onInput={e => edit({ apps: { ...s.apps, [exe]: e.currentTarget.value } })} /><IconButton icon="x" label="Remove" onClick={() => { const apps = { ...s.apps }; delete apps[exe]; edit({ apps }) }} /></div>)}</div>
          <input class="field" style="margin:14px 0 10px" placeholder="Find an app" aria-label="Find an app" value={query} onInput={e => find(e.currentTarget.value)} /><div style="display:flex;flex-wrap:wrap;gap:6px;max-height:112px;overflow:auto">{free.map(a => <Button key={a.exe} style="height:30px;font-size:13px" onClick={() => edit({ apps: { ...s.apps, [a.exe]: '' } })}>{a.open && <i style="width:5px;height:5px;border-radius:50%;background:var(--ion)" />}{a.name}</Button>)}</div><Check k="tracking" label="Remember which apps I use and for how long" /></>}
        {step === 3 && <><textarea class="field" rows={4} value={links} placeholder="https://open.spotify.com/playlist/…" aria-label="Playlist links" onInput={e => paste(e.currentTarget.value)} /><Check k="learn" label="Learn my taste from what I play and like" /></>}
      </div>
      <div class="acts enter" style="--i:3">{step > (s.met ? 2 : 0) && <Button kind="plain" big onClick={() => go(step - 1)}>Back</Button>}<Button kind="main" big type="submit">{step === 3 ? 'Meet Jarvis' : 'Continue'}</Button><span class="grow" /><Button kind="plain" onClick={() => finish(true)}>Skip</Button></div></form></div>
}
