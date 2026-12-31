// A calculator for the formulas on a card. It reads numbers, names and the usual functions, and cannot do anything else.
type Fn = (v: Record<string, number>) => number
const F: Record<string, (...a: number[]) => number> = { sqrt: Math.sqrt, sin: Math.sin, cos: Math.cos, tan: Math.tan, log: Math.log10, ln: Math.log, exp: Math.exp, abs: Math.abs, min: Math.min, max: Math.max }
const C: Record<string, number> = { pi: Math.PI, e: Math.E }
export function compile(text: string): Fn {
  const t = text.replace(/\*\*/g, '^').match(/\d+\.?\d*(?:e[+-]?\d+)?|[a-zA-Z_]\w*|[-+*/^(),]/g) ?? []
  let i = 0
  const need = (x: string) => { if (t[i++] !== x) throw new Error('formula') }
  const sum = (): Fn => { let a = product(); while (t[i] === '+' || t[i] === '-') { const plus = t[i++] === '+', l = a, r = product(); a = v => plus ? l(v) + r(v) : l(v) - r(v) } return a }
  const product = (): Fn => { let a = sign(); for (;;) { const op = t[i]; if (op === '*' || op === '/') i++; else if (!op || !/^[\w(]/.test(op)) return a; const l = a, r = sign(); a = op === '/' ? v => l(v) / r(v) : v => l(v) * r(v) } }
  const sign = (): Fn => { if (t[i] === '-') { i++; const a = sign(); return v => -a(v) } if (t[i] === '+') { i++; return sign() } return power() }
  const power = (): Fn => { const a = atom(); if (t[i] !== '^') return a; i++; const b = sign(); return v => a(v) ** b(v) }
  const atom = (): Fn => {
    const x = t[i++]
    if (x === undefined) throw new Error('formula')
    if (x === '(') { const a = sum(); need(')'); return a }
    if (/^\d/.test(x)) { const n = parseFloat(x); return () => n }
    if (F[x] && t[i] === '(') { i++; const a = [sum()]; while (t[i] === ',') { i++; a.push(sum()) } need(')'); return v => F[x](...a.map(f => f(v))) }
    if (!/^[a-zA-Z_]/.test(x)) throw new Error('formula')
    return v => x in v ? v[x] : C[x] ?? NaN
  }
  const out = sum()
  if (i < t.length) throw new Error('formula')
  return out
}
export const nice = (n: number) => !isFinite(n) ? '–' : Math.abs(n) >= 1e9 || Math.abs(n) < 1e-3 && n !== 0 ? n.toPrecision(4) : n.toLocaleString('en-GB', { maximumFractionDigits: Math.abs(n) >= 1000 ? 0 : Math.abs(n) >= 10 ? 1 : 3 })
