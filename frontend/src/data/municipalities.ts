// Single source of truth: the official list collected in data/ (task T07).
// It will be replaced by an API call once the data is loaded into the database (T13).
import csv from '../../../data/municipalities.csv?raw'

export type Municipality = {
  ineCode: string
  name: string
  lat: number
  lon: number
}

// Only the first four columns are needed; none of them is quoted
const ROW = /^(\d+),([^,"]+),(-?[\d.]+),(-?[\d.]+),/

export const municipalities: Municipality[] = csv
  .split('\n')
  .flatMap((line) => {
    const match = ROW.exec(line)
    if (!match) return []
    const [, ineCode, name, lat, lon] = match
    return [{ ineCode, name, lat: Number(lat), lon: Number(lon) }]
  })
