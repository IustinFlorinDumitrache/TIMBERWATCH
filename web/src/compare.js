import { map } from './map.js';
import { getSatelliteLayer } from './api.js';
import { $ } from './ui.js';

let active = false, left, right, ratio = 0.5;

function clip() {
  if (!active) return;
  const nw = map.containerPointToLayerPoint([0, 0]);
  const se = map.containerPointToLayerPoint(map.getSize());
  const x = nw.x + (se.x - nw.x) * ratio;
  left.getContainer().style.clip = `rect(${nw.y}px,${x}px,${se.y}px,${nw.x}px)`;
  right.getContainer().style.clip = `rect(${nw.y}px,${se.x}px,${se.y}px,${x}px)`;
}

/** Comparație vizuală între imaginile satelitare t1 și t2 (din api.getSatelliteLayer). false = neconectat. */
export function startCompare(t1, t2) {
  stopCompare();
  const l = getSatelliteLayer(t1), r = getSatelliteLayer(t2);
  if (!l || !r) return false;
  active = true;
  left = l.addTo(map);
  right = r.addTo(map);
  $('splitLabelBefore').textContent = `ÎNAINTE • ${t1}`;
  $('splitLabelAfter').textContent = `DUPĂ • ${t2}`;
  $('splitOverlay').classList.remove('hidden');
  clip();
  return true;
}

export function stopCompare() {
  if (!active) return;
  active = false;
  map.removeLayer(left); map.removeLayer(right);
  $('splitOverlay').classList.add('hidden');
}

export const isComparing = () => active;

const divider = $('splitDivider');
let dragging = false;
divider.addEventListener('pointerdown', (e) => { dragging = true; divider.setPointerCapture(e.pointerId); });
window.addEventListener('pointerup', () => { dragging = false; });
window.addEventListener('pointermove', (e) => {
  if (!dragging || !active) return;
  const r = $('map').getBoundingClientRect();
  ratio = Math.min(0.92, Math.max(0.08, (e.clientX - r.left) / r.width));
  divider.style.left = `${ratio * 100}%`;
  clip();
});
map.on('move zoom resize', clip);
