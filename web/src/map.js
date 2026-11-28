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

export const virginLayer = L.geoJSON(null, {
  style: { color: '#7c3aed', weight: 1.5, opacity: 0.9, fillColor: '#7c3aed', fillOpacity: 0.15 },
  onEachFeature: (f, l) => l.bindTooltip(`Pădure ${esc(f.properties?.category || 'virgină')}: ${esc(f.properties?.name || 'fără nume')}`, { sticky: true, className: 'virgin-tooltip' }),
}).addTo(map);

export const lossLayer = L.geoJSON(null, {
  style: (f) => {
    const p = f.properties?.probability;
    const c = p == null || p >= 0.8 ? '#dc2626' : '#f59e0b';   // rosu = sigur, portocaliu = probabil
    return { color: c, weight: 2, fillColor: c, fillOpacity: 0.42 };
  },
  onEachFeature: (f, l) => {
    const p = f.properties || {};
    const virgin = p.virgin
      ? `<div class="mt-1 px-2 py-1 rounded bg-violet-100 text-violet-700 font-semibold">În pădure virgină: ${esc(p.virgin)}</div>` : '';
    const hist = p.prima_detectare
      ? `<div class="mt-1 text-gray-600">Văzută prima dată: <b>${esc(p.prima_detectare)}</b> · în ${esc(p.n_detectari)} rulări</div>` : '';
    const near = !p.virgin && !p.padure_virgina && p.dist_padure_virgina_m != null && p.dist_padure_virgina_m < 2000
      ? `<div class="mt-1 px-2 py-1 rounded bg-violet-50 text-violet-700">La ${Math.round(p.dist_padure_virgina_m)} m de o pădure virgină</div>` : '';
    const conf = p.probability != null ? `<div>Încredere model: <b class="font-mono">${Math.round(p.probability * 100)}%</b></div>` : '';
    const drop = p.ndvi_drop != null ? `<div>Scădere NDVI: <b class="font-mono">${Number(p.ndvi_drop).toFixed(2)}</b></div>` : '';
    const zoom = `data-zoom data-before="${esc(p.img_before)}" data-after="${esc(p.img_after)}" data-title="${esc(p.id ?? 'Zonă detectată')}" data-t1="${esc(p.t1)}" data-t2="${esc(p.t2)}"`;
    const imgs = p.img_before && p.img_after
      ? `<button type="button" ${zoom} class="mt-2 w-full text-left cursor-zoom-in group">
           <div class="grid grid-cols-2 gap-1.5 text-[10px] text-gray-500">
             <div>Înainte (${esc(p.t1)})<img src="./data/${esc(p.img_before)}" class="w-full rounded border group-hover:opacity-90"></div>
             <div>După (${esc(p.t2)})<img src="./data/${esc(p.img_after)}" class="w-full rounded border group-hover:opacity-90"></div>
           </div>
           <div class="mt-1.5 w-full text-center text-[11px] font-semibold text-gis-forest">🔍 Mărește imaginile</div>
         </button>` : '';
    l.bindPopup(`<div class="text-xs"><b>${esc(p.id ?? 'Pierdere vegetație')}</b>${p.t1 ? ` (${esc(p.t1)} → ${esc(p.t2)})` : ''}
      <div class="mt-1">Suprafață: <b class="font-mono">${p.ha.toFixed(2)} ha</b></div>${drop}${conf}${hist}${virgin}${near}${imgs}</div>`, { maxWidth: 380, minWidth: 300 });
  },
}).addTo(map);

map.on('mousemove', (e) => { document.getElementById('cursorCoords').textContent = `${e.latlng.lat.toFixed(4)}° N, ${e.latlng.lng.toFixed(4)}° E`; });
map.on('zoomend', () => { document.getElementById('zoomReadout').textContent = `| z${map.getZoom()}`; });
