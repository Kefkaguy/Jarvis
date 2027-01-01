// What can be done with keys, and which keys do it. The owner's own choice lies in one setting for the page and for all programs together.
import { computed } from '@preact/signals'
import { prefs } from './store'
export interface Action { id: string; name: string; keys: string; everywhere?: boolean }
export const ACTIONS: Action[] = [
  { id: 'palette', name: 'Search pages and commands', keys: 'Ctrl+K' }, { id: 'new', name: 'New conversation', keys: 'Ctrl+N' }, { id: 'mic', name: 'Microphone on or off', keys: 'Ctrl+M' }, { id: 'panels', name: 'Close or open the side panels', keys: 'Ctrl+B' },
  { id: 'side', name: 'Close what is open on the right', keys: 'Ctrl+J' }, { id: 'settings', name: 'Settings', keys: 'Ctrl+,' },
  { id: 'talk', name: 'Talk to Jarvis', keys: 'Ctrl+Alt+J', everywhere: true }, { id: 'show', name: 'Open or hide the window', keys: 'Ctrl+Alt+O', everywhere: true }, { id: 'hud', name: 'Desktop panel on or off', keys: 'Ctrl+Alt+H', everywhere: true },
  { id: 'compact', name: 'Small window on or off', keys: 'Ctrl+Alt+K', everywhere: true }, { id: 'screen', name: 'Window to the next screen', keys: 'Ctrl+Alt+N', everywhere: true }]
export const chosen = computed<Record<string, string>>(() => { let mine = {}; try { mine = JSON.parse(prefs.value.keys || '{}') } catch { /* then the usual ones */ } return { ...Object.fromEntries(ACTIONS.map(a => [a.id, a.keys])), ...mine } })
const SAID: Record<string, string> = { ' ': 'Space', ArrowLeft: 'Left', ArrowRight: 'Right', ArrowUp: 'Up', ArrowDown: 'Down', Escape: 'Escape' }
/** “Ctrl+Shift+K” for what is held down, or nothing while only Ctrl and the like are. By place on the keyboard, so that it works in every language. */
export function held(e: KeyboardEvent) {
  if (['Control', 'Shift', 'Alt', 'Meta', 'AltGraph', 'Dead'].includes(e.key)) return ''
  const key = e.code.startsWith('Key') ? e.code.slice(3) : e.code.startsWith('Digit') ? e.code.slice(5) : e.code === 'Comma' ? ',' : SAID[e.key] ?? (e.key.length === 1 ? e.key.toUpperCase() : e.key)
  return [e.ctrlKey && 'Ctrl', e.altKey && 'Alt', e.shiftKey && 'Shift', e.metaKey && 'Win', key].filter(Boolean).join('+')
}
export const pressed = (e: KeyboardEvent) => { const now = held(e); return now ? ACTIONS.find(a => !a.everywhere && chosen.value[a.id] === now)?.id : undefined }
export const written = (keys: string) => keys.split('+').join(' ')
