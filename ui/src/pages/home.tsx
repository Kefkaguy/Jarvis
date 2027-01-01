import { useEffect, useLayoutEffect, useRef, useState } from 'preact/hooks'
import { call } from '../bridge'
import { gib, when } from '../format'
import { Said, Writing } from '../said'
import { Watch, work } from '../watch'
import { Offers } from '../beside'
import { hhmm, iso, loadNext, next } from './calendar'
import { post } from './mail'
import { act, chatTrouble, go, heads, live, loadTalk, memory, openChat, show, steps, system, talk, writing } from '../store'
import { complain, Icon, IconButton, Trouble } from '../ui'

const greeting = () => { const h = new Date().getHours(); return h < 5 ? 'Still up' : h < 12 ? 'Good morning' : h < 18 ? 'Good afternoon' : 'Good evening' }

export function Command() {
  const [text, write] = useState(''), box = useRef<HTMLInputElement>(null), s = live.value, past = useRef<string[]>([]), at = useRef(-1)
  const send = () => {
    const words = text.trim()
    if (!words) return
    past.current = [words, ...past.current].slice(0, 30); at.current = -1; write('')
    chatTrouble.value = null
    call('app.submit', { text: words }).then(r => { if (r?.chat) loadTalk(r.chat) }).catch(p => { write(words); complain(p) })
  }
  useEffect(() => { box.current?.focus() }, [])
  const keys = (e: KeyboardEvent) => {
    if (e.key === 'Enter' && !e.isComposing) return send()
    const step = e.key === 'ArrowUp' ? 1 : e.key === 'ArrowDown' ? -1 : 0
    if (step && past.current.length) { e.preventDefault(); at.current = Math.max(-1, Math.min(past.current.length - 1, at.current + step)); write(past.current[at.current] ?? '') }
  }
  const busy = ['thinking', 'acting', 'speaking', 'working'].includes(s.phase)
  return <div class="command enter" style="--i:4">
    <button type="button" class={'talk ' + (s.phase === 'listening' ? 'on' : '')} aria-label={s.phase === 'listening' ? 'Finish speaking' : 'Talk to Jarvis'} title="Talk to Jarvis" onClick={() => act('record')}><Icon name="mic" /></button>
    <input ref={box} data-command value={text} placeholder="Ask, or tell Jarvis what to do" aria-label="Message to Jarvis" maxLength={4000} onInput={e => { write(e.currentTarget.value); act('typing') }} onKeyDown={keys} />
    {busy && !text ? <button type="button" class="talk" aria-label="Stop" title="Stop" onClick={() => call('app.interrupt').catch(complain)}><Icon name="stop" /></button>
      : <button type="button" class="talk" aria-label="Send" title="Send" disabled={!text.trim()} onClick={send}><Icon name="send" /></button>}
  </div>
}

/** What was just said, typed or aloud. The same messages are under Conversations. */
function Talk() {
  const { chat, messages: list } = talk.value, words = writing.value[chat], s = live.value, flow = useRef<HTMLDivElement>(null), stick = useRef(true), last = list[list.length - 1]
  useLayoutEffect(() => { if (stick.current && flow.current) flow.current.scrollTop = flow.current.scrollHeight }, [list, words, steps.value, s.task, work.value?.steps.length, !work.value?.image])
  useEffect(() => {
    const f = flow.current!, watch = new ResizeObserver(() => { if (stick.current) f.scrollTop = f.scrollHeight })
    watch.observe(f); return () => watch.disconnect()
  }, [])
  return <div class="talkflow" ref={flow} onScroll={e => { const f = e.currentTarget; stick.current = f.scrollHeight - f.scrollTop - f.clientHeight < 60 }}><div>
    {list.map((m, i) => <Said key={m.id} m={m} last={i === list.length - 1} busy={words !== undefined} />)}
    {words !== undefined && <Writing words={words} step={steps.value[chat]} />}
    <Watch chat={chat} />
    {words === undefined && !work.value && last?.role === 'user' && ['thinking', 'acting'].includes(s.phase) && <Writing words="" step={s.task || s.title} />}
    {chatTrouble.value?.chat === chat && <Trouble problem={chatTrouble.value!.problem} retry={() => { chatTrouble.value = null; call('chats.again', { chat }).then(() => { writing.value = { ...writing.value, [chat]: '' } }).catch(complain) }} />}
  </div></div>
}

