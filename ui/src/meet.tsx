// Getting to know each other: one question at a time. Beside it particles take the shape of what the answer is about.
// Asked in the setup before anything is installed, and in the app whenever the owner opens it again.
import { signal } from '@preact/signals'
import { useEffect, useRef, useState } from 'preact/hooks'
import { call } from './bridge'
import { Morph } from './morph'
import { Button, complain, IconButton, Switch } from './ui'

type A = Record<string, any>
/** true: all questions. access: only what he may look into. */
export const meeting = signal<boolean | 'access'>(false)
const DAY = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'], MONTH = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']
const DOES: [string, string, string][] = [['school', 'School', 'school-desk'], ['university', 'University', 'books'], ['work', 'Work', 'office-desk'], ['both', 'Studies and work', 'bookshelf'], ['own', 'My own business', 'cash-register'], ['free', 'None of these', 'sofa']]
const FOOD: [string, string][] = [['Burgers', 'burger'], ['Steak', 'steak'], ['Stew and soup', 'bowl-of-stew'], ['Vegetables', 'carrot'], ['Fruit', 'apple'], ['Pastries', 'croissant'], ['Cake', 'carrot-cake'], ['Cheese', 'cheese'], ['Tea', 'tea-set'], ['Avocado', 'avocado']]
const LIKES: [string, string][] = [['Games', 'knight'], ['Programming', 'laptop'], ['Music', 'ukulele'], ['Films and series', 'television'], ['Football', 'football'], ['Baseball', 'baseball'], ['Books', 'books'], ['Space', 'saturn'], ['Science', 'atom'], ['Biology', 'dna'], ['Photography', 'camera'], ['Cars', 'car'], ['Nature', 'forest'], ['Animals', 'fox'], ['Cooking', 'cooking-pot'], ['History', 'castle'], ['Fantasy', 'wizard'], ['Travel', 'suitcase'], ['Building things', 'hammer'], ['Design', 'modern-armchair']]
const MUSIC: [string, string][] = [['Pop', 'boombox'], ['Rock', 'ukulele'], ['Hip-hop', 'cassette-player'], ['Electronic', 'wave'], ['Classical', 'marble-bust'], ['Soundtracks', 'television'], ['Calm music', 'burning-candle'], ['Phonk', 'covered-car'], ['Jazz', 'wine-bottles']]
const last = (list: [string, string][], chosen: string[] | undefined, none: string) => list.find(l => l[0] === chosen?.[chosen.length - 1])?.[1] ?? none
const does = (a: A) => ['school', 'university', 'work', 'both', 'own'].includes(a.days)
const place = (a: A) => ({ school: 'school', university: 'university', both: 'your studies and work' } as any)[a.days] ?? 'work'

interface Ask { id: string; title: (a: A) => string; about: (a: A) => string; when?: (a: A) => boolean; model: (a: A) => string; body: (a: A, set: (change: A | ((now: A) => A)) => void) => any }
const Text = ({ a, set, id, hint, big, rows }: { a: A; set: (c: A) => void; id: string; hint: string; big?: boolean; rows?: number }) => rows ? <textarea class="field" rows={rows} maxLength={300} value={a[id] ?? ''} placeholder={hint} aria-label={hint} style="font-size:16px" onInput={e => set({ [id]: e.currentTarget.value })} />
  : <input class="field" maxLength={120} value={a[id] ?? ''} placeholder={hint} aria-label={hint} style={big ? 'height:48px;font-size:17px' : 'height:42px'} onInput={e => set({ [id]: e.currentTarget.value })} />
