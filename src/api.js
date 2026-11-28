/**
 * ============================================================
 *  PUNCTUL DE CONECTARE CU COPERNICUS / DATE SATELITARE
 * ============================================================
 * Site-ul este doar interfața. Tot ce vine de la sateliți se implementează AICI.
 * Cât timp o funcție nu e implementată, interfața afișează "—" și un mesaj; nu apare nicio dată inventată.
 *
 * Convenții:
 *  - Coordonate WGS84 (EPSG:4326), GeoJSON în ordinea [lng, lat].
 *  - bbox = [west, south, east, north]
 *  - Poligoanele pot fi Polygon sau MultiPolygon.
 */
import L from 'leaflet';

/** Aruncă această eroare în funcțiile neimplementate. */
export class NotConnected extends Error {
  constructor(fn) { super(`${fn} nu este conectat`); this.name = 'NotConnected'; }
}

/** Link-ul "Copernicus" din header. */
export const COPERNICUS_URL = 'https://browser.dataspace.copernicus.eu/';

/** Min. zoom de la care se cer ariile protejate pentru zona vizibilă. */
export const PROTECTED_MIN_ZOOM = 9;

/** Ani folosiți la comparația Înainte/După când nu e selectată nicio perioadă. */
export const DEFAULT_COMPARE_YEARS = [2020, 2024];

/**
 * Perioadele pentru care există analize într-un județ.
 * @param {string} countyId  ex. "SV" (vezi src/counties.js)
 * @returns {Promise<Array<{t1:number|string, t2:number|string}>>}
 */
export async function listPeriods(countyId) {
  throw new NotConnected('listPeriods');
}

/**
 * Zonele cu pierdere de vegetație forestieră între t1 și t2.
 * Opțional în properties: ha (suprafață), t1, t2. Dacă lipsesc, interfața calculează suprafața din geometrie.
 * @param {{countyId:string, t1:number|string, t2:number|string}} q
 * @returns {Promise<GeoJSON.FeatureCollection>}
 */
export async function getLossZones(q) {
  throw new NotConnected('getLossZones');
}

/**
 * Arii protejate (ex. Natura 2000) care intersectează un bbox.
 * properties necesare: code (cod sit), name (denumire).
 * @param {{bbox:[number,number,number,number]}} q
 * @returns {Promise<GeoJSON.FeatureCollection>}
 */
export async function getProtectedAreas(q) {
  throw new NotConnected('getProtectedAreas');
}

/**
 * Strat de imagini satelitare (Sentinel-2) pentru un an/dată. Folosit pentru basemap-ul "Satelit"
 * (fără argument = cel mai recent) și pentru comparația Înainte/După.
 * Returnează un strat Leaflet, ex. L.tileLayer(url, {...}) sau L.tileLayer.wms(url, {...}), sau null dacă nu e conectat.
 * Nu uita atribuirea cerută de furnizor ("Contains modified Copernicus Sentinel data ...").
 * @param {number|string} [when]
 * @returns {L.Layer|null}
 */
export function getSatelliteLayer(when) {
  return null;
}