// Lista zonelor detectate + marcaje vizibile de departe + evidentierea zonei alese.
import L from 'leaflet';
import { map, lossLayer } from './map.js';
import { $, fmt } from './ui.js';

const ZOOM_MARCAJE = 14;          // sub acest zoom poligoanele sunt prea mici: aratam puncte
const markers = L.layerGroup().addTo(map);
let highlight = null;
let items = [];
let filter = 'all';               // 'all' | 'virgin'
let sortBy = 'conf';              // 'conf' | 'ha'
let visible = true;

const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const color = (p) => (p == null || p >= 0.8 ? '#dc2626' : '#f59e0b');

/** Reconstruieste lista si marcajele dupa ce lossLayer a primit datele. */
export function buildZones() {
  markers.clearLayers();
  clearHighlight();
  items = [];
  lossLayer.eachLayer((layer) => {
    const p = layer.feature?.properties || {};
    const item = { id: p.id ?? `zona-${items.length + 1}`, layer, p, center: layer.getBounds().getCenter() };
    item.marker = L.circleMarker(item.center, {
      radius: 6, color: '#ffffff', weight: 1.5, fillColor: color(p.probability), fillOpacity: 0.95,
    }).bindTooltip(`${esc(item.id)} · ${fmt(p.ha ?? 0, 2)} ha`, { direction: 'top' })
      .on('click', () => focusZone(item));
    markers.addLayer(item.marker);
    items.push(item);
  });
  updateMarkers();
  renderList();
}

export function clearZones() {
  markers.clearLayers();
  clearHighlight();
  items = [];
  renderList();
}

export function setZonesVisible(on) {
  visible = on;
  updateMarkers();
  if (!on) clearHighlight();
}

function updateMarkers() {
  const show = visible && map.getZoom() < ZOOM_MARCAJE;
  if (show && !map.hasLayer(markers)) markers.addTo(map);
  if (!show && map.hasLayer(markers)) map.removeLayer(markers);
}
map.on('zoomend', updateMarkers);

function clearHighlight() {
  if (highlight) map.removeLayer(highlight);
  highlight = null;
}

/** Duce harta la zona, o evidentiaza si deschide detaliile. */
export function focusZone(item) {
  if (!item) return;
  clearHighlight();
  highlight = L.geoJSON(item.layer.feature, {
    interactive: false,
    style: { color: '#facc15', weight: 5, opacity: 1, fill: false },
  }).addTo(map);
  let opened = false;
  const open = () => { if (!opened) { opened = true; item.layer.openPopup(item.center); } };
  map.once('moveend', open);
  map.flyToBounds(item.layer.getBounds(), { maxZoom: 16, padding: [80, 80], duration: 0.8 });
  setTimeout(open, 1200);
  document.querySelectorAll('#zoneList [data-id]').forEach((b) => b.classList.toggle('bg-gis-subtle', b.dataset.id === item.id));
  if (window.innerWidth < 1024) $('sidebar').classList.add('-translate-x-full');
}

export function focusLargest() {
  const big = [...items].sort((a, b) => (b.p.ha ?? 0) - (a.p.ha ?? 0))[0];
  focusZone(big);
}

export function fitAll() {
  if (items.length) map.flyToBounds(lossLayer.getBounds(), { padding: [30, 30], duration: 0.8 });
}

export function showList(f) {
  filter = f;
  renderList();
  $('zonesSection').scrollIntoView({ behavior: 'smooth', block: 'start' });
}

function renderList() {
  const list = $('zoneList');
  if (!list) return;
  const nVirgin = items.filter((i) => i.p.virgin).length;
  $('zonesFilterAll').textContent = `Toate (${items.length})`;
  $('zonesFilterVirgin').textContent = `În păduri virgine (${nVirgin})`;
  $('zonesFilterAll').classList.toggle('bg-gis-panel', filter === 'all');
  $('zonesFilterAll').classList.toggle('shadow-sm', filter === 'all');
  $('zonesFilterVirgin').classList.toggle('bg-gis-panel', filter === 'virgin');
  $('zonesFilterVirgin').classList.toggle('shadow-sm', filter === 'virgin');
  $('zonesSort').value = sortBy;

  const rows = items
    .filter((i) => filter === 'all' || i.p.virgin)
    .sort((a, b) => (sortBy === 'ha'
      ? (b.p.ha ?? 0) - (a.p.ha ?? 0)
      : (b.p.probability ?? 0) - (a.p.probability ?? 0) || (b.p.ha ?? 0) - (a.p.ha ?? 0)));

  if (!rows.length) {
    list.innerHTML = `<p class="text-[11px] text-gis-muted p-2">${items.length ? 'Nicio zonă în păduri virgine pentru această selecție.' : 'Nicio zonă încărcată.'}</p>`;
    return;
  }
  list.innerHTML = rows.map((i) => {
    const pct = i.p.probability != null ? `${Math.round(i.p.probability * 100)}%` : '—';
    const badge = i.p.virgin ? '<span class="text-[10px] px-1.5 py-0.5 rounded bg-violet-100 text-violet-700 font-semibold">virgină</span>' : '';
    return `<button type="button" data-id="${esc(i.id)}" class="w-full flex items-center gap-2 px-2 py-1.5 rounded hover:bg-gis-subtle text-left text-xs">
      <span class="w-2.5 h-2.5 rounded-full shrink-0" style="background:${color(i.p.probability)}"></span>
      <span class="font-mono font-semibold">${esc(i.id)}</span>
      <span class="text-gis-muted">${fmt(i.p.ha ?? 0, 2)} ha</span>
      <span class="ml-auto flex items-center gap-1.5">${badge}<span class="font-mono text-gis-muted w-9 text-right">${pct}</span></span>
    </button>`;
  }).join('');
}

// --- evenimente din bara laterala ---
$('zoneList').addEventListener('click', (e) => {
  const id = e.target.closest('[data-id]')?.dataset.id;
  if (id) focusZone(items.find((i) => i.id === id));
});
$('zonesFilterAll').addEventListener('click', () => { filter = 'all'; renderList(); });
$('zonesFilterVirgin').addEventListener('click', () => { filter = 'virgin'; renderList(); });
$('zonesSort').addEventListener('change', (e) => { sortBy = e.target.value; renderList(); });

// --- imagini inainte/dupa marite ---
function openImages(d) {
  $('imgTitle').textContent = d.title || 'Zonă detectată';
  $('imgCapBefore').textContent = `Înainte (${d.t1 || ''})`;
  $('imgCapAfter').textContent = `După (${d.t2 || ''})`;
  $('imgBefore').src = `./data/${d.before}`;
  $('imgAfter').src = `./data/${d.after}`;
  $('imgModal').classList.remove('hidden');
  $('imgModal').classList.add('flex');
}
function closeImages() {
  $('imgModal').classList.add('hidden');
  $('imgModal').classList.remove('flex');
}
map.on('popupopen', (e) => {
  e.popup.getElement()?.querySelectorAll('[data-zoom]').forEach((b) => {
    b.addEventListener('click', () => openImages(b.dataset));
  });
});
$('btnCloseImg').addEventListener('click', closeImages);
$('imgModal').addEventListener('click', (e) => { if (e.target === $('imgModal')) closeImages(); });
document.addEventListener('keydown', (e) => { if (e.key === 'Escape') closeImages(); });