const One = ({ a, set, id, options }: { a: A; set: (c: A) => void; id: string; options: [any, string][] }) => <div class="picks" role="radiogroup">{options.map(([k, n]) => <button type="button" role="radio" key={k} aria-checked={a[id] === k} onClick={() => set({ [id]: k })}>{n}</button>)}</div>
const Many = ({ a, set, id, options, more }: { a: A; set: (c: A) => void; id: string; options: string[]; more: string }) => { const now: string[] = a[id] ?? []; return <><div class="picks">{options.map(o => <button type="button" role="checkbox" key={o} aria-checked={now.includes(o)} onClick={() => set({ [id]: now.includes(o) ? now.filter(x => x !== o) : [...now, o] })}>{o}</button>)}</div><div style="margin-top:14px"><Text a={a} set={set} id={id + '_more'} hint={more} /></div></> }
const Time = ({ value, change, label }: { value: string; change: (v: string) => void; label: string }) => <label class="m-time"><span>{label}</span><input class="field mono" value={value} maxLength={5} placeholder="08:00" inputMode="numeric" aria-label={label} onInput={e => { const v = e.currentTarget.value.replace(/[^\d:]/g, ''); change(v) }} onBlur={e => { const m = e.currentTarget.value.match(/^(\d{1,2}):?(\d{2})?$/); change(m && +m[1] < 24 && +(m[2] ?? 0) < 60 ? m[1].padStart(2, '0') + ':' + (m[2] ?? '00') : '') }} /></label>
const MEALS = [[], ['13:00'], ['09:00', '18:00'], ['08:00', '13:00', '19:00'], ['08:00', '12:00', '16:00', '20:00'], ['07:30', '10:30', '13:00', '16:30', '20:00']]

