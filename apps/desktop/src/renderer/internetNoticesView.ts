import { useSyncExternalStore } from 'react';

/*
 * How each chat's Internet connectivity list was left: folded, or closed. Kept
 * on this computer, so it is the same after leaving the chat or a restart.
 *
 * Two layers. What a chat chose while incognito lives in `unsaved`, until the
 * app closes, and is never part of what is written, also once the chat is no
 * longer incognito. Each chat has its own storage entry, so two windows that
 * change different chats at once cannot overwrite each other.
 */

export const INTERNET_NOTICES_PREFIX = 'nekko.internetNotices.';
/** Chats remembered; past it, the ones changed longest ago are forgotten. */
const MAX_CHATS = 300;
/** Closed outages remembered per chat. A chat's record holds its last 100 notices, so never more outages. */
const MAX_CLOSED = 100;

/** What is written for a chat. */
interface Saved {
  folded?: boolean;
  /** The outages the list was closed over, oldest first. By name, not time: clocks differ and can be set back. */
  closed: readonly string[];
}

/** What was chosen in this run only, over what is saved. */
interface Unsaved {
  folded?: boolean;
  /** An outage closed (true), or opened again though it is saved as closed (false). */
  closed: ReadonlyMap<string, boolean>;
}

export interface InternetNoticesView {
  folded: boolean;
  closed: ReadonlySet<string>;
}

const keyOf = (sessionId: string) => INTERNET_NOTICES_PREFIX + sessionId;

function parse(raw: string | null): Saved & { at: number } {
  try {
    const { folded, closed, at } = (JSON.parse(raw ?? '{}') ?? {}) as Record<string, unknown>;
    return {
      folded: folded === true,
      closed: Array.isArray(closed) ? closed.filter((k): k is string => typeof k === 'string') : [],
      at: typeof at === 'number' ? at : 0,
    };
  } catch { return { closed: [], at: 0 }; }
}

function read(sessionId: string): Saved {
  try {
    const { folded, closed } = parse(window.localStorage.getItem(keyOf(sessionId)));
    return { folded, closed };
  } catch { return { closed: [] }; /* storage blocked: the list shows as new */ }
}

/** What is in storage, read once per chat. */
const saved = new Map<string, Saved>();
const unsaved = new Map<string, Unsaved>();
/** The two layers as one, kept so a chat's view is the same object until it changes. */
const views = new Map<string, InternetNoticesView>();
const listeners = new Set<() => void>();
let listening = false;
function subscribe(l: () => void) {
  // From the first list shown, and kept: a change made while none is on screen counts too.
  if (!listening) { listening = true; window.addEventListener('storage', onStorage); }
  listeners.add(l);
  return () => { listeners.delete(l); };
}

function savedOf(sessionId: string): Saved {
  let view = saved.get(sessionId);
  if (!view) saved.set(sessionId, view = read(sessionId));
  return view;
}

function viewOf(sessionId: string): InternetNoticesView {
  let view = views.get(sessionId);
  if (!view) {
    const kept = savedOf(sessionId);
    const own = unsaved.get(sessionId);
    const closed = new Set(kept.closed);
    own?.closed.forEach((on, outage) => { if (on) closed.add(outage); else closed.delete(outage); });
    views.set(sessionId, view = { folded: own?.folded ?? kept.folded ?? false, closed });
  }
  return view;
}

/** Another window of the app changed one. */
function onStorage(e: StorageEvent) {
  if (e.key === null) { saved.clear(); views.clear(); }
  else if (e.key.startsWith(INTERNET_NOTICES_PREFIX)) {
    const sessionId = e.key.slice(INTERNET_NOTICES_PREFIX.length);
    saved.delete(sessionId);
    views.delete(sessionId);
  } else return;
  listeners.forEach((l) => l());
}

function prune() {
  const keys = Object.keys(window.localStorage).filter((k) => k.startsWith(INTERNET_NOTICES_PREFIX));
  if (keys.length <= MAX_CHATS) return;
  keys.map((key) => ({ key, at: parse(window.localStorage.getItem(key)).at }))
    .sort((a, b) => a.at - b.at)
    .slice(0, keys.length - MAX_CHATS)
    .forEach(({ key }) => {
      window.localStorage.removeItem(key);
      // No storage event reaches the window that removed it.
      const sessionId = key.slice(INTERNET_NOTICES_PREFIX.length);
      saved.delete(sessionId);
      views.delete(sessionId);
    });
}

function setSaved(sessionId: string, view: Saved) {
  saved.set(sessionId, view);
  try {
    if (view.folded || view.closed.length) {
      window.localStorage.setItem(keyOf(sessionId), JSON.stringify({ ...view, at: Date.now() }));
      prune();
    } else window.localStorage.removeItem(keyOf(sessionId));
  } catch { /* storage blocked: kept until the app closes */ }
}

function changed(sessionId: string) {
  views.delete(sessionId);
  listeners.forEach((l) => l());
}

const unsavedOf = (sessionId: string): Unsaved => unsaved.get(sessionId) ?? { closed: new Map() };

/**
 * Asks the engine for the chat as it is now: the outages its record names, or null
 * when nothing may be written (incognito, or no answer). Another window may have
 * turned incognito on, so what this one last drew is not enough.
 */
export type Confirm = () => Promise<ReadonlySet<string> | null>;

/** Each choice holds in memory at once, and is written once `confirm` says it may be. */
export async function foldInternetNotices(sessionId: string, folded: boolean, confirm: Confirm): Promise<void> {
  unsaved.set(sessionId, { ...unsavedOf(sessionId), folded });
  changed(sessionId);
  const recorded = await confirm();
  if (!recorded || unsavedOf(sessionId).folded !== folded) return;
  setSaved(sessionId, { ...savedOf(sessionId), folded });
  unsaved.set(sessionId, { ...unsavedOf(sessionId), folded: undefined });
  changed(sessionId);
}

function setOwn(sessionId: string, outages: readonly string[], on: boolean | undefined) {
  const closed = new Map(unsavedOf(sessionId).closed);
  for (const o of outages) if (on === undefined) closed.delete(o); else closed.set(o, on);
  unsaved.set(sessionId, { ...unsavedOf(sessionId), closed });
}

/** Closes the list over `outages`, or opens it again (Undo). Only outages the chat's record names are written. */
export async function setOutagesClosed(sessionId: string, outages: readonly string[], on: boolean, confirm: Confirm): Promise<void> {
  setOwn(sessionId, outages, on);
  changed(sessionId);
  const recorded = await confirm();
  if (!recorded) return;
  const own = unsavedOf(sessionId).closed;
  const now = outages.filter((o) => recorded.has(o) && own.get(o) === on);
  if (!now.length) return;
  const rest = savedOf(sessionId).closed.filter((o) => !now.includes(o));
  setSaved(sessionId, { ...savedOf(sessionId), closed: (on ? [...rest, ...now] : rest).slice(-MAX_CLOSED) });
  setOwn(sessionId, now, undefined);
  changed(sessionId);
}

export function useInternetNoticesView(sessionId: string): InternetNoticesView {
  return useSyncExternalStore(subscribe, () => viewOf(sessionId), () => viewOf(sessionId));
}
