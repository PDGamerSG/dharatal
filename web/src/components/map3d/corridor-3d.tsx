import { useEffect, useImperativeHandle, useRef, useState, type Ref } from "react"
import maplibregl, { type MapGeoJSONFeature } from "maplibre-gl"

import type { Observation, Severity } from "@/lib/api"
import { chainage, SEVERITY_LABEL } from "@/lib/format"

import { COLOR, type Corridor } from "./geometry"

const STYLE = "https://tiles.openfreemap.org/styles/liberty"
// Mapterhorn elevation tiles. Its TileJSON names no maximum zoom, and India has data to z12 only, so the source is spelt out.
const DEM = {
  type: "raster-dem" as const,
  tiles: ["https://tiles.mapterhorn.com/{z}/{x}/{y}.webp"],
  encoding: "terrarium" as const,
  tileSize: 512,
  maxzoom: 12,
  attribution: "<a href='https://mapterhorn.com/attribution'>© Mapterhorn</a>",
}
const EXAGGERATION = 1.6
const PITCH = 62

export interface Layers {
  terrain: boolean
  crossings: boolean
  areas: boolean
}

export interface CorridorHandle {
  focus: (observationId: string) => void
  fly: () => void
  stop: () => void
  nextStone: () => void
}

interface Props {
  corridor: Corridor
  reviewId: string
  severities: Severity[]
  layers: Layers
  onOpen: (observationId: string) => void
  /** Progress of the fly-through, 0..1, or null when the camera is free. */
  onFlight: (progress: number | null, at: number | null) => void
  onError: () => void
  ref?: Ref<CorridorHandle>
}

function popupNode(o: Observation, href: string, onOpen: (id: string) => void): HTMLElement {
  const box = document.createElement("div")
  box.className = "flex max-w-64 flex-col gap-1.5 font-sans"
  const top = document.createElement("div")
  top.className = "flex items-center gap-2"
  const badge = document.createElement("span")
  badge.className = "rounded-full px-2 py-0.5 text-[11px] font-medium text-white"
  badge.style.background = COLOR[o.severity]
  badge.textContent = SEVERITY_LABEL[o.severity]
  const meta = document.createElement("span")
  meta.className = "font-mono text-[11px] text-muted-foreground"
  meta.textContent = `${o.check_id}${o.chainage !== null ? ` · km ${chainage(o.chainage)}` : ""}`
  top.append(badge, meta)
  const title = document.createElement("p")
  title.className = "text-sm leading-snug font-medium text-foreground"
  title.textContent = o.title
  const link = document.createElement("a")
  link.className = "text-xs font-medium text-primary underline-offset-2 hover:underline"
  link.href = href
  link.textContent = "Open in the review →"
  link.addEventListener("click", (event) => {
    // A plain click stays in the app; a modified click opens a new tab as usual.
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.button !== 0) return
    event.preventDefault()
    onOpen(o.id)
  })
  box.append(top, title, link)
  return box
}

function firstSymbol(map: maplibregl.Map): string | undefined {
  return map.getStyle().layers.find((l) => l.type === "symbol")?.id
}

