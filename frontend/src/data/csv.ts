// Minimal CSV reader: first row is the header, quoted fields may hold commas
export function parseCsv(text: string): Record<string, string>[] {
  const [header, ...rows] = text
    .split(/\r?\n/)
    .filter((line) => line !== '')
    .map(splitLine)

  return rows.map((row) => Object.fromEntries(header.map((key, i) => [key, row[i] ?? ''])))
}

function splitLine(line: string): string[] {
  const fields = ['']
  let quoted = false

  for (let i = 0; i < line.length; i++) {
    const char = line[i]
    if (quoted && char === '"' && line[i + 1] === '"') {
      fields[fields.length - 1] += '"'
      i++
    } else if (char === '"') {
      quoted = !quoted
    } else if (char === ',' && !quoted) {
      fields.push('')
    } else {
      fields[fields.length - 1] += char
    }
  }
  return fields
}
