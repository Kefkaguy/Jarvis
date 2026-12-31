// What the interface knows. Python is the source, this is only its latest word.
import { batch, computed, signal } from '@preact/signals'
import { call, on, Problem } from './bridge'
import type { Phase } from './core'
import { complain, toast } from './ui'

export interface Live {
  title: string; line: string; wake: 'on' | 'off' | 'starting'; phase: Phase; level: number; bands: number[]; progress: number
  track: string; artist: string; position: number; duration: number; volume: number; play: string; saved: boolean; video: boolean
  count: number; status: string; loading: string; timing: string; context: string; suspended?: boolean; ready: boolean
  model: string; chatOn: boolean; task: string
}
export type Row = [title: string, sub: string, label?: string, key?: string, arg?: any, disabled?: boolean]
export interface Memory { graph: Record<string, string[]>; pages: Record<string, Row[]>; name: string; activities: string[] }
export interface Prefs { [key: string]: any }
export interface Job { id: string; state: string; done: number; size: number; speed: number; left: number | null; checked: number; steps: [number, number] | null; error: string; hint: string; detail: string }
export interface Install { jobs: Job[]; size: number; done: number; speed: number; finished: number; count: number; left: number | null; progress: number; busy: boolean; failed: string[]; paused: boolean }
export interface Part { id: string; name: string; category: string; purpose: string; version: string; size: number; space: number; required: boolean; licence: string; needs: string; personal: boolean; installed: boolean; fresh?: boolean; state: string; place: string; active: boolean; removable: boolean }
export interface Overview { parts: Part[]; categories: string[]; unfinished: string[]; options: any; install: Install; complete: boolean }
export interface ChatHead { id: string; title: string; used: number; last: string }
export interface Message { id: string; role: 'user' | 'assistant'; body: string; files: { name: string; kind: string; size?: number }[]; facts: any; at: number }

const nothing: Live = { title: 'Starting', line: '', wake: 'off', phase: 'loading', level: 0, bands: [], progress: 0, track: '', artist: '', position: 0, duration: 0, volume: 48, play: 'Play', saved: false, video: false, count: 0, status: '', loading: '', timing: '', context: '', ready: false, model: '', chatOn: true, task: '' }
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
}
export async function show(chat: string | null) {
  openChat.value = chat; messages.value = []; chatTrouble.value = null; page.value = 'chat'
  if (chat) await call('chats.open', { chat }).then(c => { if (openChat.value === chat) { messages.value = c.messages; if (c.busy && writing.value[chat] === undefined) writing.value = { ...writing.value, [chat]: '' } } }).catch(p => { complain(p); openChat.value = null })
}
export const copy = (text: string, what = 'Copied') => call('app.copy', { text }).then(() => toast(what)).catch(complain)

on('state', s => { live.value = { ...live.value, ...s } })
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
  if (e.kind === 'words') { words[e.chat] = (words[e.chat] ?? '') + e.text; writing.value = words; return }
  if (e.kind === 'deed') { delete words[e.chat]; writing.value = words; return }
  delete words[e.chat]
  batch(() => {
    writing.value = words
    if (e.chat === openChat.value) {
      if (e.message) messages.value = [...messages.value, { id: e.message, role: 'assistant', body: e.body, files: [], facts: e.facts, at: Date.now() / 1000 }]
      if (e.problem) chatTrouble.value = { chat: e.chat, problem: e.problem }
    } else if (e.message && page.value !== 'chat') toast('Jarvis answered', e.body.slice(0, 90))
  })
  loadHeads()
})
