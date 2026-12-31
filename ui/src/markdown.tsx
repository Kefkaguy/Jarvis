// Markdown to elements. No raw HTML ever reaches the page, whatever a model writes.
import { ComponentChildren } from 'preact'
import { useState } from 'preact/hooks'
import { call } from './bridge'
import { IconButton } from './ui'

const WORDS = new Set(('and as assert async await break case catch class const continue def default del do elif else enum except export extends false finally fn for foreach from func function global if impl import in instanceof interface is lambda let local match mod mut namespace new nil none not null or package pass private protected pub public raise return self static struct super switch then this throw true try type typeof union until use using val var void while with yield echo end select insert update delete where create table join on order by group limit values into set').split(' '))
function colour(code: string, lang: string): ComponentChildren[] {
  const hash = /^(py|python|sh|bash|ps1|powershell|yaml|yml|toml|rb|ruby|r|ini|dockerfile)$/i.test(lang), dash = /^(lua|luau|sql|hs)$/i.test(lang)
  const rule = new RegExp(`(${hash ? '#[^\\n]*' : dash ? '--[^\\n]*' : '\\/\\/[^\\n]*|\\/\\*[\\s\\S]*?\\*\\/|<!--[\\s\\S]*?-->'})|("""[\\s\\S]*?"""|"(?:\\\\.|[^"\\\\\\n])*"|'(?:\\\\.|[^'\\\\\\n])*'|\`(?:\\\\.|[^\`\\\\])*\`)|(\\b\\d[\\w.]*\\b)|([A-Za-z_$][\\w$]*)`, 'g')
  const out: ComponentChildren[] = []
  let at = 0
  for (const m of code.matchAll(rule)) {
    const kind = m[1] ? 'c' : m[2] ? 's' : m[3] ? 'n' : WORDS.has(m[4].toLowerCase()) ? 'k' : ''
    if (!kind) continue
    if (m.index! > at) out.push(code.slice(at, m.index))
    out.push(<span class={kind}>{m[0]}</span>)
    at = m.index! + m[0].length
  }
  out.push(code.slice(at))
  return out
}
function Code({ text, lang }: { text: string; lang: string }) {
  const [done, set] = useState(false)
  const copy = () => call('app.copy', { text }).then(() => { set(true); setTimeout(() => set(false), 1400) })
  return <div class="code"><header><span class="mono grow">{lang || 'text'}</span><IconButton icon={done ? 'check' : 'copy'} label="Copy code" onClick={copy} /></header><pre><code>{lang && text.length < 20000 ? colour(text, lang) : text}</code></pre></div>
}
interface Cited { number: number; url: string; title: string }
let cited: Cited[] = []      // the sources of the text that is being drawn right now
function inline(text: string): ComponentChildren[] {
  const out: ComponentChildren[] = [], rule = /(`+)([\s\S]+?)\1|\*\*([\s\S]+?)\*\*|(?<![\w*])\*(?!\s)([^*\n]+?)\*(?!\w)|(?<!\w)_(?!\s)([^_\n]+?)_(?!\w)|~~([\s\S]+?)~~|\[([^\]]+)\]\((https?:\/\/[^\s)]+)[^)]*\)|(https?:\/\/[^\s<>)\]]+[^\s<>)\].,;:!?])|\s*\[(\d{1,2})\](?!\()/g
  let at = 0
  for (const m of text.matchAll(rule)) {
    if (m.index! > at) out.push(text.slice(at, m.index))
    const link = m[8] ?? m[9]
    if (m[10]) {
      const s = cited.find(c => c.number === +m[10])
      out.push(<button type="button" class="cite" disabled={!s} title={s?.title} onClick={() => s && call('app.browse', { address: s.url })}>{m[10]}</button>)
      at = m.index! + m[0].length; continue
    }
    out.push(m[2] ? <code>{m[2].trim()}</code> : m[3] ? <strong style="font-weight:600">{inline(m[3])}</strong> : m[4] || m[5] ? <em>{inline(m[4] ?? m[5])}</em> : m[6] ? <s>{inline(m[6])}</s>
      : <a role="link" tabIndex={0} title={link} onClick={() => call('app.browse', { address: link })} onKeyDown={e => e.key === 'Enter' && call('app.browse', { address: link })}>{m[7] ?? link}</a>)
    at = m.index! + m[0].length
  }
  out.push(text.slice(at))
  return out
}
const ITEM = /^(\s*)([-*+•]|\d{1,3}[.)])\s+(.*)$/
function blocks(lines: string[]): ComponentChildren[] {
  const out: ComponentChildren[] = []
  for (let i = 0; i < lines.length;) {
    const line = lines[i]
    if (!line.trim()) { i++; continue }
    const fence = /^\s*(```+|~~~+)\s*([\w+#.-]*)/.exec(line)
    if (fence) {
      const code: string[] = []
      for (i++; i < lines.length && !lines[i].trim().startsWith(fence[1]); i++) code.push(lines[i])
      i++; out.push(<Code text={code.join('\n')} lang={fence[2]} />); continue
    }
    const head = /^(#{1,6})\s+(.*?)\s*#*$/.exec(line)
    if (head) { const H = ('h' + Math.min(3, head[1].length)) as 'h1'; out.push(<H>{inline(head[2])}</H>); i++; continue }
    if (/^\s*([-*_])(\s*\1){2,}\s*$/.test(line)) { out.push(<hr />); i++; continue }
    if (/^\s*>/.test(line)) { const q: string[] = []; for (; i < lines.length && /^\s*>/.test(lines[i]); i++) q.push(lines[i].replace(/^\s*>\s?/, '')); out.push(<blockquote>{blocks(q)}</blockquote>); continue }
    if (line.includes('|') && /^\s*\|?[\s:|-]*-[\s:|-]*$/.test(lines[i + 1] ?? '') && lines[i + 1].includes('|')) {
      const cells = (s: string) => s.trim().replace(/^\||\|$/g, '').split(/(?<!\\)\|/).map(c => c.trim())
      const top = cells(line), rows: string[][] = []
      for (i += 2; i < lines.length && lines[i].includes('|'); i++) rows.push(cells(lines[i]))
      out.push(<div style="overflow-x:auto"><table><thead><tr>{top.map(c => <th>{inline(c)}</th>)}</tr></thead><tbody>{rows.map(r => <tr>{top.map((_, k) => <td>{inline(r[k] ?? '')}</td>)}</tr>)}</tbody></table></div>); continue
    }
    const first = ITEM.exec(line)
    if (first) {
      const deep = first[1].length, numbered = /\d/.test(first[2]), items: string[][] = []
      for (; i < lines.length; i++) {
        const m = ITEM.exec(lines[i])
        if (m && m[1].length <= deep + 1) { if (/\d/.test(m[2]) !== numbered) break; items.push([m[3]]) }
        else if (!lines[i].trim()) { const after = lines[i + 1] ?? ''; if (!/^\s{2,}\S/.test(after) && !ITEM.test(after)) break; items[items.length - 1].push('') }
        else if (/^\s{2,}/.test(lines[i])) items[items.length - 1].push(lines[i].replace(/^\s{1,4}/, ''))
        else break
      }
      const body = items.map(it => <li>{it.length === 1 ? inline(it[0]) : <>{inline(it[0])}{blocks(it.slice(1))}</>}</li>)
      out.push(numbered ? <ol start={parseInt(first[2])}>{body}</ol> : <ul>{body}</ul>); continue
    }
    const words: string[] = []
    for (; i < lines.length && lines[i].trim() && !/^\s*(```|~~~|>|#{1,6}\s)/.test(lines[i]) && !(words.length && ITEM.test(lines[i])); i++) words.push(lines[i])
    out.push(<p>{words.flatMap((w, k) => [...(k ? [/\s\s$/.test(words[k - 1]) ? <br /> : ' '] : []), ...inline(w.trim())])}</p>)
  }
  return out
}
export function Markdown({ text, sources }: { text: string; sources?: Cited[] }) {
  cited = sources ?? []
  return <>{blocks(text.replace(/\r/g, '').split('\n'))}</>
}
