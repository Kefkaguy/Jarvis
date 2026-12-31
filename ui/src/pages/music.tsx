import { signal } from '@preact/signals'
import { useEffect, useState } from 'preact/hooks'
import { call, on } from '../bridge'
import { clock } from '../format'
import { act, live, loadTaste, memory, taste } from '../store'
import { ask, Button, complain, Empty, Icon, IconButton, Over, Range, Segments, Switch, toast } from '../ui'

interface Catalogue { key: string; rows: [string, string, boolean][]; groups: [string, string][]; total: number; version: number }
const catalogue = signal<Catalogue | null>(null), queue = signal(false), importing = signal(''), importer = signal(false), connecting = signal<'' | 'spotify' | 'youtube'>('')
on('catalog', c => { catalogue.value = c })
on('importing', e => { importing.value = ['progress', 'busy'].includes(e.kind) ? e.message : ''; if (e.kind === 'done') { importer.value = false; toast(e.message, e.failed.length ? 'Some links could not be read.' : '', !!e.failed.length); act('library') } })

export function Player() {
  const s = live.value
  const [muted, mute] = useState(48)
  if (!s.track) return null
  const loading = s.play === 'Loading…'
  return <div class="player">
    <div class="row grow"><div class="grow"><div class="cut" title={s.track}>{s.track}</div><div class="cut dim" style="font-size:13px">{s.loading || s.artist}</div></div>
      <IconButton icon="heart" label={s.saved ? 'Remove from favourites' : 'Add to favourites'} aria-pressed={s.saved} fill={s.saved} onClick={() => act('save')} /><IconButton icon="no" label="Not for me" onClick={() => act('reject')} /></div>
    <div><div class="btns"><IconButton icon="back" label="Start again" onClick={() => act('restart')} /><button type="button" class="play" aria-label={s.play} title={s.play} disabled={loading} onClick={() => act('toggle')}>{loading ? <i class="spin" /> : s.play === 'Retry' ? <Icon name="again" /> : <Icon name={s.play === 'Pause' ? 'pause' : 'play'} fill={s.play === 'Play'} />}</button><IconButton icon="next" label="Next" onClick={() => act('next')} /></div>
      <div class="row mono dim" style="gap:10px;height:18px">{clock(s.position)}<Range label="Position" value={s.position} max={s.duration} change={v => act('seek', v)} style={{ flex: 1 }} />{clock(s.duration)}</div></div>
    <div class="row" style="justify-content:flex-end;gap:4px"><IconButton icon="video" label={s.video ? 'Hide video' : 'Show video'} aria-pressed={s.video} onClick={() => act('video')} /><IconButton icon="queue" label="Up next" aria-pressed={queue.value} onClick={() => { queue.value = !queue.value; if (queue.value) act('queue') }} />
      <IconButton icon={s.volume ? 'volume' : 'muted'} label={s.volume ? 'Mute' : 'Unmute'} onClick={() => { if (s.volume) mute(s.volume); act('volume', s.volume ? 0 : muted) }} /><Range label="Volume" value={s.volume} live={v => act('volume', v)} change={v => act('volume', v)} style={{ width: '92px' }} /></div>
  </div>
}
const play = (c: Catalogue, i: number) => act('select', c.version + ':' + i)
export function Queue() {
  const c = catalogue.value
  if (!queue.value) return null
  return <div class="drawer"><div class="row" style="margin-bottom:14px"><h2 class="grow">Up next</h2><IconButton icon="x" label="Close" onClick={() => { queue.value = false; act('dismiss') }} /></div>
    {c?.key === 'queue' && c.rows.length ? c.rows.map((r, i) => <button type="button" class="song" key={i} onClick={() => { play(c, i); queue.value = false }}><span class="mono dim" style="width:16px">{i + 1}</span><span class="grow"><span class="cut" style="display:block">{r[0]}</span><span class="cut dim" style="display:block;font-size:13px">{r[1]}</span></span></button>) : <Empty title="Nothing queued"><p>Radio adds songs while one plays.</p></Empty>}</div>
}
export function Importer() {
  const [text, write] = useState(''), [activity, choose] = useState('')
  if (!importer.value) return null
  const links = text.split(/\s+/).filter(Boolean)
  return <Over close={() => importer.value = false} label="Add playlists"><h2>Bring your playlists</h2><p>Paste public Spotify or YouTube playlist links, one or several.</p>
    <textarea class="field" style="margin-top:16px" rows={4} value={text} placeholder="https://open.spotify.com/playlist/…" onInput={e => write(e.currentTarget.value)} />
    <label>When do you listen to them?<select class="field" value={activity} onChange={e => choose(e.currentTarget.value)}><option value="">Any time</option>{memory.value.activities.filter(Boolean).map(a => <option key={a}>{a}</option>)}</select></label>
    {importing.value && <p class="row" style="margin-top:14px"><i class="spin" />{importing.value}</p>}
    <div class="acts"><Button kind="plain" onClick={() => importer.value = false}>Close</Button><Button kind="main" disabled={!links.length} busy={!!importing.value} onClick={() => act('batch', JSON.stringify(links.map(link => ({ link, activity }))))}>Add playlists</Button></div></Over>
}
const PLACES = {
  spotify: { name: 'Spotify', page: 'https://www.spotify.com/account/privacy/', button: 'Open Spotify privacy page', ask: 'Request your account data there. Spotify mails you a ZIP file, usually within a few days.', sign: 'connect', rule: 'Spotify’s rules do not let an app give what it reads through a sign-in to an AI' },
  youtube: { name: 'YouTube Music', page: 'https://takeout.google.com/settings/takeout/custom/youtube', button: 'Open Google Takeout', ask: 'Choose YouTube and YouTube Music, and JSON as the format of the history. Google sends a link to a ZIP file, often within an hour.', sign: 'youtube', rule: 'YouTube’s rules do not let an app work out a profile from what it reads through a sign-in' },
}
export function Connect() {
  const kind = connecting.value
  if (!kind) return null
  const p = PLACES[kind], close = () => connecting.value = ''
  return <Over close={close} label="Bring your music"><div class="row" style="margin-bottom:16px"><h2 class="grow" style="margin:0">Bring your music</h2><Segments label="Service" options={[['spotify', 'Spotify'], ['youtube', 'YouTube']]} value={kind} change={v => connecting.value = v} /></div>
    <p>Jarvis learns your taste from your own data export. It stays on this PC.</p>
    <ol class="ways"><li><div>{p.ask}</div><Button icon="out" onClick={() => call('app.browse', { address: p.page }).catch(complain)}>{p.button}</Button></li>
      <li><div>Choose the ZIP file here, just as it came. Songs, playlists and how often you listened are read, nothing else.</div><Button kind="main" icon="file" onClick={() => { close(); act('file') }}>Choose the file</Button></li></ol>
    <p style="margin-top:18px">Faster: <button type="button" class="ion" onClick={() => { close(); importer.value = true }}>paste links of public playlists</button>. He learns from those as well.</p>
    <p class="dim" style="font-size:13px;margin-top:12px">Signing in is possible too, for browsing and playing. {p.rule}, so those songs are left out of your taste. <button type="button" class="soft" style="text-decoration:underline" onClick={() => { close(); act(p.sign) }}>Sign in</button></p></Over>
}
/** What his library says about the listener. A mood plays from the library at once. */
function Taste() {
  const t = taste.value
  if (!t || (!t.songs && !t.busy && !t.waiting)) return null
  const left = t.waiting && t.whole > t.done
  return <section class="taste enter" style="--i:1"><div class="row"><h3 class="grow">Your taste</h3>{(t.busy || left) && <span class="row dim" style="font-size:13px;gap:9px">{t.busy && <i class="spin" />}{t.whole ? `${t.done} of ${t.whole} songs understood` : 'Getting to know your songs'}</span>}</div>
    {!!t.genres?.length && <div class="two"><div>{t.genres.slice(0, 5).map((g: any) => <div class="share" key={g.name}><span class="cut">{g.name}</span><span class="line"><i style={{ transform: `scaleX(${g.share / t.genres[0].share})` }} /></span><span class="mono dim">{Math.round(100 * g.share)}%</span></div>)}</div>
      <div><p class="dim" style="font-size:13px;margin-bottom:10px">Play from your library</p><div class="chips">{t.moods.map((m: any) => <button type="button" key={m.name} onClick={() => call('app.mood', { mood: m.name }).then(() => toast('Looking for something ' + m.name)).catch(complain)}>{m.name}</button>)}</div></div></div>}</section>
}
export function Music() {
  const c = catalogue.value, s = live.value, [query, find] = useState(''), [limit, more] = useState(80), [family, know] = useState<any>(null)
  useEffect(() => { call('app.family').then(know).catch(() => {}) }, [s.track])
  useEffect(() => { queue.value = false; loadTaste(); act('library'); return () => { act('dismiss') } }, [])
  const groups: [string, string][] = [['all', 'Everything'], ['favorites', 'Favourites'], ...(c?.groups ?? []).map(g => [String(g[0]), g[1]] as [string, string])]
  const q = query.toLowerCase(), rows = (c?.key !== 'queue' ? c?.rows ?? [] : []).map((r, i) => [r, i] as const).filter(([r]) => !q || (r[0] + ' ' + r[1]).toLowerCase().includes(q))
  return <div class="page"><div class="scroll" style={s.track ? 'padding-bottom:110px' : ''} onScroll={e => { const t = e.currentTarget; if (t.scrollHeight - t.scrollTop - t.clientHeight < 400 && limit < rows.length) more(limit + 80) }}><div class="sheet">
    <div class="head enter"><div class="grow"><h1>Music</h1><p>Ask for a song, a mood or a game. Your library helps him choose.</p></div><IconButton icon="trash" label="Start from scratch" onClick={() => call('app.music_size').then(n => ask({ title: 'Start from scratch?', text: `${n.songs} songs, ${n.lists} playlists, favourites, listening counts and everything he learned about your taste are deleted. A backup is made first, so it can be brought back under Settings, Updates.`, yes: 'Delete everything', done: () => call('app.music_wipe').then(() => { toast('A clean slate', 'Add playlists or a data export to begin again.'); act('library'); loadTaste() }).catch(complain) })).catch(complain)} /><Button icon="bolt" onClick={() => act('reset').then(() => toast('Fresh start', 'Mood and filters are cleared.'))}>New mood</Button><Button kind="main" icon="plus" onClick={() => importer.value = true}>Add playlists</Button></div>
    <Taste />
    <div class="pair enter" style="--i:2"><nav aria-label="Library">{groups.map(([key, name]) => <button type="button" key={key} class="cut" aria-current={c?.key === key} onClick={() => { more(80); act('catalog', key) }}>{name}</button>)}
      <div style="height:18px" /><span class="dim" style="padding:0 12px 6px;font-size:12.5px">Connect</span><button type="button" onClick={() => connecting.value = 'spotify'}>Spotify</button><button type="button" onClick={() => connecting.value = 'youtube'}>YouTube</button><button type="button" onClick={() => act('file')}>From a file</button></nav>
      <div><input class="field" placeholder="Filter songs and artists" aria-label="Filter" value={query} onInput={e => { find(e.currentTarget.value); more(80) }} style="margin-bottom:8px" />
        {family?.track && <div class="item" style="border-top:1px solid var(--edge);margin:8px 0"><div class="grow">Allow “{family.track}” in family mode<div class="sub">{family.active ? 'Family mode is on, only allowed songs play' : 'Say “only music that is safe for children” to switch it on'}</div></div><Switch label="Allowed in family mode" on={family.on} change={v => call('app.family', { on: v }).then(know).catch(complain)} /></div>}
        {rows.slice(0, limit).map(([r, i]) => <button type="button" class="song" key={i} onClick={() => play(c!, i)}><span class="grow"><span class="cut" style="display:block">{r[0]}</span><span class="cut dim" style="display:block;font-size:13px">{r[1]}</span></span>{!r[2] && <span class="tag">Will be searched</span>}</button>)}
        {c && !rows.length && <Empty title={query ? 'Nothing found' : 'Nothing here yet'}>{!query && <p>Add a public playlist, or say “Jarvis, play something calm”.</p>}</Empty>}</div></div>
  </div></div></div>
}
