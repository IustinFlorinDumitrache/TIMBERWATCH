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
  s.innerHTML = periods.length ? periods.map((p) => `<option>${p}</option>`).join('') : '<option value="">Fără date procesate</option>';
  s.disabled = !periods.length;
}

/** m=null => afișează "—" (niciodată valori inventate). */
export function showKpis(m) {
  const set = (id, v) => { $(id).textContent = v ?? '—'; };
  set('kpiArea', m && `${fmt(m.areaHa)} ha`);
  set('kpiZones', m && String(m.zones));
  set('kpiProtected', m && m.protectedZones != null ? String(m.protectedZones) : null);
  set('kpiMax', m && `${fmt(m.maxHa)} ha`);
  const alert = m?.protectedZones > 0;
  $('kpiProtectedCard').className = `p-3 rounded-md border ${alert ? 'bg-gis-alert-light/60 border-gis-alert/30' : 'bg-gis-bg border-gis-border'}`;
  $('kpiProtected').classList.toggle('text-gis-alert', !!alert);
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
