import type { Feature, FeatureCollection } from "geojson"

import type { Observation, ReviewResult, Severity } from "@/lib/api"

/** Colours matching the severity and map tokens in index.css (sRGB of the oklch values). */
export const COLOR = {
  critical: "#c4392f",
  major: "#d27b24",
  minor: "#3d72b4",
  advisory: "#7d8a92",
  primary: "#0f6b4c",
  glow: "#34d399",
  settled: "#1f805f",
  stone: "#e9c43c",
  water: "#3b82c4",
  forest: "#2f8a4a",
  protected_area: "#d39b1f",
  water_body: "#3b82c4",
  muted: "#8a949b",
} as const

/** Column height in metres for each severity. */
export const HEIGHT: Record<Severity, number> = { critical: 900, major: 560, minor: 330, advisory: 190 }
export const RANK: Record<Severity, number> = { critical: 0, major: 1, minor: 2, advisory: 3 }

const EARTH = 6371008.8

type LngLat = [number, number]

export interface Placed {
  observation: Observation
  at: LngLat
  bearing: number
}

export interface Corridor {
  /** Position and heading (degrees from north) at a chainage in metres. */
  along: (chainage: number) => { at: LngLat; bearing: number }
  start: number
  length: number
  bounds: [LngLat, LngLat]
  /** Heading from the first point to the last. */
  heading: number
  stones: { km: number; at: LngLat; chainage: number }[]
  placed: Placed[]
  skipped: number
  geo: {
    alignment: FeatureCollection
    stones: FeatureCollection
    findings: FeatureCollection
    crossings: FeatureCollection
    areas: FeatureCollection
  }
}

function bearingOf(a: [number, number], b: [number, number]): number {
  // a and b in local metres (east, north).
  return ((Math.atan2(b[0] - a[0], b[1] - a[1]) * 180) / Math.PI + 360) % 360
}

