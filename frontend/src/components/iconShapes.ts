// Icon outlines (24x24 viewBox, drawn as strokes). Shared by Icon and the Leaflet markers
import type { EventType } from '../types/incidents'

export const SHAPES = {
  home: 'M3 11l9-8 9 8M5 9.5V21h5v-6h4v6h5V9.5',
  inventory: 'M4 7l8-4 8 4v10l-8 4-8-4zM4 7l8 4 8-4M12 11v10',
  map: 'M9 4L3 6v14l6-2 6 2 6-2V4l-6 2zM9 4v14M15 6v14',
  people: 'M9 11a3.5 3.5 0 100-7 3.5 3.5 0 000 7zM3 20c0-3.3 2.7-6 6-6s6 2.700 6 6M16 5a3 3 0 010 6M18 14.5c1.8.9 3 2.9 3 5.500',
  box: 'M4 8h16v12H4zM3 4h18v4H3zM10 12h4',
  truck: 'M3 6h11v10H3zM14 9h4l3 3v4h-7M7 19a2 2 0 100-4 2 2 0 000 4zM17 19a2 2 0 100-4 2 2 0 000 4z',
  wrench: 'M14.5 6a4.5 4.5 0 015-1l-3 3 .5 3 3 .5 3-3a4.5 4.5 0 01-6 5.500L9 22l-3-3 8-8a4.5 4.5 0 01.5-5z',
  phone: 'M5 3h4l2 5-3 2a12 12 0 006 6l2-3 5 2v4a2 2 0 01-2 2A16 16 0 013 5a2 2 0 012-2z',
  fire: 'M12 3c1 4 6 6 6 11a6 6 0 01-12 0c0-3 2-4 3-6 0 2 1 3 2 3 1-2 0-5 1-8z',
  road: 'M8 3L4 21M16 3l4 18M12 4v3M12 11v3M12 18v3',
  // Incident types
  generic: 'M12 3l10 18H2zM12 10v5M12 18v.5',
  collapse: 'M3 21h18M5 21l3-9 4 3 3-6 4 12M9 5l2 2M15 3l-1 3',
  accident: 'M5 17h14v-5l-2-5H7l-2 5zM5 12h14M8 20v-3M16 20v-3',
  flood: 'M2 10c3-3 5 3 8 0s5 3 8 0 4 0 4 0M2 16c3-3 5 3 8 0s5 3 8 0 4 0 4 0',
  rescue: 'M12 3a9 9 0 100 18 9 9 0 100-18zM12 8a4 4 0 100 8 4 4 0 100-8zM5.6 5.6l3.6 3.6M18.4 5.6l-3.6 3.6M5.6 18.4l3.6-3.6M18.4 18.4l-3.6-3.6',
  other: 'M9 9a3 3 0 116 0c0 2-3 2-3 4M12 17v.5',
}

// The icon of each incident type
export const EVENT_ICON: Record<EventType, keyof typeof SHAPES> = {
  generic: 'generic',
  fire: 'fire',
  collapse: 'collapse',
  traffic_accident: 'accident',
  flood: 'flood',
  rescue: 'rescue',
  road_closure: 'road',
  other: 'other',
}