export function Home() {
  useEffect(() => { loadNext(); const t = setInterval(loadNext, 60000); return () => clearInterval(t) }, [])
  const talking = talk.value.messages.length > 0
  const s = live.value, m = memory.value, sys = system.value, card = sys?.card
  const reminders = (m.pages.Scheduled ?? []).filter(r => r[3] === 'forget').slice(0, 2)
  return <div class={'page home ' + (talking ? 'talking' : '')}>
    <div class="hello enter"><h2>{greeting()}{m.name ? ', ' + m.name : ''}</h2><p class="dim">{new Date().toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long' })}</p></div>
    <button type="button" class="orb" data-orb aria-label="Talk to Jarvis" onClick={() => act('record')} />
    <div class="now" data-now><h1 aria-live="polite">{talking && steps.value[talk.value.chat] ? 'One moment' : s.title}</h1>{(!talking || s.line.startsWith('“')) && <p class="text">{s.line}</p>}</div>
    {talking && <><Talk /><div class="both"><IconButton icon="out" label="Open under Conversations" onClick={() => show(talk.value.chat)} /><IconButton icon="plus" label="New conversation" onClick={() => { talk.value = { chat: '', messages: [] }; call('app.fresh').catch(complain) }} /></div></>}
    <aside class="l enter" style="--i:2"><h3>This PC</h3>
      <div class="fact">Model<b class="cut" style="max-width:130px" title={s.model}>{s.chatOn ? s.model.split(/[-_ ]Q\d/i)[0] || 'None' : 'Off'}</b></div>
      {card && <div class="fact">Video memory<b class="mono">{gib(card.used)} / {gib(card.vram)} GB</b></div>}
      {sys && <div class="fact">Memory<b class="mono">{gib(sys.ram.used)} / {gib(sys.ram.total)} GB</b></div>}
      {sys?.speed && <div class="fact">Last answer<b class="mono">{sys.speed.rate} tokens/s</b></div>}
      <button type="button" class="link" onClick={() => go('system')}>System monitor</button></aside>
    <aside class="r enter" style="--i:3">
      {s.task && <><h3>Doing now</h3><div class="fact"><i class="spin" /><span class="cut">{s.task}</span></div><div style="height:16px" /></>}
      {!!reminders.length && <><h3>Reminders</h3>{reminders.map(r => <div class="fact" key={r[4]}><span class="cut">{r[0]}</span></div>)}<div style="height:16px" /></>}
      {(next.value.length > 0 || !!post.value?.unread) && <><h3>Next</h3>{next.value.map(e => <button type="button" class="link" key={e.id + e.on} onClick={() => go('calendar')}><span class="cut grow">{e.title}</span><span class="mono dim">{e.start === null ? 'All day' : (e.on === iso(new Date()) ? '' : 'Tmrw ') + hhmm(e.start)}</span></button>)}
        {!!post.value?.unread && <button type="button" class="link" onClick={() => go('mail')}><span class="grow">Unread mail</span><span class="mono ion">{post.value.unread}</span></button>}<div style="height:16px" /></>}
      <h3>Recent conversations</h3>
      {heads.value.slice(0, next.value.length ? 2 : 3).map(c => <button type="button" class="link" key={c.id} onClick={() => show(c.id)}><span class="cut grow">{c.title}</span><span class="mono dim">{when(c.used)}</span></button>)}
      <button type="button" class="link" onClick={() => { openChat.value = null; show(null) }}>New conversation</button></aside>
    <Offers />
    <Command />
  </div>
}