export function buildCorridor(result: ReviewResult): Corridor | null {
  const alignment = result.alignment
  const pts = alignment?.points ?? []
  if (!alignment || pts.length < 2) return null

  const lon0 = pts.reduce((s, p) => s + p[0], 0) / pts.length
  const lat0 = pts.reduce((s, p) => s + p[1], 0) / pts.length
  const cos = Math.cos((lat0 * Math.PI) / 180)
  const toM = ([lon, lat]: LngLat): [number, number] => [
    ((lon - lon0) * Math.PI * EARTH * cos) / 180,
    ((lat - lat0) * Math.PI * EARTH) / 180,
  ]
  const toLL = ([x, y]: [number, number]): LngLat => [lon0 + (x * 180) / (Math.PI * EARTH * cos), lat0 + (y * 180) / (Math.PI * EARTH)]

  const line = pts.map((p) => toM(p as LngLat))
  const cumulative = [0]
  for (let i = 1; i < line.length; i++) {
    cumulative.push(cumulative[i - 1] + Math.hypot(line[i][0] - line[i - 1][0], line[i][1] - line[i - 1][1]))
  }
  const total = cumulative.at(-1) as number
  const scale = total / Math.max(1, alignment.length_m)
  const start = alignment.start_chainage

  const alongM = (chainage: number): { p: [number, number]; bearing: number } => {
    const d = Math.min(total, Math.max(0, (chainage - start) * scale))
    let i = cumulative.findIndex((c) => c >= d)
    if (i < 1) i = 1
    const t = (d - cumulative[i - 1]) / Math.max(1e-9, cumulative[i] - cumulative[i - 1])
    const a = line[i - 1]
    const b = line[i]
    return { p: [a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])], bearing: bearingOf(a, b) }
  }
  const along = (chainage: number) => {
    const { p, bearing } = alongM(chainage)
    return { at: toLL(p), bearing }
  }

  const lons = pts.map((p) => p[0])
  const lats = pts.map((p) => p[1])
  const bounds: [LngLat, LngLat] = [
    [Math.min(...lons), Math.min(...lats)],
    [Math.max(...lons), Math.max(...lats)],
  ]

  // Kilometre stones.
  const step = alignment.length_m > 80000 ? 10000 : 5000
  const stones: Corridor["stones"] = []
  for (let c = Math.ceil(start / step) * step; c <= start + alignment.length_m; c += step) {
    stones.push({ km: c / 1000, at: along(c).at, chainage: c })
  }

  // Column size grows with the corridor so that columns read at the overview zoom.
  const SIDE = Math.min(420, Math.max(90, alignment.length_m / 320))
  const OFFSET = SIDE * 1.5
  const STEP = SIDE * 1.2
  const lift = Math.min(2.4, Math.max(1, alignment.length_m / 40000))

  // Findings: one column each, set beside the line; several at one place step outwards on alternate sides.
  const located = result.observations
    .filter((o) => o.chainage !== null && o.chainage !== undefined)
    .sort((a, b) => (a.chainage as number) - (b.chainage as number) || RANK[a.severity] - RANK[b.severity])
  const placed: Placed[] = []
  const findings: Feature[] = []
  located.forEach((o, index) => {
    const c = o.chainage as number
    let k = 0
    for (let j = index - 1; j >= 0 && c - (located[j].chainage as number) < 120; j--) k++
    const side = k % 2 === 0 ? 1 : -1
    const offset = OFFSET + Math.floor(k / 2) * STEP
    const { p, bearing } = alongM(c)
    const perp = ((bearing + 90 * side) * Math.PI) / 180
    const centre: [number, number] = [p[0] + Math.sin(perp) * offset, p[1] + Math.cos(perp) * offset]
    const h = SIDE / 2
    const ring = [
      [centre[0] - h, centre[1] - h],
      [centre[0] + h, centre[1] - h],
      [centre[0] + h, centre[1] + h],
      [centre[0] - h, centre[1] + h],
      [centre[0] - h, centre[1] - h],
    ].map((q) => toLL(q as [number, number]))
    const at = toLL(centre)
    placed.push({ observation: o, at, bearing })
    findings.push({
      type: "Feature",
      id: index,
      properties: {
        id: o.id,
        severity: o.severity,
        height: Math.round(HEIGHT[o.severity] * lift),
        color: COLOR[o.severity],
        title: o.title,
      },
      geometry: { type: "Polygon", coordinates: [ring] },
    })
  })

  const crossings: Feature[] = result.crossings.map((x) => ({
    type: "Feature",
    properties: {
      status: x.status,
      label: x.name || x.subtype,
      color: x.status === "missing" ? COLOR.critical : x.status === "provided" ? COLOR.settled : COLOR.muted,
    },
    geometry: { type: "Point", coordinates: [x.lon, x.lat] },
  }))

  const areas: Feature[] = (result.ground?.polygons ?? []).map((g) => ({
    type: "Feature",
    properties: { kind: g.kind, name: g.name, color: COLOR[g.kind] },
    geometry: { type: "Polygon", coordinates: [g.coords, ...g.holes] },
  }))

  return {
    along,
    start,
    length: alignment.length_m,
    bounds,
    heading: bearingOf(line[0], line[line.length - 1]),
    stones,
    placed,
    skipped: result.observations.length - located.length,
    geo: {
      alignment: {
        type: "FeatureCollection",
        features: [{ type: "Feature", properties: {}, geometry: { type: "LineString", coordinates: pts } }],
      },
      stones: {
        type: "FeatureCollection",
        features: stones.map((s) => ({
          type: "Feature",
          properties: { label: `km ${s.km}` },
          geometry: { type: "Point", coordinates: s.at },
        })),
      },
      findings: { type: "FeatureCollection", features: findings },
      crossings: { type: "FeatureCollection", features: crossings },
      areas: { type: "FeatureCollection", features: areas },
    },
  }
}

export function hasWebGL(): boolean {
  try {
    const canvas = document.createElement("canvas")
    return Boolean(canvas.getContext("webgl2") ?? canvas.getContext("webgl"))
  } catch {
    return false
  }
}
