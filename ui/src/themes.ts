// The looks of the interface. A theme is only a set of colours, every rule in style.css is written with their names.
import type { Core } from './core'
export interface Theme { id: string; name: string; light?: boolean; colours: Record<string, string> }
const dark = (void_: string, obsidian: string, graphite: string, slate: string, steel: string, ion: string, more: Record<string, string> = {}) => ({ void: void_, obsidian, graphite, slate, steel, card: graphite, pit: obsidian, ion, ...more })
export const THEMES: Theme[] = [
  { id: 'void', name: 'Void', colours: {} },
  { id: 'ember', name: 'Ember', colours: dark('#0a0706', '#0f0b09', '#16100d', '#1f1713', '#2d221c', '#ff9a57', { bone: '#f3ece6', silver: '#b8aaa0', ash: '#85776d', 'ion-bg': '#24160d', 'on-ion': '#1c0d04' }) },
  { id: 'moss', name: 'Moss', colours: dark('#060908', '#0a0e0c', '#101613', '#17201b', '#223029', '#7ddba0', { bone: '#eaf1ec', silver: '#a5b3aa', ash: '#72827a', 'ion-bg': '#0f2018', 'on-ion': '#04140b' }) },
  { id: 'dusk', name: 'Dusk', colours: dark('#08070d', '#0d0b14', '#14111d', '#1c1829', '#2a243b', '#b59cff', { bone: '#efecf6', silver: '#afa8c0', ash: '#7c7590', 'ion-bg': '#1c1630', 'on-ion': '#0f0920' }) },
  { id: 'contrast', name: 'High contrast', colours: dark('#000', '#000', '#0a0a0a', '#151515', '#2b2b2b', '#4fd8ff', { bone: '#fff', silver: '#e4e6e8', ash: '#b9bec4', edge: '#ffffff55', edge2: '#ffffff80' }) },
  { id: 'paper', name: 'Paper', light: true, colours: { void: '#efeee9', obsidian: '#f4f3ef', graphite: '#fbfaf7', slate: '#f1f0ea', steel: '#dcdad1', card: '#fbfaf7', pit: '#f4f3ef', lift: '#171a1f', bone: '#191c20', silver: '#474d55', ash: '#6b7178', ion: '#0a6fb5', amber: '#a8590b', coral: '#b93a28', ink: '#fdfdfb',
    'on-ion': '#fff', good: '#1e7446', 'good-bg': '#dcefe2', 'bad-bg': '#f6ddd7', 'warn-bg': '#f7ead8', 'ion-bg': '#dcebf6' } },
]
const NAMES = [...new Set(THEMES.flatMap(t => Object.keys(t.colours)))]
const rgb = (colour: string): [number, number, number] => { const c = document.createElement('canvas').getContext('2d')!; c.fillStyle = colour; const h = c.fillStyle as string; return [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16) / 255) as any }
/** Whether a colour is light enough to carry dark letters. */
const bright = (colour: string) => { const [r, g, b] = rgb(colour); return .2126 * r ** 2.2 + .7152 * g ** 2.2 + .0722 * b ** 2.2 > .28 }
export function wear(id: string, accent: string, core?: Core) {
  const t = THEMES.find(x => x.id === id) ?? THEMES[0], root = document.documentElement
  for (const n of NAMES) t.colours[n] ? root.style.setProperty('--' + n, t.colours[n]) : root.style.removeProperty('--' + n)
  if (/^#[0-9a-f]{6}$/i.test(accent)) { root.style.setProperty('--ion', accent); root.style.setProperty('--on-ion', bright(accent) ? '#0a0b0d' : '#fff') }
  root.classList.toggle('light', !!t.light); root.style.colorScheme = t.light ? 'light' : 'dark'
  core?.tint(rgb(getComputedStyle(root).getPropertyValue('--ion').trim() || '#58c0ff'))
}
/** The same as three shares, for a shader. */
export const shade = (name: string) => rgb(colour(name) || '#58c0ff')
/** What a canvas has to paint with. */
export const colour = (name: string) => getComputedStyle(document.documentElement).getPropertyValue('--' + name).trim()
