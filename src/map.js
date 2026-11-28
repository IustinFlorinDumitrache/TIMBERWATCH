import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import { getSatelliteLayer } from './api.js';

const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

export const map = L.map('map', { zoomControl: false, center: [47.56, 25.54], zoom: 10 });
L.control.zoom({ position: 'topright' }).addTo(map);
L.control.scale({ position: 'bottomleft', imperial: false }).addTo(map);

export const basemaps = {
  osm: { label: 'Hartă', layer: L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 19, attribution: '© OpenStreetMap contributors' }) },
};
const sat = getSatelliteLayer();
if (sat) basemaps.sat = { label: 'Satelit', layer: sat };

export function setBasemap(key) {
  Object.values(basemaps).forEach((b) => map.removeLayer(b.layer));
  basemaps[key].layer.addTo(map).bringToBack();
}

export const protectedLayer = L.geoJSON(null, {
  style: { color: '#0284c7', weight: 2, opacity: 0.9, fillOpacity: 0.12, dashArray: '6 5' },
  onEachFeature: (f, l) => l.bindTooltip(`${esc(f.properties?.name)} (${esc(f.properties?.code)})`, { sticky: true, className: 'natura-tooltip' }),
}).addTo(map);

export const lossLayer = L.geoJSON(null, {
  style: { color: '#dc2626', weight: 2, fillColor: '#dc2626', fillOpacity: 0.42 },
  onEachFeature: (f, l) => {
    const p = f.properties || {};
    const site = p.site
      ? `<div class="mt-2 px-2 py-1 rounded bg-red-100 text-red-700 font-semibold">În arie protejată: ${esc(p.site)}</div>`
      : '<div class="mt-2 text-gray-500">În afara ariilor protejate încărcate</div>';
    l.bindPopup(`<div class="text-xs min-w-[200px]"><b>Pierdere vegetație</b>${p.t1 ? ` (${esc(p.t1)} → ${esc(p.t2)})` : ''}
      <div class="mt-1">Suprafață: <b class="font-mono">${p.ha.toFixed(2)} ha</b></div>${site}</div>`);
  },
}).addTo(map);

map.on('mousemove', (e) => { document.getElementById('cursorCoords').textContent = `${e.latlng.lat.toFixed(4)}° N, ${e.latlng.lng.toFixed(4)}° E`; });
map.on('zoomend', () => { document.getElementById('zoomReadout').textContent = `| z${map.getZoom()}`; });
