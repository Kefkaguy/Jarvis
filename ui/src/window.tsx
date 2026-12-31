import { call } from './bridge'
import { complain, IconButton, Icon } from './ui'
const move = (what: string) => call('app.window', { what }).catch(complain)
export const WindowBar = () => <div class="bar"><div class="grab" onMouseDown={e => e.button === 0 && e.detail < 2 && move('move')} onDblClick={() => move('max')} />
  {[['min', 'Minimise'], ['max', 'Maximise'], ['x', 'Close']].map(([k, n]) => <button type="button" key={k} tabIndex={-1} class={'win ' + (k === 'x' ? 'close' : '')} aria-label={n} title={n} onClick={() => move(k === 'x' ? 'close' : k)}><Icon name={k} /></button>)}</div>
