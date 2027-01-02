// @vitest-environment jsdom
import React, { act, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { expect, it, vi } from 'vitest';
import { ModelPicker } from './ModelPicker.js';

vi.mock('../../useLimits.js', () => ({ useProviderLimitsPortfolio: () => ({ byToken: {}, answered: new Set() }) }));
vi.mock('../../accountEmails.js', async (orig) => ({ ...(await orig<typeof import('../../accountEmails.js')>()), useAccountEmails: () => ({}) }));

it('requests each catalog once per opening, even when the response rerenders the picker', async () => {
  // The picker uses animated SVG controls. jsdom has no SMIL clock.
  Object.assign(SVGElement.prototype, { pauseAnimations() {}, unpauseAnimations() {}, getCurrentTime: () => 0, setCurrentTime() {} });
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true);
  vi.stubGlobal('ResizeObserver', class { observe() {} disconnect() {} });
  const providers = [{ id: 'nekko-engine', kind: 'llamacpp' as const, label: 'Local', enabled: true, baseUrl: 'http://127.0.0.1:11500/v1' }];
  const models = [{ id: 'local/MiniCPM5', providerId: providers[0].id, name: 'MiniCPM5' }];
  // Bound the failure case so a regression cannot hang the test runner.
  const listModels = vi.fn().mockResolvedValueOnce(models).mockResolvedValueOnce(models)
    .mockImplementation(() => new Promise(() => {}));
  vi.stubGlobal('nekko', { listModels, engineStatus: async () => ({ running: false }) });
  function Chat() {
    const [open, setOpen] = useState(false);
    return <ModelPicker providers={providers} models={models} providerId={providers[0].id} modelId={models[0].id}
      open={open} onOpenChange={setOpen} onProvider={() => {}} onModel={() => {}} />;
  }
  const host = document.body.appendChild(document.createElement('div'));
  const root = createRoot(host);
  try {
    await act(async () => root.render(<Chat />));
    const button = host.querySelector<HTMLButtonElement>('[data-model-trigger]')!;
    expect(listModels).not.toHaveBeenCalled();
    for (const n of [1, 2]) {
      await act(async () => button.click());
      expect(listModels).toHaveBeenCalledTimes(n);
      expect(button.getAttribute('aria-expanded')).toBe('true');
      await act(async () => button.click());
      expect(button.getAttribute('aria-expanded')).toBe('false');
    }
  } finally {
    await act(async () => root.unmount());
    host.remove();
    vi.unstubAllGlobals();
  }
});
