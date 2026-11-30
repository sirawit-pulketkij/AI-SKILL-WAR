"use client";

import { useEffect, useRef } from "react";
import type { LayerGroup, Map as LeafletMap } from "leaflet";
import { BKK_BOUNDS } from "@/lib/geo";

export interface MapMarker { id: string; lat: number; lng: number; label: string; color: string; strong?: boolean }
type Pin = { lat: number; lng: number } | null | undefined;

const BKK_CENTER: [number, number] = [13.7563, 100.5018];

const PIN_ICON = '<span style="display:block;width:22px;height:22px;border-radius:50%;background:#d21f26;border:3px solid #fff;box-shadow:0 2px 6px rgb(0 0 0 / .35)"></span>';

function draw(L: typeof import("leaflet"), m: LeafletMap, g: LayerGroup, geometries: GeoJSON.Geometry[], markers: MapMarker[], pin: Pin,
  onPinMove?: (lat: number, lng: number) => void) {
  g.clearLayers();
  const bounds = L.latLngBounds([]);
  for (const geom of geometries) {
    const shape = L.geoJSON(geom as GeoJSON.GeoJsonObject, {
      style: { color: "#d21f26", weight: 7, opacity: 0.85, fillColor: "#d21f26", fillOpacity: 0.12, lineCap: "round" },
    }).addTo(g);
    bounds.extend(shape.getBounds());
  }
  for (const mk of markers) {
    L.circleMarker([mk.lat, mk.lng], { radius: mk.strong ? 9 : 7, color: "#fff", weight: 2.5, fillColor: mk.color, fillOpacity: 1 })
      .bindTooltip(mk.label, { direction: "top", offset: [0, -8], permanent: !!mk.strong })
      .addTo(g);
    if (mk.strong || geometries.length === 0) bounds.extend([mk.lat, mk.lng]);
  }
  if (pin) {
    const marker = L.marker([pin.lat, pin.lng], {
      draggable: !!onPinMove, keyboard: true, title: "ตำแหน่งบ้าน ลากเพื่อขยับ",
      icon: L.divIcon({ html: PIN_ICON, className: "", iconSize: [22, 22], iconAnchor: [11, 11] }),
    }).addTo(g);
    if (onPinMove) marker.on("dragend", () => { const p = marker.getLatLng(); onPinMove(p.lat, p.lng); });
    m.setView([pin.lat, pin.lng], Math.max(m.getZoom(), 15));
    return;
  }
  if (bounds.isValid()) m.fitBounds(bounds.pad(0.25), { maxZoom: 16 });
}

export function MapView({ geometries = [], markers = [], height = 280, onPick, pin }: {
  geometries?: GeoJSON.Geometry[]; markers?: MapMarker[]; height?: number;
  onPick?: (lat: number, lng: number) => void; pin?: Pin;
}) {
  const el = useRef<HTMLDivElement>(null);
  const map = useRef<LeafletMap | null>(null);
  const layer = useRef<LayerGroup | null>(null);
  const pickRef = useRef(onPick);
  const latest = useRef({ geometries, markers, pin });

  useEffect(() => {
    pickRef.current = onPick;
  }, [onPick]);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      const L = (await import("leaflet")).default;
      if (cancelled || !el.current || map.current) return;
      const bounds = L.latLngBounds([BKK_BOUNDS.minLat, BKK_BOUNDS.minLng], [BKK_BOUNDS.maxLat, BKK_BOUNDS.maxLng]);
      const m = L.map(el.current, {
        scrollWheelZoom: false, minZoom: 10, maxBounds: bounds.pad(0.05), maxBoundsViscosity: 1,
      }).setView(BKK_CENTER, 11);
      L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
        attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
        maxZoom: 19,
      }).addTo(m);
      m.on("click", (e) => pickRef.current?.(e.latlng.lat, e.latlng.lng));
      map.current = m;
      layer.current = L.layerGroup().addTo(m);
      const { geometries: gs, markers: ms, pin: p } = latest.current;
      draw(L, m, layer.current, gs, ms, p, (lat, lng) => pickRef.current?.(lat, lng));
    })();
    return () => {
      cancelled = true;
      map.current?.remove();
      map.current = null;
    };
  }, []);

  const key = JSON.stringify([geometries, markers, pin]);
  useEffect(() => {
    latest.current = { geometries, markers, pin };
    (async () => {
      const L = (await import("leaflet")).default;
      if (map.current && layer.current) draw(L, map.current, layer.current, geometries, markers, pin, (lat, lng) => pickRef.current?.(lat, lng));
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  return <div ref={el} style={{ height }} className="w-full overflow-hidden rounded-[var(--radius-sheet)] border border-rule" role="region" aria-label="แผนที่" />;
}
