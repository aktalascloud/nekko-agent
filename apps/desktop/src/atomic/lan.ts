import type { ProviderConfig } from '@nekko-agent/shared';

export const NEO_LAN = 'neo-lan';
export const NEO_LAN_MODEL = 'local/NeoHorse_Precision';
export const LAN = 'lan';
export const LAN_MODEL = 'glimmer-open-gsq';

// Only use the configured private IPv4 endpoint, never a URL from a peer job.
export function lanProvider(providers: ProviderConfig[], id: string = LAN) {
  if (id !== LAN && id !== NEO_LAN) return;
  const p = providers.find(p => p.id === id);
  if (!p?.enabled || p.kind !== 'openai-compat' || p.computerId) return;
  try {
    const url = new URL(p.baseUrl);
    if (!['http:', 'https:'].includes(url.protocol) || url.username || url.password ||
        url.search || url.hash || !/^\/v1\/?$/.test(url.pathname)) return;
    if (/^(?:10|192\.168|172\.(?:1[6-9]|2\d|3[01]))\./.test(url.hostname) &&
        /^\d+\.\d+\.\d+\.\d+$/.test(url.hostname)) return p;
  } catch { return; }
}
