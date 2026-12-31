// The only place that talks to Python. Calls return a promise, everything else arrives as a named event.
export interface Problem { code: string; message: string; hint: string }
type Listener = (data: any) => void

declare const QWebChannel: any
declare const qt: any

let port: { call(id: number, name: string, params: string): void } | null = null
let next = 1
const waiting = new Map<number, { done: (v: any) => void; fail: (p: Problem) => void }>()
const listeners = new Map<string, Set<Listener>>()
const early: [number, string, string][] = []

export function on(kind: string, fn: Listener): () => void {
  if (!listeners.has(kind)) listeners.set(kind, new Set())
  listeners.get(kind)!.add(fn)
  return () => listeners.get(kind)!.delete(fn)
}

export function call<T = any>(name: string, params: object = {}): Promise<T> {
  const id = next++
  return new Promise<T>((done, fail) => {
    waiting.set(id, { done, fail })
    const text = JSON.stringify(params)
    port ? port.call(id, name, text) : early.push([id, name, text])
  })
}

function receive(raw: string) {
  const event = JSON.parse(raw)
  if (event.type === 'answer') {
    const w = waiting.get(event.id)
    waiting.delete(event.id)
    event.ok ? w?.done(event.result) : w?.fail(event.problem)
    return
  }
  listeners.get(event.type)?.forEach(fn => fn(event.data))
}

export function connect(ready: () => void) {
  const begin = (bridge: any) => {
    bridge.event.connect(receive)
    port = bridge
    early.splice(0).forEach(args => bridge.call(...args))
    ready()
  }
  const test = (window as any).__bridge
  test ? begin(test) : new QWebChannel(qt.webChannelTransport, (channel: any) => begin(channel.objects.bridge))
}