export function Corridor3D({ corridor, reviewId, severities, layers, onOpen, onFlight, onError, ref }: Props) {
  const container = useRef<HTMLDivElement | null>(null)
  const mapRef = useRef<maplibregl.Map | null>(null)
  const popupRef = useRef<maplibregl.Popup | null>(null)
  const flight = useRef<number | null>(null)
  const stoneIndex = useRef(-1)
  const ready = useRef(false)
  const latest = useRef({ onOpen, onFlight, onError, severities, layers, reviewId })
  const [drawing, setDrawing] = useState(true)

  useEffect(() => {
    latest.current = { onOpen, onFlight, onError, severities, layers, reviewId }
  })

  const byId = useRef(new Map<string, Corridor["placed"][number]>())
  useEffect(() => {
    byId.current = new Map(corridor.placed.map((p) => [p.observation.id, p]))
  }, [corridor])

  function stopFlight() {
    if (flight.current !== null) {
      cancelAnimationFrame(flight.current)
      flight.current = null
      latest.current.onFlight(null, null)
    }
  }

  function openPopup(id: string) {
    const map = mapRef.current
    const placed = byId.current.get(id)
    if (!map || !placed) return
    popupRef.current?.remove()
    popupRef.current = new maplibregl.Popup({ offset: 14, maxWidth: "280px", className: "map3d-popup" })
      .setLngLat(placed.at)
      .setDOMContent(
        popupNode(placed.observation, `/reviews/${latest.current.reviewId}?o=${encodeURIComponent(id)}`, (oid) => latest.current.onOpen(oid)),
      )
      .addTo(map)
  }

  function applySeverities(map: maplibregl.Map, list: Severity[]) {
    if (!map.getLayer("findings-3d")) return
    map.setFilter("findings-3d", ["in", ["get", "severity"], ["literal", list]])
  }

  function applyLayers(map: maplibregl.Map, l: Layers) {
    const vis = (on: boolean) => (on ? "visible" : "none")
    for (const id of ["crossings", "crossings-label"]) if (map.getLayer(id)) map.setLayoutProperty(id, "visibility", vis(l.crossings))
    for (const id of ["areas-fill", "areas-line"]) if (map.getLayer(id)) map.setLayoutProperty(id, "visibility", vis(l.areas))
    if (map.getSource("dem")) map.setTerrain(l.terrain ? { source: "dem", exaggeration: EXAGGERATION } : null)
    if (map.getLayer("hills")) map.setLayoutProperty("hills", "visibility", vis(l.terrain))
  }

  useImperativeHandle(ref, () => ({
    focus(id) {
      const map = mapRef.current
      const placed = byId.current.get(id)
      if (!map || !placed) return
      stopFlight()
      map.flyTo({ center: placed.at, zoom: 13.3, pitch: 60, bearing: map.getBearing(), essential: true, duration: 1800 })
      map.once("moveend", () => openPopup(id))
    },
    fly() {
      const map = mapRef.current
      if (!map) return
      stopFlight()
      popupRef.current?.remove()
      const duration = Math.min(55000, Math.max(28000, (corridor.length / 1000) * 700))
      const t0 = performance.now()
      let bearing = corridor.along(corridor.start).bearing
      const frame = (now: number) => {
        const t = Math.min(1, (now - t0) / duration)
        const c = corridor.start + t * corridor.length
        const here = corridor.along(c)
        const ahead = corridor.along(Math.min(corridor.start + corridor.length, c + 1500))
        const target = (Math.atan2(ahead.at[0] - here.at[0], ahead.at[1] - here.at[1]) * 180) / Math.PI
        // Turn smoothly toward the line ahead.
        const diff = ((target - bearing + 540) % 360) - 180
        bearing += diff * 0.04
        map.jumpTo({ center: here.at, bearing, pitch: 66, zoom: 12.8 })
        latest.current.onFlight(t, c)
        if (t < 1) flight.current = requestAnimationFrame(frame)
        else {
          flight.current = null
          latest.current.onFlight(null, null)
        }
      }
      flight.current = requestAnimationFrame(frame)
    },
    stop: stopFlight,
    nextStone() {
      const map = mapRef.current
      if (!map || corridor.stones.length === 0) return
      stoneIndex.current = (stoneIndex.current + 1) % corridor.stones.length
      const stone = corridor.stones[stoneIndex.current]
      const { bearing } = corridor.along(stone.chainage)
      map.jumpTo({ center: stone.at, bearing, pitch: 64, zoom: 13.6 })
      latest.current.onFlight(null, stone.chainage)
    },
  }))

  // Build the map once per corridor.
  useEffect(() => {
    const node = container.current
    if (!node) return
    let map: maplibregl.Map
    try {
      map = new maplibregl.Map({
        container: node,
        style: STYLE,
        bounds: corridor.bounds,
        fitBoundsOptions: { padding: 60 },
        pitch: PITCH,
        maxPitch: 80,
        attributionControl: { compact: true },
        canvasContextAttributes: { antialias: true },
      })
    } catch {
      latest.current.onError()
      return
    }
    mapRef.current = map
    map.addControl(new maplibregl.NavigationControl({ visualizePitch: true }), "top-right")
    map.addControl(new maplibregl.TerrainControl({ source: "dem", exaggeration: EXAGGERATION }), "top-right")
    map.addControl(new maplibregl.ScaleControl({ unit: "metric" }), "bottom-right")

    // "style.load" fires once the style is parsed; "load" would wait for every tile.
    map.once("style.load", () => {
      map.addSource("dem", DEM)
      map.addSource("dem-shade", DEM)
      const before = firstSymbol(map)
      map.addLayer(
        { id: "hills", type: "hillshade", source: "dem-shade", paint: { "hillshade-shadow-color": "#3b3327", "hillshade-exaggeration": 0.45 } },
        before,
      )
      map.setSky({
        "sky-color": "#cfe3f3",
        "horizon-color": "#eef4f7",
        "fog-color": "#f3f6f8",
        "sky-horizon-blend": 0.6,
        "horizon-fog-blend": 0.6,
        "fog-ground-blend": 0.4,
      })

      map.addSource("areas", { type: "geojson", data: corridor.geo.areas })
      map.addLayer({ id: "areas-fill", type: "fill", source: "areas", paint: { "fill-color": ["get", "color"], "fill-opacity": 0.28 } }, before)
      map.addLayer({ id: "areas-line", type: "line", source: "areas", paint: { "line-color": ["get", "color"], "line-width": 1.2, "line-opacity": 0.8 } }, before)

      map.addSource("alignment", { type: "geojson", data: corridor.geo.alignment })
      map.addLayer({
        id: "alignment-glow",
        type: "line",
        source: "alignment",
        layout: { "line-cap": "round", "line-join": "round" },
        paint: { "line-color": COLOR.glow, "line-width": ["interpolate", ["linear"], ["zoom"], 8, 8, 14, 22], "line-opacity": 0.35, "line-blur": 6 },
      })
      map.addLayer({
        id: "alignment",
        type: "line",
        source: "alignment",
        layout: { "line-cap": "round", "line-join": "round" },
        paint: { "line-color": COLOR.primary, "line-width": ["interpolate", ["linear"], ["zoom"], 8, 2.5, 14, 6] },
      })

      map.addSource("crossings", { type: "geojson", data: corridor.geo.crossings })
      map.addLayer({
        id: "crossings",
        type: "circle",
        source: "crossings",
        paint: {
          "circle-color": ["get", "color"],
          "circle-radius": ["interpolate", ["linear"], ["zoom"], 8, 3, 14, 8],
          "circle-stroke-color": "#ffffff",
          "circle-stroke-width": ["case", ["==", ["get", "status"], "missing"], 2, 1],
        },
      })

      map.addSource("findings", { type: "geojson", data: corridor.geo.findings })
      map.addLayer({
        id: "findings-3d",
        type: "fill-extrusion",
        source: "findings",
        paint: {
          "fill-extrusion-color": ["case", ["boolean", ["feature-state", "hover"], false], "#111827", ["get", "color"]],
          "fill-extrusion-height": ["get", "height"],
          "fill-extrusion-base": 0,
          "fill-extrusion-opacity": 0.92,
        },
      })

      map.addSource("stones", { type: "geojson", data: corridor.geo.stones })
      map.addLayer({
        id: "stones",
        type: "circle",
        source: "stones",
        paint: { "circle-color": COLOR.stone, "circle-radius": 5, "circle-stroke-color": "#3a3416", "circle-stroke-width": 1 },
      })
      map.addLayer({
        id: "stones-label",
        type: "symbol",
        source: "stones",
        layout: {
          "text-field": ["get", "label"],
          "text-font": ["Noto Sans Bold"],
          "text-size": 12,
          "text-offset": [0, -1.3],
          "text-anchor": "bottom",
        },
        paint: { "text-color": "#1f2937", "text-halo-color": "#fff8d6", "text-halo-width": 2 },
      })

      // A view down the corridor rather than straight from above.
      // The corridor runs across the screen, seen obliquely; room is left for the legend panel.
      const bearing = ((corridor.heading - 90 + 540) % 360) - 180
      const wide = node.clientWidth > 720
      const camera = map.cameraForBounds(corridor.bounds, {
        padding: { top: 60, bottom: 100, left: wide ? 360 : 40, right: 60 },
        bearing,
      })
      if (camera) map.jumpTo({ ...camera, bearing, pitch: PITCH, zoom: (camera.zoom ?? 10) + 0.2 })

      applyLayers(map, latest.current.layers)
      applySeverities(map, latest.current.severities)
      ready.current = true
    })

    map.once("idle", () => setDrawing(false))

    let hovered: string | number | undefined
    map.on("mousemove", "findings-3d", (e) => {
      map.getCanvas().style.cursor = "pointer"
      const f = e.features?.[0] as MapGeoJSONFeature | undefined
      if (f?.id === undefined || f.id === hovered) return
      if (hovered !== undefined) map.setFeatureState({ source: "findings", id: hovered }, { hover: false })
      hovered = f.id
      map.setFeatureState({ source: "findings", id: hovered }, { hover: true })
    })
    map.on("mouseleave", "findings-3d", () => {
      map.getCanvas().style.cursor = ""
      if (hovered !== undefined) map.setFeatureState({ source: "findings", id: hovered }, { hover: false })
      hovered = undefined
    })
    map.on("click", "findings-3d", (e) => {
      const id = e.features?.[0]?.properties?.id as string | undefined
      if (id) openPopup(id)
    })
    // Any drag, wheel or touch takes the camera back from the fly-through.
    map.on("movestart", (e) => {
      if ((e as { originalEvent?: Event }).originalEvent) stopFlight()
    })

    return () => {
      if (flight.current !== null) cancelAnimationFrame(flight.current)
      flight.current = null
      popupRef.current?.remove()
      popupRef.current = null
      ready.current = false
      mapRef.current = null
      map.remove()
    }
  }, [corridor])

  useEffect(() => {
    const map = mapRef.current
    if (map && ready.current) applySeverities(map, severities)
  }, [severities])

  useEffect(() => {
    const map = mapRef.current
    if (map && ready.current) applyLayers(map, layers)
  }, [layers])

  // maplibre makes its container position: relative, so the sizing lives on a wrapper.
  return (
    <div className="absolute inset-0">
      <div ref={container} className="h-full w-full" aria-label="3D map of the corridor" role="region" />
      {drawing && (
        <div className="pointer-events-none absolute top-3 left-1/2 z-10 -translate-x-1/2 rounded-full border bg-card/95 px-3 py-1 text-xs text-muted-foreground shadow-sm">
          Loading terrain and map tiles…
        </div>
      )}
    </div>
  )
}
