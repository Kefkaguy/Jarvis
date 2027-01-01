// What the Mindspace sounds like: a very quiet breath in the background, and a small tone from the place where something happens. All of it is made here, no file is played.
let air: AudioContext | null = null, hush: GainNode, last = 0
function start() {
  air = new AudioContext(); hush = air.createGain(); hush.gain.value = 0; hush.connect(air.destination); hush.gain.linearRampToValueAtTime(1, air.currentTime + 3)
  const low = air.createBiquadFilter(), bed = air.createGain(); low.type = 'lowpass'; low.frequency.value = 340; bed.gain.value = .016; low.connect(bed); bed.connect(hush)
  for (const [f, d] of [[55, -4], [82.4, 5], [110, 3], [164.8, -6]]) { const o = air.createOscillator(), g = air.createGain(), slow = air.createOscillator(), deep = air.createGain(); o.type = 'triangle'; o.frequency.value = f; o.detune.value = d; g.gain.value = .35; slow.frequency.value = .03 + Math.random() * .06; deep.gain.value = .22; slow.connect(deep); deep.connect(g.gain); o.connect(g); g.connect(low); o.start(); slow.start() }
}
export function quietly(on: boolean) { if (on && !air) start(); else if (!on && air) { const a = air; air = null; a.close() } }
/** From where it is heard: left and right, near and far are as they are in the space. */
export function ear(camera: any) { if (!air) return; const l = air.listener, e = camera.matrixWorld.elements; l.positionX.value = e[12]; l.positionY.value = e[13]; l.positionZ.value = e[14]; l.forwardX.value = -e[8]; l.forwardY.value = -e[9]; l.forwardZ.value = -e[10]; l.upX.value = e[4]; l.upY.value = e[5]; l.upZ.value = e[6] }
const TONES: Record<string, number[]> = { touch: [1318], arrive: [392, 587, 880], make: [659, 988], join: [523, 784], done: [523, 659, 784, 1047], space: [196, 294] }
export function tone(what: string, at: any) {
  if (!air || what === 'touch' && performance.now() - last < 90) return; last = performance.now()
  const p = air.createPanner(); p.panningModel = 'HRTF'; p.refDistance = 6; p.rolloffFactor = .8; p.positionX.value = at.x; p.positionY.value = at.y; p.positionZ.value = at.z; p.connect(hush)
  TONES[what]?.forEach((f, i) => { const t = air!.currentTime + i * .085, o = air!.createOscillator(), g = air!.createGain(); o.type = 'sine'; o.frequency.value = f; g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(what === 'touch' ? .012 : .05, t + .012); g.gain.exponentialRampToValueAtTime(.0001, t + (what === 'touch' ? .16 : .9)); o.connect(g); g.connect(p); o.start(t); o.stop(t + 1) })
}
