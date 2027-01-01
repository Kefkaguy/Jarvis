// The small window: the core, what is being said, and a line to write in. Everything else is one click away.
import { signal } from '@preact/signals'
import { useState } from 'preact/hooks'
import { call, on } from './bridge'
import { act, chatTrouble, live, loadTalk, talk, writing } from './store'
import { complain, Icon, IconButton } from './ui'

export const compact = signal(false)
on('compact', v => { compact.value = v })
const plain = (t: string) => t.replace(/```[\s\S]*?```/g, ' … ').replace(/[*_`#>|]|\[\d+\]/g, '').trim()
export function Compact() {
  const s = live.value, [text, write] = useState(''), { chat, messages } = talk.value, last = messages[messages.length - 1], now = writing.value[chat]
  const line = s.line.startsWith('“') ? s.line : now ? plain(now) : last ? (last.role === 'user' ? '“' + last.body + '”' : plain(last.body)) : s.line
  const send = () => { const words = text.trim(); if (!words) return; write(''); chatTrouble.value = null; call('app.submit', { text: words }).then(r => { if (r?.chat) loadTalk(r.chat) }).catch(p => { write(words); complain(p) }) }
  const busy = ['thinking', 'acting', 'speaking', 'working'].includes(s.phase)
  return <div class="c-small"><div class="c-grab" onMouseDown={e => e.button === 0 && call('app.window', { what: 'move' }).catch(() => { })} /><button type="button" class="c-orb" aria-label="Talk to Jarvis" title="Talk to Jarvis" onClick={() => act('record')} />
    <div class="c-words"><b>{s.title}</b><p class="text">{line}</p></div><div class="c-win"><IconButton icon="max" label="Large window" onClick={() => call('app.compact', { on: false }).catch(complain)} /><IconButton icon="x" label="Close" onClick={() => call('app.window', { what: 'close' }).catch(complain)} /></div>
    <div class="c-line"><input value={text} placeholder="Ask, or tell Jarvis what to do" aria-label="Message to Jarvis" onInput={e => { write(e.currentTarget.value); act('typing') }} onKeyDown={e => e.key === 'Enter' && !e.isComposing && send()} />{busy && !text ? <button type="button" aria-label="Stop" onClick={() => call('app.interrupt').catch(complain)}><Icon name="stop" /></button> : <button type="button" aria-label="Send" disabled={!text.trim()} onClick={send}><Icon name="send" /></button>}</div></div>
}
