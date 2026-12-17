// Login backdrop: the comarca drawn from its town points. Only public geography:
// no incidents or resources are shown before signing in
import { TOWN_POINTS } from '../data/townPoints'

const W = 1440
const H = 900

const lats = TOWN_POINTS.map(([, lat]) => lat)
const lons = TOWN_POINTS.map(([, , lon]) => lon)
// Degrees of longitude are shorter than degrees of latitude at this latitude
const k = Math.cos(((lats.reduce((a, b) => a + b, 0) / lats.length) * Math.PI) / 180)
const minX = Math.min(...lons) * k
const minY = Math.min(...lats)
const spanX = Math.max(...lons) * k - minX
const spanY = Math.max(...lats) - minY
const scale = Math.min(760 / spanX, 720 / spanY)
// The drawing keeps to the left so the sign-in card does not cover it
const offsetX = 110 + (760 - spanX * scale) / 2
const offsetY = (H - spanY * scale) / 2

const TOWNS = TOWN_POINTS.map(([name, lat, lon]) => ({
  name,
  x: Math.round(offsetX + (lon * k - minX) * scale),
  y: Math.round(H - offsetY - (lat - minY) * scale),
}))

const NAMED = new Set([
  'Calamocha', 'Monreal del Campo', 'Báguena', 'Villafranca del Campo', 'Ojos Negros',
  'Bello', 'Blancas', 'Allueva', 'Bañón', 'Bádenas',
])

// Schematic line through towns of the valley, south to north. Not the real course of the river
const VALLEY = [
  'Villafranca del Campo', 'Monreal del Campo', 'Caminreal', 'Fuentes Claras',
  'Calamocha', 'Burbáguena', 'Báguena', 'San Martín del Río',
]
const VALLEY_PATH = VALLEY.flatMap((name) => TOWNS.filter((town) => town.name === name))
  .map((town, i) => `${i ? 'L' : 'M'}${town.x} ${town.y}`)
  .join('')

// Decorative terrain rings, as [center x, center y, number of rings]
const HILLS = [
  [230, 220, 7],
  [1180, 640, 8],
  [1050, 150, 5],
  [330, 760, 6],
]

const RINGS = HILLS.flatMap(([cx, cy, count], hill) =>
  Array.from({ length: count }, (_, i) => {
    const points = Array.from({ length: 18 }, (_, step) => {
      const angle = (step * Math.PI) / 9
      const radius = (i + 1) * 34 * (1 + 0.18 * Math.sin(3 * angle + hill * 2) + 0.08 * Math.sin(5 * angle))
      return [cx + radius * Math.cos(angle) * 1.3, cy + radius * Math.sin(angle)]
    })
    const middle = points.map(([x, y], j) => {
      const [px, py] = points[(j + points.length - 1) % points.length]
      return [Math.round((x + px) / 2), Math.round((y + py) / 2)]
    })
    const curves = points.map(([x, y], j) => {
      const [mx, my] = middle[(j + 1) % middle.length]
      return `Q${Math.round(x)} ${Math.round(y)} ${mx} ${my}`
    })
    return `M${middle[0][0]} ${middle[0][1]}${curves.join('')}Z`
  }),
)

const capital = TOWNS.find((town) => town.name === 'Calamocha')!

export function TownMapBackdrop() {
  return (
    <svg className="town-map" viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="xMidYMid slice" aria-hidden="true">
      {RINGS.map((d) => (
        <path key={d} className="terrain" d={d} />
      ))}
      <path className="valley" d={VALLEY_PATH} />
      {TOWNS.map((town) => (
        <g key={town.name}>
          <circle className="town" cx={town.x} cy={town.y} r={town === capital ? 8 : 4} />
          {NAMED.has(town.name) && (
            <text x={town.x + 11} y={town.y + 5}>
              {town.name}
            </text>
          )}
        </g>
      ))}
      <circle className="pulse" cx={capital.x} cy={capital.y} r="16" />
    </svg>
  )
}
