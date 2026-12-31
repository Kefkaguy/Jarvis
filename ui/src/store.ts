// What the interface knows. Python is the source, this is only its latest word.
import { batch, computed, signal } from '@preact/signals'
import { call, on, Problem } from './bridge'
import type { Phase } from './core'
import { complain, toast } from './ui'

export interface Live {
  title: string; line: string; wake: 'on' | 'off' | 'starting'; phase: Phase; level: number; bands: number[]; progress: number
  track: string; artist: string; position: number; duration: number; volume: number; play: string; saved: boolean; video: boolean
  count: number; status: string; loading: string; timing: string; context: string; suspended?: boolean; ready: boolean
  model: string; chatOn: boolean; task: string; thread: string
}
export type Row = [title: string, sub: string, label?: string, key?: string, arg?: any, disabled?: boolean]
export interface Memory { graph: Record<string, string[]>; pages: Record<string, Row[]>; name: string; activities: string[] }
export interface Prefs { [key: string]: any }
export interface Job { id: string; state: string; done: number; size: number; speed: number; left: number | null; checked: number; steps: [number, number] | null; error: string; hint: string; detail: string }
export interface Install { jobs: Job[]; size: number; done: number; speed: number; finished: number; count: number; left: number | null; progress: number; busy: boolean; failed: string[]; paused: boolean }
export interface Part { id: string; name: string; category: string; purpose: string; version: string; size: number; space: number; required: boolean; fits: boolean; licence: string; needs: string; personal: boolean; installed: boolean; fresh?: boolean; state: string; place: string; active: boolean; removable: boolean }
export interface Overview { parts: Part[]; categories: string[]; unfinished: string[]; options: any; install: Install; complete: boolean }
export interface ChatHead { id: string; title: string; used: number; last: string }
export interface Message { id: string; role: 'user' | 'assistant'; body: string; files: { name: string; kind: string; size?: number }[]; facts: any; at: number }

const nothing: Live = { title: 'Starting', line: '', wake: 'off', phase: 'loading', level: 0, bands: [], progress: 0, track: '', artist: '', position: 0, duration: 0, volume: 48, play: 'Play', saved: false, video: false, count: 0, status: '', loading: '', timing: '', context: '', ready: false, model: '', chatOn: true, task: '', thread: '' }
export const live = signal<Live>(nothing)
export const memory = signal<Memory>({ graph: {}, pages: {}, name: '', activities: [] })
export const prefs = signal<Prefs>({})
export const install = signal<Install | null>(null)
export const overview = signal<Overview | null>(null)
export const system = signal<any>(null)
export const page = signal('home')
export const heads = signal<ChatHead[]>([])
export const openChat = signal<string | null>(null)
export const messages = signal<Message[]>([])
export const writing = signal<Record<string, string>>({})      // chat id: the words so far
export const steps = signal<Record<string, string>>({})        // chat id: what he does before he writes
export const talk = signal<{ chat: string; messages: Message[] }>({ chat: '', messages: [] })      // the conversation of the command page and the voice
export const taste = signal<any>(null)
export const chatTrouble = signal<{ chat: string; problem: Problem } | null>(null)
export const palette = signal(false)
export const width = signal(innerWidth)
addEventListener('resize', () => { width.value = innerWidth })
/** The page list shows words, or only icons in a small window or when closed. */
export const wide = computed(() => width.value > 1100 && prefs.value.rail !== false)
export const listed = computed(() => prefs.value.chatlist !== false)
export const quiet = computed(() => prefs.value.motion === false)

