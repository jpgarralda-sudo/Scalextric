// Fire and forestry bases, read from data/bases.csv (positions are approximate)
import csv from '../../../data/bases.csv?raw'

export type Base = { name: string; lat: number; lon: number }

export const bases: Base[] = csv
  .split('\n')
  .slice(1)
  .flatMap((line) => {
    const match = /^([^,"]+),\d*,(-?[\d.]+),(-?[\d.]+),/.exec(line)
    return match ? [{ name: match[1], lat: Number(match[2]), lon: Number(match[3]) }] : []
  })
