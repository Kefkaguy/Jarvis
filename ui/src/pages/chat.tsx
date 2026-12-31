import { useEffect, useRef, useState } from 'preact/hooks'
import { call } from '../bridge'
import { size, when } from '../format'
import { Markdown } from '../markdown'
import { chatTrouble, copy, go, heads, listed, live, loadHeads, Message, messages, openChat, prefs, set, show, writing } from '../store'
import { ask, Button, complain, Empty, Icon, IconButton, Switch, toast, Trouble } from '../ui'

interface Pick { path: string; name: string; size: number; kind: string }

function Said({ m, last, busy }: { m: Message; last: boolean; busy: boolean }) {
  if (m.role === 'user') return <div class="said you">{!!m.files.length && <div class="files">{m.files.map(f => <span class="file" key={f.name}><Icon name={f.kind === 'picture' ? 'image' : 'file'} /><span class="cut">{f.name}</span></span>)}</div>}{m.body && <div class="body text">{m.body}</div>}</div>
  const f = m.facts
  return <div class={'said ' + (last ? 'last' : '')}><div class="md"><Markdown text={m.body} /></div>
    <div class="under"><IconButton icon="copy" label="Copy answer" onClick={() => copy(m.body)} /><IconButton icon="speak" label="Read aloud" onClick={() => call('app.read', { text: m.body }).catch(complain)} />
      {last && !busy && !f.deed && <IconButton icon="again" label="Answer again" onClick={() => again(m)} />}
      <span class="mono">{[f.stopped && 'Stopped', f.cut && 'Cut at the length limit', f.rate && `${f.rate} tokens/s`].filter(Boolean).join('  ·  ')}</span></div></div>
}
async function again(m: Message) {
  const chat = openChat.value!
  try {
    await call('chats.again', { chat })
    messages.value = messages.value.filter(x => x.id !== m.id)
    writing.value = { ...writing.value, [chat]: '' }
  } catch (p) { complain(p as any) }
}

