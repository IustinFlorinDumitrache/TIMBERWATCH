import { COUNTIES, countyLabel } from './counties.js';

export const $ = (id) => document.getElementById(id);
export const fmt = (n, d = 1) => n.toLocaleString('ro-RO', { minimumFractionDigits: d, maximumFractionDigits: d });

export function fillCounties(selectedId) {
  const sorted = [...COUNTIES].sort((a, b) => a.name.localeCompare(b.name, 'ro'));
  $('countySelect').innerHTML = sorted
    .map((c) => `<option value="${c.id}" ${c.id === selectedId ? 'selected' : ''}>${countyLabel(c)}</option>`).join('');
}

export function fillPeriods(periods) {
  const s = $('periodSelect');
  // "2023 vs. 2026" = compozite de vara; rularile automate au date complete ("2025-08-14 vs. 2026-08-14")
  const label = (p) => (/^\d{4} vs\. \d{4}$/.test(p) ? p.replace(/^(\d{4}) vs\. (\d{4})$/, 'Vara $1 vs. vara $2') : p);
  s.innerHTML = periods.length ? periods.map((p) => `<option value="${p}">${label(p)}</option>`).join('') : '<option value="">Fără date procesate</option>';
  s.disabled = !periods.length;
}

/** m=null => afișează "—" (niciodată valori inventate). */
export function showKpis(m) {
  const set = (id, v) => { $(id).textContent = v ?? '—'; };
  set('kpiArea', m && `${fmt(m.areaHa)} ha`);
  set('kpiZones', m && String(m.zones));
  set('kpiMax', m && `${fmt(m.maxHa)} ha`);
  set('kpiVirgin', m && m.virginZones != null ? String(m.virginZones) : null);
  const vAlert = m?.virginZones > 0;
  $('kpiVirginCard').className = `kpi-card p-3 rounded-md border text-left ${vAlert ? 'bg-violet-50 border-violet-300' : 'bg-gis-bg border-gis-border'}`;
  $('kpiVirgin').classList.toggle('text-gis-virgin', !!vAlert);
}

export function setStatus(text) {
  const el = $('statusMsg');
  el.textContent = text || '';
  el.classList.toggle('hidden', !text);
}

export function bindBasemaps(basemaps, onPick, initial) {
  const box = $('baseSwitch');
  const paint = (active) => {
    box.innerHTML = Object.entries(basemaps).map(([k, b]) =>
      `<button data-k="${k}" class="px-2.5 py-1 rounded font-medium ${k === active ? 'bg-gis-panel shadow-sm' : 'text-gis-muted hover:text-gis-text'}">${b.label}</button>`).join('');
  };
  box.addEventListener('click', (e) => { const k = e.target.dataset?.k; if (k) { onPick(k); paint(k); } });
  paint(initial);
}
