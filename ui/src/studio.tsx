// A room for 3D things: put several beside each other, move, turn and size them, and keep the room.
import { useEffect, useRef, useState } from 'preact/hooks'
import { call } from './bridge'
import { viewer } from './stage'
import { quiet } from './store'
import { colour } from './themes'
import { ask, Button, complain, Icon, IconButton, Segments, toast } from './ui'

interface Thing { key: string; id: string; name: string }
export function Studio() {
  const canvas = useRef<HTMLCanvasElement>(null), room = useRef<any>(null), [ready, set] = useState(false), [all, load] = useState<any[]>([]), [query, find] = useState(''), [things, have] = useState<Thing[]>([]), [one, pick] = useState(''), [way, turn] = useState<'translate' | 'rotate' | 'scale'>('translate'), [rooms, keep] = useState<any[]>([]), [busy, wait] = useState('')
  const sync = () => have(room.current?.list() ?? [])
  useEffect(() => {
    let gone = false
    viewer().then(() => { if (gone) return; room.current = (window as any).__room(canvas.current, { calm: quiet.value, line: colour('lift'), ion: colour('ion'), picked: (key: string) => pick(key) }); set(true) }).catch(complain)
    call('app.models3d').then(load).catch(complain); call('app.studio').then(keep).catch(complain)
    return () => { gone = true; room.current?.stop(); room.current = null }
  }, [])
  const put = (id: string, name: string, where?: number[]) => { wait(id); return call('app.model3d', { id }).then(data => room.current?.add(data, { id, name }, where)).then(sync).catch(complain).finally(() => wait('')) }
  const ways = (k: typeof way) => { turn(k); room.current?.mode(k) }
  useEffect(() => {
    const keys = (e: KeyboardEvent) => { if ((e.target as HTMLElement).closest('input,textarea')) return; const k = { KeyG: 'translate', KeyR: 'rotate', KeyS: 'scale' }[e.code] as typeof way | undefined; if (k && !e.ctrlKey) ways(k); if (e.key === 'Delete' && one) { room.current?.drop(one); sync() } if (e.code === 'KeyD' && e.ctrlKey && one) { e.preventDefault(); again() } }
    addEventListener('keydown', keys); return () => removeEventListener('keydown', keys)
  }, [one, things])
  const again = () => { const t = things.find(x => x.key === one); if (t) { const at = room.current.place(one); at[0] += .8; put(t.id, t.name, at) } }
  const save = () => ask({ title: 'Keep this room', yes: 'Keep', fields: [{ key: 'name', label: 'Name', value: '', placeholder: 'My desk', max: 40 }], done: v => v.name.trim() && call('app.studio', { name: v.name, things: things.map(t => ({ id: t.id, name: t.name, at: room.current.place(t.key) })) }).then(r => { keep(r); toast('Kept', v.name) }).catch(complain) })
  const open = async (r: any) => { room.current.clear(); sync(); for (const t of r.things) await put(t.id, t.name, t.at) }
  const shown = all.filter(m => m.name.includes(query.toLowerCase().trim())).slice(0, 60)
  return <div class="page r-studio"><canvas ref={canvas} aria-label="3D room. Drag to look around, click a thing to move it" />
    <div class="r-side"><h1>Workspace</h1><input class="field" value={query} placeholder="Put something in" aria-label="Find a 3D thing" onInput={e => find(e.currentTarget.value)} /><div class="chips r-shelf">{shown.map(m => <button type="button" key={m.id} disabled={!ready || !!busy} onClick={() => put(m.id, m.name)}>{busy === m.id ? <i class="spin" /> : null}{m.name}</button>)}</div>
      {rooms.length > 0 && <><h3>Kept rooms</h3>{rooms.map(r => <div class="row r-room" key={r.name}><button type="button" class="cut grow" onClick={() => open(r)}>{r.name}</button><small class="dim">{r.things.length}</small><IconButton icon="trash" label="Delete this room" onClick={() => call('app.studio', { name: r.name, drop: true }).then(keep).catch(complain)} /></div>)}</>}</div>
    <div class="r-tools">{things.length > 0 && <><Segments label="What pulling does" options={[['translate', 'Move'], ['rotate', 'Turn'], ['scale', 'Size']]} value={way} change={ways} />{one && <><IconButton icon="plus" label="One more of it (Ctrl D)" onClick={again} /><IconButton icon="trash" label="Take it out (Delete)" onClick={() => { room.current.drop(one); sync() }} /></>}<Button icon="save" onClick={save}>Keep the room</Button></>}</div>
    {ready && !things.length && <div class="r-none"><p>Choose something on the left. Pull to move it, and turn the room with the mouse.</p></div>}</div>
}
