import { $, fmt } from './ui.js';
import { countyLabel } from './counties.js';

export function buildReport(county, period, m) {
  return {
    platforma: 'TimberWatch — Monitorizare Forestieră',
    unitate: countyLabel(county),
    perioada: period || null,
    data_raport: new Date().toLocaleDateString('ro-RO'),
    centru_wgs84: { lat: county.lat, lng: county.lng },
    indicatori: m && {
      suprafata_afectata_ha: +m.areaHa.toFixed(2), zone: m.zones,
      zone_in_paduri_virgine: m.virginZones ?? null,
      cea_mai_mare_zona_ha: +m.maxHa.toFixed(2),
    },
    surse: ['Copernicus Sentinel-2 (modified Copernicus Sentinel data)',
      'Catalogul național al pădurilor virgine și cvasivirgine (MMAP)'],
  };
}

const row = (k, v) => `<div class="flex justify-between gap-4"><span class="text-gis-muted">${k}</span><span class="font-mono font-medium text-right">${v}</span></div>`;

export function openReport(r) {
  const i = r.indicatori;
  $('printableSummaryArea').innerHTML = `
    <div class="border-b border-gis-border pb-2"><div class="text-[11px] uppercase text-gis-forest font-medium">TimberWatch • România</div>
      <h2 class="text-base font-bold">${r.unitate}</h2><div class="font-mono text-gis-muted">${r.perioada ?? 'Fără perioadă selectată'} • ${r.data_raport}</div></div>
    ${i ? `<div class="space-y-1.5 p-3 rounded-md bg-gis-bg border border-gis-border">
      ${row('Suprafață afectată', fmt(i.suprafata_afectata_ha, 2) + ' ha')}${row('Zone identificate', i.zone)}
      ${row('Zone în păduri virgine', i.zone_in_paduri_virgine ?? 'indisponibil')}${row('Cea mai mare zonă', fmt(i.cea_mai_mare_zona_ha, 2) + ' ha')}</div>`
      : '<p class="text-gis-muted">Nu există încă date procesate pentru această selecție.</p>'}
    <p class="text-[11px] text-gis-muted">Surse: ${r.surse.join(' • ')}</p>`;
  $('summaryModal').classList.replace('hidden', 'flex');
}

export const closeReport = () => $('summaryModal').classList.replace('flex', 'hidden');

function download(content, name, type) {
  const url = URL.createObjectURL(new Blob([content], { type }));
  const a = Object.assign(document.createElement('a'), { href: url, download: name });
  document.body.appendChild(a); a.click(); a.remove(); URL.revokeObjectURL(url);
}

export const downloadJson = (r) => download(JSON.stringify(r, null, 2), `TimberWatch_${r.unitate}.json`, 'application/json');
export const downloadTxt = (r) => download(
  [`TIMBERWATCH — ${r.unitate}`, `Perioadă: ${r.perioada ?? '—'}`, `Data: ${r.data_raport}`,
   ...(r.indicatori ? Object.entries(r.indicatori).map(([k, v]) => `${k}: ${v ?? 'indisponibil'}`) : ['Fără date procesate']),
   `Surse: ${r.surse.join('; ')}`].join('\n'), `TimberWatch_${r.unitate}.txt`, 'text/plain;charset=utf-8');
