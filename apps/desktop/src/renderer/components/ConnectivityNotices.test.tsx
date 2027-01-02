// @vitest-environment jsdom
import React, { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { ConnectivityNotice } from '@nekko-agent/shared';

const toast = vi.hoisted(() => vi.fn());
vi.mock('../store.js', () => ({ useStore: { getState: () => ({ pushToast: toast}) } }));
// jsdom has no SVG animation.
vi.mock('../gentleface-icons.js', async (orig) => ({ ...(await orig<object>()), GfCloseIcon: () => null }));
import { ConnectivityNotices, mergeConnectivityNotices, outagesOf } from './ConnectivityNotices.js';
import { INTERNET_NOTICES_PREFIX } from '../internetNoticesView.js';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const notice = (id: string, createdAt: number, kind: ConnectivityNotice['kind'] = 'lost'): ConnectivityNotice => ({ id, createdAt, kind, content: 'Internet reachability lost. Saved progress is retained.' });
const outage = [notice('n1', 1781690420000), notice('n2', 1781690460000, 'restored')];

let host: HTMLElement;
let root: Root;
/** The chat as the engine has it, whatever this window last drew. */
let engine: { incognito: boolean; connectivityNotices: ConnectivityNotice[] } | null;
type Props = Partial<React.ComponentProps<typeof ConnectivityNotices>> & { recorded?: ConnectivityNotice[] };
const draw = ({ recorded, ...props }: Props = {}) => act(async () => {
  if (recorded) engine = { incognito: false, connectivityNotices: recorded };
  root.render(<ConnectivityNotices sessionId="a" notices={outage} remember {...props} />);
});
const mount = async (props?: Props) => {
  host = document.createElement('div');
  root = createRoot(host);
  await draw(props);
};
const leave = () => act(async () => root.unmount());
/** What a restart does: what is in storage is all that is left. */
const reread = () => act(async () => { window.dispatchEvent(new StorageEvent('storage', { key: null })); });
const list = () => host.querySelector('details');
const fold = () => act(async () => host.querySelector('summary')!.click());
const close = () => act(async () => {
  host.querySelector<HTMLButtonElement>('[aria-label="Close internet notices"]')!.click();
  vi.advanceTimersByTime(200);
});

beforeEach(async () => {
  vi.useFakeTimers();
  // This computer's clock runs a day ahead of the one the notices come from.
  vi.setSystemTime(1781690470000 + 86_400_000);
  localStorage.clear();
  toast.mockClear();
  engine = { incognito: false, connectivityNotices: outage };
  (window as unknown as { nekko: unknown }).nekko = { getSession: async () => { if (!engine) throw new Error('away'); return engine; } };
  await reread();
});
afterEach(async () => { await leave(); vi.useRealTimers(); });

describe('Connectivity notices', () => {
  it('renders timestamps as display-only notices, not messages or resume controls', async () => {
    await mount({ notices: [outage[0]] });
    expect(host.querySelector('[aria-label="Internet connectivity notices"]')).toBeTruthy();
    expect(host.querySelector('time')!.getAttribute('datetime')).toBe('2026-06-17T10:00:20.000Z');
    expect(host.textContent).toContain('Saved progress is retained');
    expect([...host.querySelectorAll('button')].map((b) => b.getAttribute('aria-label'))).toEqual(['Close internet notices']);
    await draw({ notices: [] });
    expect(host.innerHTML).toBe('');
  });

  it('keeps a folded list folded after leaving the chat and after a restart, for that chat only', async () => {
    await mount();
    expect(list()!.open).toBe(true);
    await fold();
    expect(list()!.open).toBe(false);
    await leave();
    await reread();
    await mount();
    expect(list()!.open).toBe(false);
    await draw({ sessionId: 'b' });
    expect(list()!.open).toBe(true);
    await draw();
    await fold();
    await leave();
    await reread();
    await mount();
    expect(list()!.open).toBe(true);
  });

  it('keeps a closed list closed after a restart, and shows only the next outage, folded as it was', async () => {
    await mount();
    await fold();
    await close();
    expect(list()).toBeNull();
    await leave();
    await reread();
    await mount();
    expect(list()).toBeNull();
    await draw({ notices: [...outage, notice('n3', 1781690500000)] });
    expect(host.querySelectorAll('li')).toHaveLength(1);
    expect(list()!.open).toBe(false);
  });

  it('is closed from the click, before the fade ends, and Undo brings the list back', async () => {
    await mount();
    await act(async () => host.querySelector<HTMLButtonElement>('button')!.click());
    await leave();
    await reread();
    await mount();
    expect(list()).toBeNull();
    await act(async () => toast.mock.calls[0][2].action.run());
    expect(host.querySelectorAll('li')).toHaveLength(2);
    expect(localStorage).toHaveLength(0);
  });

  const undo = () => act(async () => toast.mock.calls.at(-1)![2].action.run());
  const stored = (id: string) => JSON.parse(localStorage.getItem(INTERNET_NOTICES_PREFIX + id) ?? 'null');

  it('writes nothing from the incognito part of a chat, also once it is no longer incognito', async () => {
    const id = 'was-hidden';
    await mount({ sessionId: id, remember: false, recorded: [] });
    await close();
    const again = notice('n3', 1781690500000);
    await draw({ sessionId: id, notices: [...outage, again], recorded: [] });
    expect(host.querySelectorAll('li')).toHaveLength(1);
    await fold();
    expect(stored(id)).toEqual({ folded: true, closed: [], at: Date.now() });
    // None of these notices is in the chat's record: closed for now, nothing to write.
    await close();
    expect(list()).toBeNull();
    expect(stored(id).closed).toEqual([]);
    await undo();
    expect(stored(id).closed).toEqual([]);
    expect(host.querySelectorAll('li')).toHaveLength(1);
    // A recorded one on screen with them is what gets written.
    const recorded = notice('n4', 1781690600000);
    await draw({ sessionId: id, notices: [...outage, again, recorded, notice('n5', 1781690700000)], recorded: [recorded] });
    await close();
    expect(list()).toBeNull();
    expect(stored(id).closed).toEqual(['n4']);
  });

  it.each([['drawn', true], ['only listed', false]])('an Undo after the chat went incognito (%s) is not written', async (_how, drawn) => {
    const id = drawn ? 'went-hidden' : 'went-hidden-elsewhere';
    await mount({ sessionId: id });
    await close();
    const before = localStorage.getItem(INTERNET_NOTICES_PREFIX + id);
    if (drawn) await draw({ sessionId: id, remember: false }); else await leave();
    engine = { incognito: true, connectivityNotices: outage };
    vi.advanceTimersByTime(5_000);
    await undo();
    expect(localStorage.getItem(INTERNET_NOTICES_PREFIX + id)).toBe(before);
    if (!drawn) await mount({ sessionId: id, remember: false });
    expect(host.querySelectorAll('li')).toHaveLength(2);
  });

  it('fades in only on an unfold: a later outage is readable at once in a background window', async () => {
    const still = () => host.querySelector('ol')!.classList.contains('animate-none!');
    await mount();
    expect(still()).toBe(true);
    await fold();
    await fold();
    expect(still()).toBe(false);
    await close();
    await draw({ notices: [...outage, notice('n3', 1781690500000)] });
    expect(still()).toBe(true);
  });

  it('does not overwrite what another window saved for another chat', async () => {
    await mount();
    // Written by the other window; its storage event has not arrived here.
    localStorage.setItem(INTERNET_NOTICES_PREFIX + 'b', JSON.stringify({ folded: true, at: 1 }));
    await fold();
    await leave();
    await reread();
    await mount({ sessionId: 'b' });
    expect(list()!.open).toBe(false);
  });

  it('forgets the chats changed longest ago past the limit', async () => {
    for (let i = 0; i < 300; i++) localStorage.setItem(INTERNET_NOTICES_PREFIX + i, JSON.stringify({ folded: true, at: i + 1 }));
    await mount({ sessionId: '0' });
    expect(list()!.open).toBe(false);
    await draw();
    await fold();
    expect(localStorage).toHaveLength(300);
    expect(localStorage.getItem(INTERNET_NOTICES_PREFIX + '0')).toBeNull();
    expect(localStorage.getItem(INTERNET_NOTICES_PREFIX + 'a')).not.toBeNull();
    await draw({ sessionId: '0' });
    expect(list()!.open).toBe(true);
  });

  it('never writes an incognito chat to storage, but keeps its choice while the app runs', async () => {
    await mount({ sessionId: 'hidden', remember: false });
    await fold();
    await close();
    expect(localStorage).toHaveLength(0);
    await leave();
    await mount({ sessionId: 'hidden', remember: false });
    expect(list()).toBeNull();
  });

  const about = (outage: string, n: ConnectivityNotice): ConnectivityNotice => ({ ...n, outage });

  it('stays closed for a retry during the same outage and its end, and opens for the next one', async () => {
    const lost = about('o1', notice('r1', 1781690420000));
    await mount({ sessionId: 'retry', notices: [lost], recorded: [lost] });
    await close();
    const rest = [about('o1', notice('r2', 1781690430000)), about('o1', notice('r3', 1781690440000, 'restored')), about('o1', notice('r4', 1781690441000, 'resuming'))];
    await draw({ sessionId: 'retry', notices: [lost, ...rest], recorded: [lost, ...rest] });
    expect(list()).toBeNull();
    // The agent's clock was set back an hour before this one.
    const next = about('o2', notice('r5', 1781690420000 - 3_600_000));
    await draw({ sessionId: 'retry', notices: mergeConnectivityNotices([lost, ...rest, next]) });
    expect(host.querySelectorAll('li')).toHaveLength(1);
  });

  it('keeps a notice closed after a restart when it was closed before the chat was read again', async () => {
    const earlier = about('o1', notice('g1', 1781690420000));
    const live = about('o2', notice('g2', 1781690500000));
    // On disk before it is sent; this window has not read the chat again.
    await mount({ sessionId: 'gap', notices: [earlier, live], recorded: [earlier, live] });
    await close();
    await leave();
    await reread();
    await mount({ sessionId: 'gap', notices: [earlier, live] });
    expect(list()).toBeNull();
  });

  it.each([['incognito', true], ['not answering', false]])('writes nothing while the engine has the chat as %s, though this window still shows it otherwise', async (_how, answers) => {
    const id = `stale-${answers}`;
    await mount({ sessionId: id });
    engine = answers ? { incognito: true, connectivityNotices: outage } : null;
    await fold();
    expect(list()!.open).toBe(false);
    await close();
    expect(list()).toBeNull();
    await undo();
    expect(host.querySelectorAll('li')).toHaveLength(2);
    expect(localStorage).toHaveLength(0);
  });

  it('works out the outages of an older engine from the order of its notices', () => {
    expect(outagesOf([...outage, notice('n3', 1781690500000)])).toEqual(['n1', 'n1', 'n3']);
    expect(outagesOf([notice('x', 1, 'restored'), about('o', notice('y', 2)), notice('z', 3, 'restored')])).toEqual(['x', 'o', 'o']);
    const retry = { ...notice('n3', 3), content: 'Internet reachability is unavailable on this computer.' };
    expect(outagesOf([notice('n1', 1), retry, notice('n4', 4, 'restored'), retry])).toEqual(['n1', 'n1', 'n1', 'n3']);
  });

  it('deduplicates persisted/live incognito notices, orders timestamps and bounds history', () => {
    expect(mergeConnectivityNotices([notice('a', 2)], [notice('a', 2), notice('b', 1)]).map(n => n.id)).toEqual(['b', 'a']);
    const many = Array.from({ length: 105 }, (_, i) => notice(String(i), i));
    const kept = mergeConnectivityNotices(undefined, many);
    expect(kept).toHaveLength(100);
    expect(kept[0].id).toBe('5');
    expect(mergeConnectivityNotices([notice('bad', NaN)])).toEqual([]);
  });
});
