// Home backdrop: layered hills, pines, mist and a smoke column, all drawn in code.
// Colors come from brand.css so the same shapes serve dawn (light) and night (dark)
const W = 1440
const H = 900

type Point = [number, number]

// Seeded generator, so the landscape is the same on every load
function random(seed: number) {
  let state = seed
  return () => {
    state = (state + 0x6d2b79f5) | 0
    let t = Math.imul(state ^ (state >>> 15), 1 | state)
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

function ridge(base: number, amplitude: number, seed: number): Point[] {
  const next = random(seed)
  const [a, b, c] = [next() * 6.3, next() * 6.3, next() * 6.3]
  return Array.from({ length: W / 60 + 1 }, (_, i) => {
    const x = i * 60
    const wave = 0.6 * Math.sin(x / 260 + a) + 0.3 * Math.sin(x / 110 + b) + 0.12 * Math.sin(x / 47 + c)
    return [x, Math.round(base - amplitude * wave)]
  })
}

function smooth(points: Point[]) {
  const curves = points.slice(1).map(([x, y], i) => {
    const [px, py] = points[i]
    const middle = (px + x) / 2
    return `C${middle} ${py} ${middle} ${y} ${x} ${y}`
  })
  return `M${points[0][0]} ${points[0][1]}${curves.join('')}L${W + 60} ${H}L0 ${H}Z`
}

function heightAt(points: Point[], x: number) {
  const i = Math.min(Math.floor(x / 60), points.length - 2)
  const [x0, y0] = points[i]
  const [x1, y1] = points[i + 1]
  return y0 + ((y1 - y0) * (x - x0)) / (x1 - x0)
}

function pines(points: Point[], groups: number, height: number, seed: number) {
  const next = random(seed)
  let path = ''
  for (let group = 0; group < groups; group++) {
    const start = next() * W
    const trees = 1 + Math.floor(next() * 4)
    for (let tree = 0; tree < trees; tree++) {
      const x = Math.round(start + tree * (8 + next() * 8))
      const size = height * (0.6 + next() * 0.65)
      const y = Math.round(heightAt(points, Math.min(x, W)) + 8)
      path += `M${x} ${Math.round(y - size)}l${Math.round(size * 0.28)} ${Math.round(size)}h${-Math.round(size * 0.56)}z`
    }
  }
  return path
}

const LAYERS = [
  { base: 430, amplitude: 70, seed: 3, groups: 0, pine: 0 },
  { base: 510, amplitude: 75, seed: 11, groups: 26, pine: 18 },
  { base: 590, amplitude: 70, seed: 5, groups: 30, pine: 28 },
  { base: 680, amplitude: 62, seed: 8, groups: 30, pine: 42 },
  { base: 800, amplitude: 45, seed: 2, groups: 22, pine: 68 },
].map((layer) => {
  const points = ridge(layer.base, layer.amplitude, layer.seed)
  return { ...layer, path: smooth(points), trees: pines(points, layer.groups, layer.pine, layer.seed + 40), points }
})

const FIRE_X = 690
const FIRE_Y = Math.round(heightAt(LAYERS[2].points, FIRE_X))

export function Landscape() {
  return (
    <svg className="landscape" viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="xMidYMid slice" aria-hidden="true">
      <defs>
        <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" className="sky-top" />
          <stop offset="0.42" className="sky-middle" />
          <stop offset="0.62" className="sky-low" />
        </linearGradient>
        <radialGradient id="glow">
          <stop offset="0" className="glow" stopOpacity="0.95" />
          <stop offset="0.25" className="glow" stopOpacity="0.45" />
          <stop offset="1" className="glow" stopOpacity="0" />
        </radialGradient>
        <linearGradient id="mist" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" className="mist" stopOpacity="0" />
          <stop offset="0.5" className="mist mist-core" />
          <stop offset="1" className="mist" stopOpacity="0" />
        </linearGradient>
        <radialGradient id="smoke">
          <stop offset="0" className="smoke" stopOpacity="0.9" />
          <stop offset="0.55" className="smoke" stopOpacity="0.5" />
          <stop offset="1" className="smoke" stopOpacity="0" />
        </radialGradient>
      </defs>
      <rect width={W} height={H} fill="url(#sky)" />
      <circle cx="1000" cy="300" r="330" fill="url(#glow)" />
      <circle className="sun" cx="1000" cy="300" />
      {LAYERS.map((layer, i) => (
        <g key={layer.seed}>
          {/* The smoke sits behind its own hill, so it rises from the far side */}
          {i === 2 && (
            <>
              {Array.from({ length: 9 }, (_, puff) => (
                <circle
                  key={puff}
                  className="puff"
                  style={{ animationDelay: `-${puff * 1.3}s` }}
                  cx={FIRE_X}
                  cy={FIRE_Y}
                  r="28"
                  fill="url(#smoke)"
                  opacity="0"
                />
              ))}
              <circle className="ember" cx={FIRE_X} cy={FIRE_Y} r="6" />
            </>
          )}
          <path className={`hill-${i}`} d={layer.path} />
          {layer.trees && <path className={`hill-${i}`} d={layer.trees} />}
          {i < 4 && (
            <g className="drift" style={{ animationDelay: `-${i * 9}s` }}>
              <rect x="-200" y={layer.base - 10} width={W + 400} height="130" fill="url(#mist)" />
            </g>
          )}
        </g>
      ))}
    </svg>
  )
}
