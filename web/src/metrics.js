import { area, booleanIntersects } from '@turf/turf';

/** KPI-uri calculate exclusiv din datele primite prin api.js. protectedAreas=null => necunoscut. */
export function analyze(loss, protectedAreas, virginForests = null) {
  let areaHa = 0, maxHa = 0, protectedZones = 0, virginZones = 0;
  for (const f of loss.features) {
    const ha = f.properties?.ha ?? area(f) / 10000;
    const hit = protectedAreas?.features.find((p) => booleanIntersects(f, p));
    const vHit = virginForests?.features.find((v) => booleanIntersects(f, v));
    f.properties = { ...f.properties, ha, site: hit ? (hit.properties?.code ?? hit.properties?.name ?? 'arie protejată') : null,
      virgin: vHit ? (vHit.properties?.name || 'pădure virgină') : null };
    areaHa += ha; maxHa = Math.max(maxHa, ha);
    if (hit) protectedZones++;
    if (vHit) virginZones++;
  }
  return { areaHa, zones: loss.features.length, protectedZones: protectedAreas ? protectedZones : null,
    virginZones: virginForests ? virginZones : null, maxHa };
}
