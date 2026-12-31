// One message, the same on the command page and in a conversation.
import { useState } from 'preact/hooks'
import { call } from './bridge'
import { Card } from './cards'
import { Markdown } from './markdown'
import { copy, Message } from './store'
import { complain, Icon, IconButton } from './ui'

export interface Source { number: number; title: string; url: string; site: string; date: string }
const visit = (address: string) => call('app.browse', { address }).catch(complain)

function Sources({ list }: { list: Source[] }) {
  const [all, open] = useState(false), shown = all ? list : list.slice(0, 4)
  return <div class="sources"><span class="dim">Sources</span>{shown.map(s => <button type="button" key={s.number} title={s.title + (s.date ? '\n' + s.date : '')} onClick={() => visit(s.url)}><span class="mono">{s.number}</span><span class="cut">{s.site}</span></button>)}
    {list.length > shown.length && <button type="button" onClick={() => open(true)}>{list.length - shown.length} more</button>}</div>
}
function Seen({ list }: { list: any[] }) {
  return <details class="seen"><summary>What he could see</summary>{list.map((s, i) => <div key={i}>{s.name ? <p>Name: {s.name}</p> : <p>No name can be read in it.</p>}{s.visible_text && <p>Text: {s.visible_text}</p>}<p>{s.shows}</p>{s.style && <p>{s.style}</p>}</div>)}</details>
}
export function Said({ m, last, busy, again }: { m: Message; last: boolean; busy: boolean; again?: () => void }) {
  if (m.role === 'user') return <div class="said you">{!!m.files.length && <div class="files">{m.files.map(f => <span class="file" key={f.name}><Icon name={f.kind === 'picture' ? 'image' : 'file'} /><span class="cut">{f.name}</span></span>)}</div>}{m.body && <div class="body text">{m.body}</div>}</div>
  const f = m.facts
  return <div class={'said ' + (last ? 'last' : '')}><div class="md"><Markdown text={m.body} sources={f.sources} /></div>
    {f.card && <Card c={f.card} used={!last && f.card.type === 'questions'} />}{f.steps?.length > 1 && <details class="seen"><summary>{f.steps.length} steps</summary><ol style="margin:8px 0 0;padding-left:20px;color:var(--silver)">{f.steps.map((s: string, i: number) => <li key={i}>{s}</li>)}</ol></details>}
    {!!f.sources?.length && <Sources list={f.sources} />}{!!f.seen?.length && <Seen list={f.seen} />}
    <div class="under"><IconButton icon="copy" label="Copy answer" onClick={() => copy(m.body)} /><IconButton icon="speak" label="Read aloud" onClick={() => call('app.read', { text: m.body }).catch(complain)} />
      {again && last && !busy && !f.deed && !f.spoken && <IconButton icon="again" label="Answer again" onClick={again} />}
      <span class="mono">{[f.stopped && 'Stopped', f.cut && 'Cut at the length limit', f.rate && `${f.rate} tokens/s`].filter(Boolean).join('  ·  ')}</span></div></div>
}
/** The answer that is being written, or what he does before he can write it. */
export const Writing = ({ words, step }: { words: string; step?: string }) => <div class="said">{words ? <div class="md"><Markdown text={words} /><span class="caret" /></div> : <div class="row soft step" key={step}><i class="spin" /><span class="cut">{step || 'Thinking'}</span></div>}</div>
