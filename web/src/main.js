import './style.css';
import { bbox } from '@turf/turf';
import { COUNTIES, countyLabel } from './counties.js';
import * as api from './api.js';
import { map, basemaps, setBasemap, lossLayer, protectedLayer } from './map.js';
import { analyze } from './metrics.js';
import { startCompare, stopCompare, isComparing } from './compare.js';
import { $, fillCounties, fillPeriods, showKpis, setStatus, bindBasemaps } from './ui.js';
import { buildReport, openReport, closeReport, downloadJson, downloadTxt } from './report.js';

let county = COUNTIES.find((c) => c.id === 'AG'); // judet cu date (Muntii Fagaras)
let metrics = null;

const NOT_CONNECTED = 'Sursa de date satelitare nu este conectată încă (se implementează în src/api.js).';
const fail = (e) => setStatus(e instanceof api.NotConnected ? NOT_CONNECTED : `Eroare la încărcarea datelor: ${e.message}`);
const years = () => {
  const p = $('periodSelect').value;
  return p ? p.split(' vs. ') : api.DEFAULT_COMPARE_YEARS;
};

async function refresh() {
  lossLayer.clearLayers(); metrics = null; showKpis(null);
  const period = $('periodSelect').value;
  if (!period) return;
  const [t1, t2] = period.split(' vs. ');
  setStatus('Se încarcă datele…');
  let loss;
  try { loss = await api.getLossZones({ countyId: county.id, t1, t2 }); } catch (e) { return fail(e); }
  if (!loss?.features?.length) { setStatus('Nu s-au găsit zone cu pierdere de vegetație pentru această selecție.'); return; }
  let prot = null, msg = '';
  try { prot = await api.getProtectedAreas({ bbox: bbox(loss) }); } catch { msg = 'Ariile protejate nu au putut fi încărcate; intersecția nu a fost calculată.'; }
  metrics = analyze(loss, prot);
  lossLayer.addData(loss);
  showKpis(metrics); setStatus(msg);
  map.fitBounds(lossLayer.getBounds(), { padding: [30, 30] });
}

async function onCountyChange() {
  county = COUNTIES.find((c) => c.id === $('countySelect').value);
  $('activeCounty').textContent = countyLabel(county);
  map.flyTo([county.lat, county.lng], county.zoom, { duration: 1.1 });
  setStatus(''); fillPeriods([]);
  try {
    const periods = await api.listPeriods(county.id);
    fillPeriods(periods.map((p) => `${p.t1} vs. ${p.t2}`));
    if (!periods.length) setStatus('Nu există analize pentru acest județ.');
  } catch (e) { fail(e); }
  if (isComparing()) startCompare(...years());
  refresh();
}

function toggleCompare() {
  if (isComparing()) return stopCompare();
  if (!startCompare(...years())) setStatus('Imaginile satelitare nu sunt conectate încă (api.getSatelliteLayer).');
}

let timer;
map.on('moveend', () => {
  clearTimeout(timer);
  timer = setTimeout(async () => {
    if (!$('toggleProtected').checked || map.getZoom() < api.PROTECTED_MIN_ZOOM) return;
    const b = map.getBounds();
    try { protectedLayer.clearLayers().addData(await api.getProtectedAreas({ bbox: [b.getWest(), b.getSouth(), b.getEast(), b.getNorth()] })); } catch { /* neconectat: nu afișăm nimic */ }
  }, 400);
});

const report = () => buildReport(county, $('periodSelect').value, metrics);
$('toggleLoss').addEventListener('change', (e) => map[e.target.checked ? 'addLayer' : 'removeLayer'](lossLayer));
$('toggleProtected').addEventListener('change', (e) => map[e.target.checked ? 'addLayer' : 'removeLayer'](protectedLayer));
$('countySelect').addEventListener('change', onCountyChange);
$('periodSelect').addEventListener('change', () => { if (isComparing()) startCompare(...years()); refresh(); });
$('btnSplit').addEventListener('click', toggleCompare);
$('btnMenu').addEventListener('click', () => $('sidebar').classList.toggle('-translate-x-full'));
$('btnExport').addEventListener('click', () => openReport(report()));
$('btnCloseModal').addEventListener('click', closeReport);
$('btnJson').addEventListener('click', () => downloadJson(report()));
$('btnTxt').addEventListener('click', () => downloadTxt(report()));
$('btnPrint').addEventListener('click', () => window.print());
$('linkCopernicus').href = api.COPERNICUS_URL;

const initial = basemaps.sat ? 'sat' : 'osm';
bindBasemaps(basemaps, setBasemap, initial);
setBasemap(initial);
fillCounties(county.id);
if (window.innerWidth < 1024) $('sidebar').classList.add('-translate-x-full');
onCountyChange();