const PLACES: [string, string][] = [['desktop', 'Desktop'], ['documents', 'Documents'], ['downloads', 'Downloads'], ['pictures', 'Pictures'], ['music', 'Music'], ['videos', 'Videos']]
const ACCESS: Ask = {
  id: 'access', title: () => 'What may I see on this PC?', about: () => 'Then I find files, folders and archives for you, by name or by what is in them, and work with them. It all stays on this PC. Files with passwords or keys are never read.',
  model: a => a.access === 'none' ? 'desk-lamp' : 'bookshelf',
  body: (a, set) => {
    const places: string[] = a.places ?? PLACES.map(p => p[0]), turn = (p: string) => set({ places: places.includes(p) ? places.filter(x => x !== p) : [...places, p] })
    return <><One a={a} set={set} id="access" options={[['all', 'Everything on this PC'], ['some', 'Only folders I choose'], ['none', 'Nothing for now']]} />
      {a.access === 'some' && <div class="picks" style="margin-top:14px">{[...PLACES, ...places.filter(p => !PLACES.some(x => x[0] === p)).map(p => [p, p.split('\\').pop() || p] as [string, string])].map(([k, n]) => <button type="button" role="checkbox" key={k} title={k} aria-checked={places.includes(k)} onClick={() => turn(k)}>{n}</button>)}
        <button type="button" onClick={() => call('app.folder_pick').then(p => p && !places.includes(p) && set({ places: [...places, p] })).catch(complain)}>Another folder</button></div>}
      {a.access && a.access !== 'none' && <div class="row" style="margin-top:20px"><Switch label="Change files without asking" on={a.changes !== 'ask'} change={v => set({ changes: v ? 'always' : 'ask' })} /><span class="soft">I may also create, change and move files there without asking. Everything can be taken back</span></div>}
      {a.access === 'none' && <p class="dim" style="margin-top:16px">I ask each time I need a folder, and you allow it once or always.</p>}</>
  },
}
const ASKS: Ask[] = [
  { id: 'name', title: () => 'What should I call you?', about: () => 'I would like to know who I am working for. Everything you tell me stays on this PC.', model: () => 'earth', body: (a, set) => <Text a={a} set={set} id="name" hint="Your name" big /> },
  ACCESS,
  { id: 'birthday', title: a => a.name?.trim() ? `When is your birthday, ${a.name.trim()}?` : 'When is your birthday?', about: () => 'So that I do not forget it.', model: a => a.birthday?.day && a.birthday?.month ? 'carrot-cake' : 'burning-candle', body: (a, set) => { const b = a.birthday ?? {}; return <div class="row" style="gap:10px"><select class="field" style="width:96px" aria-label="Day" value={b.day ?? ''} onChange={e => { const day = +e.currentTarget.value; set(n => ({ birthday: { ...n.birthday, day } })) }}><option value="">Day</option>{[...Array(31)].map((_, i) => <option key={i} value={i + 1}>{i + 1}</option>)}</select><select class="field" style="width:190px" aria-label="Month" value={b.month ?? ''} onChange={e => { const month = +e.currentTarget.value; set(n => ({ birthday: { ...n.birthday, month } })) }}><option value="">Month</option>{MONTH.map((m, i) => <option key={m} value={i + 1}>{m}</option>)}</select></div> } },
  { id: 'days', title: () => 'What fills your days?', about: () => 'It tells me when you have time and when you do not.', model: a => DOES.find(d => d[0] === a.days)?.[2] ?? 'pocket-watch', body: (a, set) => <One a={a} set={set} id="days" options={DOES.map(d => [d[0], d[1]])} /> },
  { id: 'what', when: does, title: a => a.days === 'school' ? 'Which class or subjects?' : a.days === 'university' ? 'What do you study?' : a.days === 'both' ? 'What do you study, and what is your work?' : 'What do you do there?', about: () => 'A few words are enough.', model: a => ({ school: 'chalkboard', university: 'encyclopedia', both: 'laptop', own: 'laptop' } as any)[a.days] ?? 'desk-lamp', body: (a, set) => <Text a={a} set={set} id="what" hint={a.days === 'school' ? 'Class 11, maths and physics' : a.days === 'university' ? 'Computer science, second year' : 'Designer in a small studio'} big /> },
  { id: 'when', when: does, title: a => `When are you at ${place(a)}?`, about: () => 'I put it into your calendar and plan around it.', model: () => 'wall-clock', body: (a, set) => { const w = { days: [0, 1, 2, 3, 4], start: '09:00', end: a.days === 'school' ? '14:00' : '17:00', ...a.when }, edit = (c: A) => set(n => ({ when: { ...w, ...n.when, ...c } })); return <><div class="picks days">{DAY.map((d, i) => <button type="button" role="checkbox" key={d} aria-checked={w.days.includes(i)} onClick={() => edit({ days: w.days.includes(i) ? w.days.filter((x: number) => x !== i) : [...w.days, i] })}>{d}</button>)}</div><div class="row" style="gap:22px;margin-top:18px"><Time label="From" value={w.start} change={v => edit({ start: v })} /><Time label="Until" value={w.end} change={v => edit({ end: v })} /></div></> } },
  { id: 'way', when: does, title: () => 'How long is the way there?', about: () => 'I can remind you in time to leave.', model: a => +a.way >= 60 ? 'suitcase' : +a.way ? 'station-wagon' : 'house-plant', body: (a, set) => <One a={a} set={set} id="way" options={[['0', 'I am at home'], ['10', '10 minutes'], ['20', '20 minutes'], ['30', 'Half an hour'], ['45', '45 minutes'], ['60', 'An hour or more']]} /> },
  { id: 'sleep', title: () => 'When do you get up, and when do you sleep?', about: () => 'On a normal day.', model: () => 'alarm-clock', body: (a, set) => <div class="row" style="gap:22px"><Time label="Up at" value={a.wake ?? ''} change={v => set({ wake: v })} /><Time label="Asleep by" value={a.sleep ?? ''} change={v => set({ sleep: v })} /></div> },
  { id: 'meals', title: () => 'How many times a day do you eat?', about: () => 'Day plans leave room for it.', model: a => ({ 1: 'plate', 2: 'croissant', 3: 'dinner-plate', 4: 'restaurant-table', 5: 'feast-table' } as any)[a.meals] ?? 'dinner-plate', body: (a, set) => { const n = +a.meals || 0, t: string[] = a.mealtimes ?? []; return <><One a={a} set={c => set({ ...c, mealtimes: MEALS[c.meals] })} id="meals" options={[[1, 'Once'], [2, 'Twice'], [3, 'Three times'], [4, 'Four times'], [5, 'Five or more']]} />{n > 0 && <div class="row enter" style="gap:16px;margin-top:20px;flex-wrap:wrap">{MEALS[n].map((_, i) => <Time key={n + ' ' + i} label={`Meal ${i + 1}`} value={t[i] ?? ''} change={v => set({ mealtimes: MEALS[n].map((d, k) => k === i ? v : t[k] ?? d) })} />)}</div>}</> } },
  { id: 'food', title: () => 'What do you like to eat?', about: () => 'Choose as many as you like.', model: a => last(FOOD, a.food, 'burger'), body: (a, set) => <Many a={a} set={set} id="food" options={FOOD.map(f => f[0])} more="Anything else, separated by commas" /> },
  { id: 'avoid', title: () => 'Is there anything you do not eat?', about: () => 'For example meat, nuts or milk.', model: () => 'fridge', body: (a, set) => <Text a={a} set={set} id="avoid" hint="Leave it empty if you eat everything" big /> },
  { id: 'likes', title: () => 'What do you enjoy?', about: () => 'Choose as many as you like.', model: a => last(LIKES, a.likes, 'star'), body: (a, set) => <Many a={a} set={set} id="likes" options={LIKES.map(l => l[0])} more="Anything else, separated by commas" /> },
  { id: 'games', title: () => 'What do you mostly do on this PC?', about: () => 'Games, programs, projects. The more exact, the better I understand you.', model: () => 'laptop', body: (a, set) => <Text a={a} set={set} id="games" hint="I play Deadlock with friends and build a game in Roblox Studio" rows={3} /> },
  { id: 'music', title: () => 'Which music do you like?', about: () => 'I will learn the rest from what you play.', model: a => last(MUSIC, a.music, 'boombox'), body: (a, set) => <Many a={a} set={set} id="music" options={MUSIC.map(m => m[0])} more="Artists or styles, separated by commas" /> },
  { id: 'people', title: () => 'Who matters to you?', about: () => 'People and pets I should know by name.', model: () => 'heart', body: (a, set) => <Text a={a} set={set} id="people" hint="My sister Anna, my best friend Max, our cat Luna" rows={3} /> },
  { id: 'goal', title: () => 'What would you like to achieve?', about: () => 'This year, or in general.', model: () => 'target', body: (a, set) => <Text a={a} set={set} id="goal" hint="Finish my game and get fitter" rows={3} /> },
  { id: 'style', title: () => 'How should I talk to you?', about: () => 'You can always tell me otherwise.', model: a => ({ short: 'arrow', warm: 'fire-pit', thorough: 'encyclopedia' } as any)[a.style] ?? 'megaphone', body: (a, set) => <One a={a} set={set} id="style" options={[['short', 'Short and dry'], ['warm', 'Warm and chatty'], ['thorough', 'Thorough, with reasons']]} /> },
]

