import { pickerPlacement } from './agent-console/pickerPlacement.js';

// Keep the upstream button alignment, but leave the whole input (and its controls) visible.
export function composerMenuAnchor(trigger: HTMLElement) {
  const rect = trigger.getBoundingClientRect();
  const card = trigger.closest('[data-unified-composer]')?.getBoundingClientRect();
  if (!card) return rect;
  return { left: rect.left, right: rect.right, top: card.top, bottom: card.bottom };
}

// The attachment list lives inside its button wrapper so its keyboard and submenu
// handlers must stay in place. Translate viewport placement to that wrapper.
export function placeAttachments(panel: HTMLElement) {
  const card = panel.closest('[data-unified-composer]');
  const parent = panel.offsetParent;
  if (!card || !parent) return;
  const pos = pickerPlacement(card.getBoundingClientRect(), innerWidth, innerHeight, panel.offsetWidth, 112);
  const base = parent.getBoundingClientRect();
  panel.style.marginBottom = '0';
  if ('top' in pos && pos.top != null) {
    panel.style.top = (pos.top - base.top) + 'px';
    panel.style.bottom = 'auto';
  } else if ('bottom' in pos && pos.bottom != null) {
    panel.style.top = 'auto';
    panel.style.bottom = (base.bottom + pos.bottom - innerHeight) + 'px';
  }
  return pos.maxHeight;
}