export function Chat() {
  const chat = openChat.value, list = messages.value, words = chat ? writing.value[chat] : undefined, busy = words !== undefined
  const [query, find] = useState(''), [text, write] = useState(''), [files, attach] = useState<Pick[]>([]), [over, drag] = useState(false)
  const flow = useRef<HTMLDivElement>(null), box = useRef<HTMLTextAreaElement>(null), stick = useRef(true)
  useEffect(() => { const t = setTimeout(() => loadHeads(query), 160); return () => clearTimeout(t) }, [query])
  useEffect(() => { stick.current = true; box.current?.focus() }, [chat])
  useEffect(() => { if (stick.current && flow.current) flow.current.scrollTop = flow.current.scrollHeight }, [list, words])
  // The player, a taller message or a smaller window take room away. Whoever was reading the end stays there.
  useEffect(() => {
    const f = flow.current!, watch = new ResizeObserver(() => { if (stick.current) f.scrollTop = f.scrollHeight })
    watch.observe(f); return () => watch.disconnect()
  }, [])
  useEffect(() => { const b = box.current; if (b) { b.style.height = '0'; b.style.height = Math.min(220, b.scrollHeight) + 'px' } }, [text])
  const send = async () => {
    const body = text.trim(), sent = files
    if ((!body && !files.length) || busy) return
    write(''); attach([]); chatTrouble.value = null; stick.current = true
    try {
      const done = await call('chats.send', { text: body, chat, files: sent.map(f => f.path), deeds: prefs.value.deeds !== false })
      const mine: Message = { id: done.message, role: 'user', body, files: sent, facts: {}, at: Date.now() / 1000 }
      if (!chat) openChat.value = done.chat
      messages.value = [...messages.value, mine]
      if (writing.value[done.chat] === undefined) writing.value = { ...writing.value, [done.chat]: '' }
      loadHeads()
    } catch (p) { write(body); attach(sent); complain(p as any) }
  }
  const pick = () => call<Pick[]>('app.files').then(f => attach([...files, ...f].slice(0, 6))).catch(complain)
  const drop = (e: DragEvent) => {
    e.preventDefault(); drag(false)
    const found = [...(e.dataTransfer?.files ?? [])]
    Promise.all(found.slice(0, 6).map(f => new Promise<Pick>((yes, no) => { const r = new FileReader(); r.onerror = no; r.onload = () => call('app.receive', { name: f.name, data: String(r.result).split(',')[1] ?? '' }).then(yes, no); f.size > 25e6 ? no({ message: f.name + ' is too large.', hint: 'Up to 25 MB.' }) : r.readAsDataURL(f) })))
      .then(all => attach([...files, ...all].slice(0, 6))).catch(complain)
  }
  const title = heads.value.find(h => h.id === chat)?.title
  return <div class={'page chat ' + (listed.value ? '' : 'closed')} onDragOver={e => { e.preventDefault(); drag(true) }} onDragLeave={e => e.currentTarget === e.target && drag(false)} onDrop={drop}>
    <div class="side"><div class="find"><input class="field" placeholder="Search" aria-label="Search conversations" value={query} onInput={e => find(e.currentTarget.value)} /><IconButton icon="plus" label="New conversation" onClick={() => show(null)} /><IconButton icon="panel" label="Close the list (Ctrl B)" onClick={() => set('chatlist', false)} /></div>
      <div class="past">{heads.value.map(h => <button type="button" class="entry" key={h.id} aria-current={h.id === chat} onClick={() => show(h.id)}><span class="cut">{h.title}</span><small class="cut">{h.last || when(h.used)}</small></button>)}
        {!heads.value.length && <p class="dim" style="padding:12px;font-size:13px">{query ? 'Nothing found' : 'Your conversations will be here.'}</p>}</div></div>
    <div class="main">
      <div class="top">{!listed.value && <><IconButton icon="panel" label="Open the list (Ctrl B)" onClick={() => set('chatlist', true)} /><IconButton icon="plus" label="New conversation" onClick={() => show(null)} /></>}<h3 class="cut grow">{title ?? ''}</h3>{chat && <><IconButton icon="edit" label="Rename" onClick={() => ask({ title: 'Rename conversation', yes: 'Rename', fields: [{ key: 'title', label: 'Title', value: title, max: 90 }], done: v => call('chats.rename', { chat, title: v.title }).then(() => loadHeads(query)).catch(complain) })} />
        <IconButton icon="save" label="Save as a file" onClick={() => call('chats.markdown', { chat }).then(f => call('app.save', { name: f.name + '.md', text: f.text })).then(p => p && toast('Saved', p)).catch(complain)} />
        <IconButton icon="trash" label="Delete" onClick={() => ask({ title: 'Delete this conversation?', text: 'It cannot be brought back.', yes: 'Delete', done: () => call('chats.delete', { chat }).then(() => { show(null); loadHeads(query) }).catch(complain) })} /></>}</div>
      <div class="flow" ref={flow} onScroll={e => { const f = e.currentTarget; stick.current = f.scrollHeight - f.scrollTop - f.clientHeight < 60 }}><div>
        {!list.length && !busy && <div class="empty" style="padding-top:22vh"><h3 style="font-size:24px;color:var(--bone);font-weight:350;letter-spacing:-.02em">What are we working on?</h3><p>Ask anything, add a file or picture, or tell him to do something on this PC.</p></div>}
        {list.map((m, i) => <Said key={m.id} m={m} last={i === list.length - 1} busy={busy} />)}
        {busy && <div class="said"><div class="md">{words ? <><Markdown text={words} /></> : null}<span class="caret" /></div></div>}
        {!busy && list.length > 0 && list[list.length - 1].role === 'user' && live.value.task && <div class="row soft"><i class="spin" />{live.value.task}</div>}
        {chatTrouble.value?.chat === chat && chatTrouble.value && <Trouble problem={chatTrouble.value.problem} retry={() => { chatTrouble.value = null; call('chats.again', { chat }).then(() => { writing.value = { ...writing.value, [chat!]: '' } }).catch(complain) }} />}
      </div></div>
      <div class="composer"><div class="box">{!!files.length && <div class="files">{files.map((f, i) => <span class="file" key={f.path}><Icon name={f.kind === 'picture' ? 'image' : 'file'} /><span class="cut">{f.name}</span><span class="mono dim">{size(f.size)}</span><IconButton icon="x" label={'Remove ' + f.name} style="width:20px;height:20px" onClick={() => attach(files.filter((_, k) => k !== i))} /></span>)}</div>}
        <textarea ref={box} rows={1} value={text} placeholder="Message Jarvis" aria-label="Message Jarvis" onInput={e => write(e.currentTarget.value)} onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); send() } }} />
        <div class="under"><IconButton icon="clip" label="Add files or pictures" onClick={pick} />
          <label class="row soft" style="gap:8px;font-size:13px;margin-left:6px" title="When off, he only answers and never operates the PC from here"><Switch on={prefs.value.deeds !== false} change={v => set('deeds', v)} label="Let Jarvis act on this PC" />May act on this PC</label>
          <span class="grow" /><button type="button" class="dim cut" style="max-width:190px;font-size:13px;margin-right:8px" title="Change the model" onClick={() => go('models')}>{live.value.chatOn ? live.value.model : 'No model on'}</button>
          {busy ? <Button icon="stop" onClick={() => call('chats.stop', { chat }).catch(complain)}>Stop</Button> : <button type="button" class="talk" style="width:34px;height:34px;border-radius:9px;background:var(--bone);color:#0a0b0d" aria-label="Send" disabled={!text.trim() && !files.length} onClick={send}><Icon name="send" /></button>}</div></div></div>
    </div>{over && <div class="drop">Drop files or pictures here</div>}</div>
}