export const act = (key: string, arg: any = '') => call('app.action', { key, arg: String(arg) }).catch(complain)
export const set = (key: string, value: any) => { prefs.value = { ...prefs.value, [key]: value }; return call('app.set', { key, value }).then(p => { prefs.value = p }).catch(p => { complain(p); loadPrefs() }) }
export const loadPrefs = () => call('app.prefs').then(p => { prefs.value = p }).catch(complain)
export const loadParts = () => call<Overview>('models.overview').then(o => batch(() => { overview.value = o; install.value = o.install })).catch(complain)
export const loadHeads = (query = '') => call<ChatHead[]>('chats.list', { query }).then(h => { heads.value = h }).catch(complain)
export function go(to: string) {
  if (live.value.video) act('hideVideo')
  page.value = to
  if (to === 'memory' || to === 'home') act('refresh')
  if (to === 'chat' && (openChat.value || live.value.thread)) show(openChat.value || live.value.thread)       // what is being talked about now
}
export async function show(chat: string | null) {
  openChat.value = chat; messages.value = []; chatTrouble.value = null; page.value = 'chat'
  if (chat) await call('chats.open', { chat }).then(c => { if (openChat.value === chat) { messages.value = c.messages; if (c.busy && writing.value[chat] === undefined) writing.value = { ...writing.value, [chat]: '' } } }).catch(p => { complain(p); openChat.value = null })
}
/** The command page and the voice share one conversation. */
export async function loadTalk(chat = live.value.thread) {
  if (!chat) { talk.value = { chat: '', messages: [] }; return }
  await call('chats.open', { chat }).then(c => { talk.value = { chat, messages: c.messages.slice(-40) }; if (c.busy && writing.value[chat] === undefined) writing.value = { ...writing.value, [chat]: '' } }).catch(() => { talk.value = { chat: '', messages: [] } })
}
/** Something said with a button. It goes where the conversation is. */
export function tell(text: string) {
  if (page.value === 'chat' && openChat.value) {
    const chat = openChat.value
    call('chats.send', { text, chat, files: [], deeds: prefs.value.deeds !== false }).then(d => { if (!messages.value.some(m => m.id === d.message)) messages.value = [...messages.value, { id: d.message, role: 'user', body: text, files: [], facts: {}, at: Date.now() / 1000 }]; if (writing.value[chat] === undefined) writing.value = { ...writing.value, [chat]: '' } }).catch(complain)
  } else { page.value = 'home'; call('app.submit', { text }).then(r => { if (r?.chat) loadTalk(r.chat) }).catch(complain) }
}
export const loadTaste = () => call('app.taste').then(t => { taste.value = t }).catch(complain)
export const copy = (text: string, what = 'Copied') => call('app.copy', { text }).then(() => toast(what)).catch(complain)

on('state', s => { const was = live.value.thread; live.value = { ...live.value, ...s }; if (live.value.thread !== was) loadTalk() })
on('taste', t => { if (t.rest || !taste.value) loadTaste(); else taste.value = { ...taste.value, busy: true, ...t } })
on('library', m => { memory.value = m })
on('prefs', p => { prefs.value = p })
on('system', s => { system.value = s })
on('say', t => toast(t.title, t.text, t.bad))
let before = ''
on('install', (i: Install) => {
  install.value = i
  const states = i.jobs.map(j => j.id + j.state).join()
  if (states !== before) { before = states; if (overview.value) loadParts() }
})
on('chat', e => {
  const words = { ...writing.value }
  if (e.kind === 'step') { steps.value = { ...steps.value, [e.chat]: e.text }; if (words[e.chat] === undefined) { words[e.chat] = ''; writing.value = words }; return }
  if (e.kind === 'words') { words[e.chat] = (words[e.chat] ?? '') + e.text; writing.value = words; return }
  const said = (role: 'user' | 'assistant'): Message => ({ id: e.message, role, body: e.body, files: [], facts: e.facts ?? {}, at: Date.now() / 1000 })
  const put = (m: Message) => {
    const add = (list: Message[]) => list.some(x => x.id === m.id) ? list : [...list, m]
    if (e.chat === openChat.value) messages.value = add(messages.value)
    if (e.chat === talk.value.chat) talk.value = { chat: e.chat, messages: add(talk.value.messages) }
  }
  if (e.kind === 'facts') {      // something was added to a message that is there already
    const more = (l: Message[]) => l.map(m => m.id === e.message ? { ...m, facts: { ...m.facts, ...e.facts } } : m)
    messages.value = more(messages.value); talk.value = { ...talk.value, messages: more(talk.value.messages) }; return
  }
  if (e.kind === 'heard') { put(said('user')); loadHeads(); return }
  delete words[e.chat]
  const done = { ...steps.value }; delete done[e.chat]
  batch(() => {
    writing.value = words; steps.value = done
    if (e.kind === 'deed') return
    if (e.message) put(said('assistant'))
    if (e.problem && (e.chat === openChat.value || e.chat === live.value.thread)) chatTrouble.value = { chat: e.chat, problem: e.problem }
    const seen = (page.value === 'chat' && e.chat === openChat.value) || (page.value === 'home' && e.chat === live.value.thread)
    if (e.message && !seen && !e.facts?.spoken) toast('Jarvis answered', e.body.replace(/\s*\[\d{1,2}\]/g, '').slice(0, 90))
  })
  if (e.kind !== 'deed') loadHeads()
})
