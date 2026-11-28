/**
 * ============================================================
 *  PUNCTUL DE CONECTARE CU COPERNICUS / DATE SATELITARE
 * ============================================================
 * Datele vin din pipeline-ul Python (pipeline/export_to_web.py), care scrie in public/data/:
 *   index.json                -> ce judete / perioade au analize + fisierul fiecarei analize
 *   alerts_<t1>_<t2>.geojson  -> zonele cu pierdere de vegetatie (poligoane WGS84)
 *   img/<id>_before.png ...   -> imaginile inainte/dupa pentru fiecare zona
 *   natura2000.geojson        -> (optional) arii protejate, properties: code, name
 *   virgin_forests.geojson    -> (optional) paduri virgine/primare, properties: name
 *
 * Imaginile satelitare (basemap "Satelit" + comparatia Inainte/Dupa) vin din
 * Copernicus Data Space (Sentinel Hub WMS). Necesita in fisierul .env:
 *   VITE_SH_INSTANCE_ID=<id-ul configuratiei din Sentinel Hub Dashboard CDSE>
 *   VITE_SH_LAYER=<numele stratului true color din configuratie>   (implicit TRUE_COLOR)
 *
 * Conventii:
 *  - Coordonate WGS84 (EPSG:4326), GeoJSON in ordinea [lng, lat].
 *  - bbox = [west, south, east, north]
 */
import L from 'leaflet';
import { bboxPolygon, booleanIntersects } from '@turf/turf';

/** Aruncă această eroare în funcțiile neimplementate / fără date. */
export class NotConnected extends Error {
  constructor(fn) { super(`${fn} nu este conectat`); this.name = 'NotConnected'; }
}

/** Link-ul "Copernicus" din header. */
export const COPERNICUS_URL = 'https://browser.dataspace.copernicus.eu/';

/** Min. zoom de la care se cer ariile protejate pentru zona vizibilă. */
export const PROTECTED_MIN_ZOOM = 9;

/** Ani folosiți la comparația Înainte/După când nu e selectată nicio perioadă. */
export const DEFAULT_COMPARE_YEARS = [2025, 2026];

/**
 * Data exactă (zi senină) folosită pentru imaginea satelitară a fiecărui an.
 * Verificate în Copernicus Browser pentru Munții Făgăraș.
 */
export const SATELLITE_DATES = { 2025: '2025-08-27', 2026: '2026-08-20' };

const DATA = './data';
const cache = {};

async function getJson(file) {
  if (!cache[file]) {
    cache[file] = fetch(`${DATA}/${file}`, { cache: 'no-cache' }).then((r) => {
      if (!r.ok) throw new Error(`${file}: HTTP ${r.status}`);
      return r.json();
    });
    cache[file].catch(() => delete cache[file]); // permitem reîncercarea
  }
  return cache[file];
}

async function loadIndex() {
  try { return await getJson('index.json'); } catch { throw new NotConnected('index.json (rulează pipeline/export_to_web.py)'); }
}

/**
 * Perioadele pentru care există analize într-un județ.
 * @param {string} countyId  ex. "SB" (vezi src/counties.js)
 * @returns {Promise<Array<{t1:number|string, t2:number|string}>>}
 */
export async function listPeriods(countyId) {
  const idx = await loadIndex();
  return (idx.counties?.[countyId] ?? []).map(({ t1, t2 }) => ({ t1, t2 }));
}

/**
 * Zonele cu pierdere de vegetație forestieră între t1 și t2.
 * properties: ha, t1, t2, id, probability, img_before, img_after (+ altele din pipeline).
 * @param {{countyId:string, t1:number|string, t2:number|string}} q
 * @returns {Promise<GeoJSON.FeatureCollection>}
 */
export async function getLossZones({ countyId, t1, t2 }) {
  const idx = await loadIndex();
  const entry = (idx.counties?.[countyId] ?? [])
    .find((p) => String(p.t1) === String(t1) && String(p.t2) === String(t2));
  if (!entry) return { type: 'FeatureCollection', features: [] };
  const fc = await getJson(entry.file);
  // copie, ca analyze() să nu modifice datele din cache
  return { ...fc, features: fc.features.map((f) => ({ ...f, properties: { ...f.properties } })) };
}

/**
 * Arii protejate (ex. Natura 2000) care intersectează un bbox.
 * properties necesare: code (cod sit), name (denumire).
 * @param {{bbox:[number,number,number,number]}} q
 * @returns {Promise<GeoJSON.FeatureCollection>}
 */
export async function getProtectedAreas({ bbox }) {
  let fc;
  try { fc = await getJson('natura2000.geojson'); } catch { throw new NotConnected('getProtectedAreas (lipsește data/natura2000.geojson)'); }
  const box = bboxPolygon(bbox);
  return { type: 'FeatureCollection', features: fc.features.filter((f) => booleanIntersects(f, box)) };
}

/**
 * Păduri virgine / primare care intersectează un bbox (opțional).
 * Fișier: data/virgin_forests.geojson, properties: name.
 * @param {{bbox:[number,number,number,number]}} q
 * @returns {Promise<GeoJSON.FeatureCollection>}
 */
export async function getVirginForests({ bbox }) {
  let fc;
  try { fc = await getJson('virgin_forests.geojson'); } catch { throw new NotConnected('getVirginForests (lipsește data/virgin_forests.geojson)'); }
  const box = bboxPolygon(bbox);
  return { type: 'FeatureCollection', features: fc.features.filter((f) => booleanIntersects(f, box)) };
}

/**
 * Strat de imagini satelitare Sentinel-2 (Copernicus Data Space, Sentinel Hub WMS).
 * Fără argument = cel mai recent an din SATELLITE_DATES.
 * @param {number|string} [when]  an (ex. 2025) sau dată ISO (ex. "2025-08-27")
 * @returns {L.Layer|null}
 */
export function getSatelliteLayer(when) {
  const instance = import.meta.env.VITE_SH_INSTANCE_ID;
  if (!instance) return null;
  const years = Object.keys(SATELLITE_DATES).sort();
  const w = String(when ?? years[years.length - 1]);
  const year = w.slice(0, 4);
  if (!/^\d{4}$/.test(year)) return null;
  // rulare automata ("2026-11-28"): fereastra de 45 de zile care se termina la acea data
  let time = `${year}-06-01/${year}-08-31`;
  if (/^\d{4}-\d{2}-\d{2}$/.test(w)) {
    const start = new Date(Date.parse(w) - 45 * 864e5).toISOString().slice(0, 10);
    time = `${start}/${w}`;
  }
  return L.tileLayer.wms(`https://sh.dataspace.copernicus.eu/ogc/wms/${instance}`, {
    layers: import.meta.env.VITE_SH_LAYER || 'TRUE_COLOR',
    format: 'image/png',
    transparent: true,
    time,
    priority: 'leastCC',
    maxcc: 20,
    tileSize: 512,
    minZoom: 8,
    maxZoom: 18,
    attribution: `Contains modified Copernicus Sentinel data ${year}`,
  });
}
