import { signal } from '@preact/signals'
import { useEffect, useState } from 'preact/hooks'
import { call, on } from '../bridge'
import { when } from '../format'
import { live } from '../store'
import { ask, Button, complain, Empty, Icon, IconButton, Segments, toast, Trouble } from '../ui'

interface Head { uid: string; box: string; unread: boolean; name: string; address: string; subject: string; at: number; files: string[]; start: string }
interface Letter extends Head { to: string; text: string }
interface Draft { to: string; subject: string; body: string }
type Box = 'inbox' | 'starred' | 'sent' | 'all'
export const post = signal<{ address: string; unread: number; draft: Draft | null } | null>(null)
export const loadPost = () => call('mail.state').then(s => { post.value = s }).catch(() => {})
const list = signal<Head[] | null>(null), letter = signal<Letter | null>(null), box = signal<Box>('inbox'), query = signal(''), trouble = signal<any>(null), news = signal('')
on('mail', s => { post.value = s })
const load = () => { trouble.value = null; return call<Head[]>('mail.list', { query: query.value, box: box.value }).then(l => { list.value = l }).catch(p => { list.value = []; trouble.value = p }) }
const visit = (address: string) => call('app.browse', { address }).catch(complain)

function Connect() {
  const [address, name] = useState(''), [password, secret] = useState(''), [busy, wait] = useState(false), [problem, tell] = useState<any>(null)
  const go = (e: Event) => { e.preventDefault(); wait(true); tell(null); call('mail.connect', { address, password }).then(s => { post.value = s; secret(''); load(); toast('Gmail is connected') }).catch(tell).finally(() => wait(false)) }
  return <div class="page"><div class="scroll"><div class="sheet joinmail"><div class="enter"><h1>Your mail, read to you</h1><p style="margin-top:12px;font-size:16px;max-width:46ch">Ask what is new, let him write an answer, and send it with a yes. Everything is read by the model on this PC, nobody else.</p></div>
    <form onSubmit={go} class="enter" style="--i:1"><ol class="ways"><li><div>Google gives programs their own password. Two-step verification has to be switched on for that.</div><Button icon="out" onClick={() => visit('https://myaccount.google.com/apppasswords')}>Make an app password</Button></li>
      <li><div>Enter your address and the 16 letters Google shows you, not your normal password.</div><div class="pairfield"><input class="field" type="email" placeholder="you@gmail.com" aria-label="Gmail address" value={address} autocomplete="off" onInput={e => name(e.currentTarget.value)} /><input class="field mono" type="password" placeholder="16 letters" aria-label="App password" value={password} autocomplete="off" onInput={e => secret(e.currentTarget.value)} /></div>
        <Button kind="main" type="submit" busy={busy} disabled={!address || !password}>{busy ? 'Checking' : 'Connect'}</Button></li></ol>{problem && <Trouble problem={problem} />}</form>
    <p class="dim enter" style="--i:2;font-size:13px;margin-top:22px;max-width:62ch">The password is locked with your Windows account and stays on this PC. You can end the access at any time, here or on the same Google page. He never sends a mail before you say yes.</p></div></div></div>
}
/** Plain text with links that open in the browser. No pictures or scripts of a mail are ever loaded. */
const Text = ({ text }: { text: string }) => <div class="letter text">{text.split(/(https?:\/\/[^\s<>")\]]+)/g).map((p, i) => i % 2 ? <a role="link" tabIndex={0} key={i} title={p} onClick={() => visit(p)}>{p.length > 60 ? new URL(p).hostname + '/…' : p}</a> : p)}</div>

function Composer({ d }: { d: Draft }) {
  const [v, set] = useState(d), [busy, wait] = useState(''), [wish, write] = useState('')
  useEffect(() => { set(d) }, [d.to, d.subject, d.body])
  const keep = () => call('mail.draft', { ...v, keep: false })
  const send = () => { wait('send'); keep().then(() => call('mail.send')).then(to => toast('Sent', to)).catch(complain).finally(() => wait('')) }
  const alter = () => { if (!wish.trim()) return; wait('change'); keep().then(() => call('mail.change', { wish })).then(() => write('')).catch(complain).finally(() => wait('')) }
  return <div class="draft"><div class="row"><h3 class="grow">Draft</h3><IconButton icon="x" label="Put aside" onClick={() => call('mail.drop').catch(complain)} /></div>
    <div class="lines"><label>To<input value={v.to} aria-label="To" onInput={e => set({ ...v, to: e.currentTarget.value })} /></label><label>Subject<input value={v.subject} aria-label="Subject" onInput={e => set({ ...v, subject: e.currentTarget.value })} /></label></div>
    <textarea class="text" aria-label="Text" value={v.body} onInput={e => set({ ...v, body: e.currentTarget.value })} />
    <div class="row wishes"><input placeholder="Tell him what to change: shorter, friendlier, say Sunday" aria-label="Change the draft" value={wish} onInput={e => write(e.currentTarget.value)} onKeyDown={e => e.key === 'Enter' && alter()} />{wish ? <Button busy={busy === 'change'} onClick={alter}>Change it</Button> : <Button kind="main" icon="send" busy={busy === 'send'} disabled={!v.to.includes('@')} onClick={send}>Send</Button>}</div></div>
}
function Reader() {
  const m = letter.value, [wish, write] = useState(''), [busy, wait] = useState(''), [sum, tell] = useState('')
  useEffect(() => { tell(''); write('') }, [m?.uid])
  if (!m) return <div class="reader"><Empty title="Choose a mail"><p>Or ask him: “what does Anna want?”</p></Empty></div>
  const run = (what: string, job: Promise<any>) => { wait(what); return job.catch(complain).finally(() => wait('')) }
  const away = (to: string) => run(to, call('mail.move', { uid: m.uid, box: m.box, to }).then(() => { list.value = (list.value ?? []).filter(x => x.uid !== m.uid); letter.value = null; toast(to === 'trash' ? 'In the bin' : 'Archived', to === 'trash' ? 'Gmail keeps it for 30 days.' : '') }))
  return <div class="reader" key={m.uid}><div class="enter"><div class="row" style="align-items:flex-start"><h2 class="grow text">{m.subject}</h2><IconButton icon="archive" label="Archive" onClick={() => away('archive')} /><IconButton icon="trash" label="Bin" onClick={() => away('trash')} /></div>
    <div class="row from"><span class="grow cut"><b>{m.name}</b> <span class="dim text">{m.address}</span></span><span class="mono dim">{new Date(m.at * 1000).toLocaleString('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })}</span></div>
    {sum ? <div class="note" style="box-shadow:inset 2px 0 var(--ion);margin-top:16px"><div class="grow text">{sum}</div></div> : m.text.length > 500 && <Button kind="plain" icon="bolt" busy={busy === 'sum'} style="margin-top:10px;margin-left:-12px" onClick={() => run('sum', call('mail.sum_up', { uid: m.uid, box: m.box }).then(tell))}>Sum it up</Button>}
    <Text text={m.text || 'This mail has no text.'} />{!!m.files.length && <div class="files">{m.files.map(f => <span class="file" key={f}><Icon name="file" /><span class="cut">{f}</span></span>)}</div>}</div>
    {!post.value?.draft && <form class="command answer" onSubmit={e => { e.preventDefault(); run('answer', call('mail.answer', { uid: m.uid, box: m.box, wish }).then(() => write(''))) }}><input placeholder="What should the answer say?" aria-label="What should the answer say?" value={wish} onInput={e => write(e.currentTarget.value)} /><Button kind="main" type="submit" busy={busy === 'answer'} disabled={!live.value.chatOn}>{busy === 'answer' ? 'Writing' : 'Draft it'}</Button></form>}</div>
}
export function Mail() {
  const p = post.value, l = list.value, [busy, wait] = useState(false)
  useEffect(() => { loadPost().then(() => { if (post.value?.address) load() }) }, [])
  if (!p) return <div class="page" />
  if (!p.address) return <Connect />
  const read = (h: Head) => { letter.value = { ...h, to: '', text: '' }; list.value = (list.value ?? []).map(x => x.uid === h.uid ? { ...x, unread: false } : x); call<Letter>('mail.open', { uid: h.uid, box: h.box }).then(m => { if (letter.value?.uid === h.uid) letter.value = { ...h, ...m, box: h.box } }).catch(complain) }
  const compose = () => ask({ title: 'New mail', text: 'Say what it is about, he writes it.', yes: 'Write it', fields: [{ key: 'to', label: 'To', placeholder: 'name@example.com' }, { key: 'wish', label: 'What should it say?', area: true }], done: v => v.wish.trim() && call('mail.write_new', { wish: v.wish, to: v.to }).catch(complain) })
  return <div class="page post"><div class="letters"><div class="posthead"><div class="row"><h1 class="grow">Mail</h1><IconButton icon="again" label="Look again" onClick={load} /><IconButton icon="edit" label="New mail" onClick={compose} /><IconButton icon="settings" label={p.address} onClick={() => ask({ title: 'Disconnect Gmail?', text: p.address + '. The saved password is deleted from this PC. Your mail stays as it is.', yes: 'Disconnect', done: () => call('mail.disconnect').then(s => { post.value = s; list.value = null; letter.value = null }).catch(complain) })} /></div>
    <input class="field" placeholder="Search all mail" aria-label="Search mail" value={query.value} onInput={e => { query.value = e.currentTarget.value }} onKeyDown={e => e.key === 'Enter' && load()} />
    <Segments label="Folder" options={[['inbox', 'Inbox'], ['starred', 'Starred'], ['sent', 'Sent'], ['all', 'All']]} value={box.value} change={b => { box.value = b; list.value = null; load() }} />
    {box.value === 'inbox' && p.unread > 0 && (news.value ? <div class="note" style="box-shadow:inset 2px 0 var(--ion)"><div class="grow text">{news.value}</div><IconButton icon="x" label="Close" onClick={() => { news.value = '' }} /></div> : <Button icon="bolt" busy={busy} disabled={!live.value.chatOn} onClick={() => { wait(true); call('mail.sum_up').then(t => { news.value = t }).catch(complain).finally(() => wait(false)) }}>{busy ? 'Reading' : `Sum up ${p.unread} unread`}</Button>)}</div>
    <div class="heads">{trouble.value && <Trouble problem={trouble.value} retry={load} />}{l === null && <div class="row soft" style="padding:18px 14px"><i class="spin" />Fetching your mail</div>}
      {l?.map(h => <button type="button" class={'head1 ' + (h.unread ? 'new' : '')} key={h.uid} aria-current={letter.value?.uid === h.uid} onClick={() => read(h)}><span class="row" style="gap:8px"><span class="cut grow who">{h.name}</span><span class="mono dim">{when(h.at)}</span></span><span class="cut sub">{h.subject}</span><span class="cut dim start">{h.start}</span></button>)}
      {l && !l.length && !trouble.value && <Empty title="Nothing here" />}</div></div>
    <Reader />{p.draft && <Composer d={p.draft} />}</div>
}