/** onDone is called when the answers are kept or put off. first: before the installation, where he is still unknown. */
export function Meet({ onDone, first, only }: { onDone: (kept: boolean) => void; first?: boolean; only?: boolean }) {
  const [a, fill] = useState<A | null>(null), [at, go] = useState(0), [read, tell] = useState<{ id: string; text: string; more: string }[] | null>(null), [gone, drop] = useState<string[]>([]), [busy, wait] = useState(false), form = useRef<HTMLFormElement>(null)
  useEffect(() => { call('app.you').then(r => { fill(r.answers); drop(r.dropped ?? []) }).catch(() => fill({})) }, [])
  useEffect(() => { form.current?.querySelector<HTMLElement>('input.field,textarea')?.focus({ preventScroll: true }) }, [at, !a])
  if (!a) return null
  const asks = only ? [ACCESS] : ASKS.filter(q => !q.when || q.when(a)), end = at >= asks.length, q = asks[Math.min(at, asks.length - 1)], set = (change: A | ((now: A) => A)) => fill(now => ({ ...now, ...(typeof change === 'function' ? change(now!) : change) }))
  const move = (to: number, answers = a) => {
    call('app.you_keep', { answers, dropped: gone }).catch(complain)
    if (to >= asks.length) call('app.you_read', { answers }).then(tell).catch(complain)
    go(Math.max(0, to))
  }
  const allow = () => { wait(true); call('app.access', { answers: a }).then(() => onDone(true)).catch(p => { complain(p); wait(false) }) }
  // What stands there as a suggestion counts as soon as they go on, but not when they skip.
  const next = () => { const full = q.id === 'when' ? { ...a, when: { days: [0, 1, 2, 3, 4], start: '09:00', end: a.days === 'school' ? '14:00' : '17:00', ...a.when } } : a; fill(full); move(at + 1, full) }
  const skip = () => { const less = { ...a }; for (const k of q.id === 'access' ? ['access', 'places', 'changes'] : q.id === 'sleep' ? ['wake', 'sleep'] : q.id === 'meals' ? ['meals', 'mealtimes'] : [q.id, q.id + '_more']) delete less[k]; fill(less); move(at + 1, less) }
  const finish = () => { wait(true); call('app.you_keep', { answers: a, done: true, dropped: gone }).then(() => onDone(true)).catch(p => { complain(p); wait(false) }) }
  const later = () => call('app.you_later').catch(() => { }).then(() => onDone(false))
  const model = end ? 'solar-system' : q.model(a), kept = read?.filter(f => !gone.includes(f.id)) ?? []
  return <div class="meet"><div class="m-show"><Morph id={model} /></div>
    <form ref={form} class="m-talk" onSubmit={e => { e.preventDefault(); only ? a.access && allow() : end ? finish() : next() }}>
      <div class="row m-far"><div class="m-line" role="progressbar" aria-valuemin={0} aria-valuemax={asks.length} aria-valuenow={at}><i style={{ width: 100 * at / asks.length + '%' }} /></div><small class="mono">{end || only ? '' : `${at + 1} / ${asks.length}`}</small></div>
      <div key={at} class="m-ask"><h1 class="enter">{end ? kept.length ? 'Did I get that right?' : 'Then we talk later.' : q.title(a)}</h1><p class="enter" style="--i:1">{end ? kept.length ? 'This is what I will remember. Take out what I should not keep.' : 'You can answer these questions at any time on the Memory page.' : q.about(a)}</p>
        <div class="m-body enter" style="--i:2">{end ? !read ? <div class="row soft"><i class="spin" />Thinking it over</div> : <div class="facts2">{kept.map(f => <div key={f.id}><div class="grow">{f.text}{f.more && <small>{f.more}</small>}</div><IconButton icon="x" label="Do not keep this" onClick={() => drop([...gone, f.id])} /></div>)}{gone.length > 0 && read.some(f => gone.includes(f.id)) && <button type="button" class="link" onClick={() => drop([])}>Bring back what I took out</button>}</div> : q.body(a, set)}</div></div>
      <div class="m-acts">{at > 0 && <Button kind="plain" big onClick={() => { tell(null); go(at - 1) }}>Back</Button>}<Button kind="main" big type="submit" busy={busy}>{only ? 'Allow this' : end ? first ? 'Continue' : 'Remember this' : 'Continue'}</Button>{!end && !only && <Button kind="plain" onClick={skip}>Skip this one</Button>}<span class="grow" />{!end && <Button kind="plain" onClick={later}>{first ? 'Skip all' : 'Not now'}</Button>}</div>
    </form></div>
}
