// Decorative terrain contour lines; drawn once when the app loads
const PATHS = [
  'M0 62 C90 20 170 88 270 52 S450 8 600 40',
  'M0 82 C100 42 180 106 285 72 S460 28 600 62',
  'M0 102 C110 66 190 122 300 92 S470 50 600 84',
  'M40 0 C110 40 200 4 260 26 S380 52 440 0',
]

export function ContourLines() {
  return (
    <svg className="contours" viewBox="0 0 600 110" preserveAspectRatio="none" aria-hidden="true">
      {PATHS.map((d) => (
        <path key={d} d={d} pathLength={1} />
      ))}
    </svg>
  )
}
