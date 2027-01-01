// One 3D model to turn. The viewer is fetched with the first one.
import { useEffect, useRef, useState } from 'preact/hooks'
import { call } from './bridge'
import { quiet } from './store'

let engine: Promise<void> | null = null
export const viewer = () => engine ??= call('app.scene').then(() => { if (!(window as any).__scene) throw { message: 'The 3D viewer did not start.' } }).catch(p => { engine = null; throw p })
export function Stage({ id, class: more = '' }: { id: string; class?: string }) {
  const canvas = useRef<HTMLCanvasElement>(null), [state, set] = useState('Fetching the model')
  useEffect(() => {
    let stop: any = null, gone = false; set('Fetching the model')
    Promise.all([call('app.model3d', { id }), viewer()]).then(([data]) => gone ? null : (window as any).__scene(canvas.current, data, quiet.value)).then(s => { if (gone) s?.(); else { stop = s; set('') } }).catch(p => !gone && set(p?.message ?? 'This model could not be shown.'))
    return () => { gone = true; stop?.() }
  }, [id])
  return <div class={'stage3d ' + more}><canvas ref={canvas} key={id} aria-label="3D model, drag to turn" />{state && <span class="row dim">{state.startsWith('Fetching') && <i class="spin" />}{state}</span>}</div>
}
