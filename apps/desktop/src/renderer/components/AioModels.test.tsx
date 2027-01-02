import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { expect, it, vi } from 'vitest';

vi.hoisted(() => {
  Object.assign(globalThis, { window: { nekkoChrome: { systemLanguages: ['ru-RU'] } }, localStorage: { getItem: () => null } });
});
import { AioModels } from './AioModels.js';

it('opens the same public catalogue from setup and model settings', () => {
  const root = 'https://github.com/aktalascloud/nekko-agent/blob/main/docs/aio-gpt.md';
  const links = (categories: boolean) =>
    [...renderToStaticMarkup(<AioModels categories={categories} />).matchAll(/href="([^"]+)"/g)].map(m => m[1]);
  expect(links(false)).toEqual([root]);
  expect(links(true)).toEqual(['', '#chat', '#agents', '#photo', '#restore', '#video', '#sfx', '#music', '#voice'].map(s => root + s));
});
