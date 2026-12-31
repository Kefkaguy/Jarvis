import { useEffect, useRef, useState } from 'preact/hooks'
import { call } from '../bridge'
import { gib, when } from '../format'
import { act, go, heads, live, memory, openChat, page, show, system } from '../store'
import { complain, Icon } from '../ui'

const greeting = () => { const h = new Date().getHours(); return h < 5 ? 'Still up' : h < 12 ? 'Good morning' : h < 18 ? 'Good afternoon' : 'Good evening' }

export function Command() {
  const [text, write] = useState(''), box = useRef<HTMLInputElement>(null), s = live.value, past = useRef<string[]>([]), at = useRef(-1)
  const send = () => {
    const words = text.trim()
    if (!words) return
    past.current = [words, ...past.current].slice(0, 30); at.current = -1; write('')
    call('app.submit', { text: words }).catch(complain)
  }
  useEffect(() => { box.current?.focus() }, [])
  const keys = (e: KeyboardEvent) => {
    if (e.key === 'Enter' && !e.isComposing) return send()
    const step = e.key === 'ArrowUp' ? 1 : e.key === 'ArrowDown' ? -1 : 0
    if (step && past.current.length) { e.preventDefault(); at.current = Math.max(-1, Math.min(past.current.length - 1, at.current + step)); write(past.current[at.current] ?? '') }
  }
  const busy = ['thinking', 'acting', 'speaking'].includes(s.phase)
  return <div class="command enter" style="--i:4">
    <button type="button" class={'talk ' + (s.phase === 'listening' ? 'on' : '')} aria-label={s.phase === 'listening' ? 'Finish speaking' : 'Talk to Jarvis'} title="Talk to Jarvis" onClick={() => act('record')}><Icon name="mic" /></button>
    <input ref={box} data-command value={text} placeholder="Ask, or tell Jarvis what to do" aria-label="Message to Jarvis" maxLength={600} onInput={e => { write(e.currentTarget.value); act('typing') }} onKeyDown={keys} />
    {busy && !text ? <button type="button" class="talk" aria-label="Stop" title="Stop" onClick={() => call('app.interrupt').catch(complain)}><Icon name="stop" /></button>
      : <button type="button" class="talk" aria-label="Send" title="Send" disabled={!text.trim()} onClick={send}><Icon name="send" /></button>}
  </div>
}

export function Home() {
  const s = live.value, m = memory.value, sys = system.value, card = sys?.card
  const reminders = (m.pages.Scheduled ?? []).filter(r => r[3] === 'forget').slice(0, 2)
  return <div class="page home">
    <div class="hello enter"><h2>{greeting()}{m.name ? ', ' + m.name : ''}</h2><p class="dim">{new Date().toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long' })}</p></div>
    <button type="button" class="orb" data-orb aria-label="Talk to Jarvis" onClick={() => act('record')} />
    <div class="now" data-now><h1 aria-live="polite">{s.title}</h1><p class="text">{s.line}</p></div>
    <aside class="l enter" style="--i:2"><h3>This PC</h3>
      <div class="fact">Model<b class="cut" style="max-width:130px" title={s.model}>{s.chatOn ? s.model.split(/[-_ ]Q\d/i)[0] || 'None' : 'Off'}</b></div>
      {card && <div class="fact">Video memory<b class="mono">{gib(card.used)} / {gib(card.vram)} GB</b></div>}
      {sys && <div class="fact">Memory<b class="mono">{gib(sys.ram.used)} / {gib(sys.ram.total)} GB</b></div>}
      {sys?.speed && <div class="fact">Last answer<b class="mono">{sys.speed.rate} tokens/s</b></div>}
      <button type="button" class="link" onClick={() => go('system')}>System monitor</button></aside>
    <aside class="r enter" style="--i:3">
      {s.task && <><h3>Doing now</h3><div class="fact"><i class="spin" /><span class="cut">{s.task}</span></div><div style="height:16px" /></>}
      {!!reminders.length && <><h3>Reminders</h3>{reminders.map(r => <div class="fact" key={r[4]}><span class="cut">{r[0]}</span></div>)}<div style="height:16px" /></>}
      <h3>Recent conversations</h3>
      {heads.value.slice(0, 3).map(c => <button type="button" class="link" key={c.id} onClick={() => show(c.id)}><span class="cut grow">{c.title}</span><span class="mono dim">{when(c.used)}</span></button>)}
      <button type="button" class="link" onClick={() => { openChat.value = null; show(null) }}>New conversation</button></aside>
    <Command />
  </div>
}
