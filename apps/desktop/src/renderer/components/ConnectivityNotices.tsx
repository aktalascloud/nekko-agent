import React, { useState } from 'react';
import type { ConnectivityNotice } from '@nekko-agent/shared';
import { foldInternetNotices, setOutagesClosed, useInternetNoticesView, type Confirm } from '../internetNoticesView.js';
import { GfCloseIcon } from '../gentleface-icons.js';
import { isRemoteChat } from '../chatPages.js';
import { ChevronIcon } from '../icons.js';
import { useStore } from '../store.js';
import { tx } from '../texts.js';
import { FolderTrustNotice } from './claude/FolderTrust.js';

/** Persisted and live (including incognito) notices share ids; never duplicate them. */
export function mergeConnectivityNotices(...groups: (readonly ConnectivityNotice[] | undefined)[]): ConnectivityNotice[] {
  const notices = new Map<string, ConnectivityNotice>();
  for (const group of groups) {
    for (const notice of group ?? []) {
      if (notice?.id && Number.isFinite(notice.createdAt) && Math.abs(notice.createdAt) <= 8.64e15 && typeof notice.content === 'string') notices.set(notice.id, notice);
    }
  }
  return [...notices.values()].sort((a, b) => a.createdAt - b.createdAt).slice(-100);
}

/** How an engine words the notice of a turn that starts while already offline. */
const STILL_OFFLINE = 'Internet reachability is unavailable';

/**
 * Which outage each notice is about, in order. An engine before 2027-01 doesn't say:
 * there each loss counts as its own, and what follows it belongs to it, a retry
 * before the internet is back included.
 */
export function outagesOf(notices: readonly ConnectivityNotice[]): string[] {
  let last: string | undefined;
  let over = true;
  return notices.map((n) => {
    const retry = !over && n.content.startsWith(STILL_OFFLINE);
    last = n.outage ?? (n.kind === 'lost' && !retry ? n.id : last ?? n.id);
    over = n.kind !== 'lost';
    return last;
  });
}

/**
 * `trustChat`: the chat a left-out folder can be trusted from; absent for one that runs or is kept elsewhere.
 * `remember`: whether folding or closing the list may be written to this computer (not for incognito).
 */
export function ConnectivityNotices({ sessionId, notices, trustChat, remember }: { sessionId: string; notices: readonly ConnectivityNotice[]; trustChat?: string; remember: boolean }) {
  const internet = notices.filter((n) => n.kind !== 'folderSettings');
  const folder = notices.filter((n) => n.kind === 'folderSettings');
  return <>
    {folder.map((n) => trustChat
      ? <FolderTrustNotice key={n.id} sessionId={trustChat} fallback={n.content} />
      : <p key={n.id} role="note" className="text-xs text-ink-soft">{n.content}</p>)}
    <InternetNotices key={sessionId} sessionId={sessionId} notices={internet} remember={remember} />
  </>;
}

/** The chat's record as the engine has it now; null when incognito, or when that can't be read. */
async function recordedOutages(sessionId: string): Promise<ReadonlySet<string> | null> {
  const chat = await (isRemoteChat(sessionId) ? window.nekko.getSessionPage(sessionId) : window.nekko.getSession(sessionId)).catch(() => null);
  return chat && !chat.incognito ? new Set(outagesOf(mergeConnectivityNotices(chat.connectivityNotices))) : null;
}

/** How long the list fades before it goes (docs/design-system.md, Remove a row). */
const LEAVE_MS = 160;

function InternetNotices({ sessionId, notices, remember }: { sessionId: string; notices: readonly ConnectivityNotice[]; remember: boolean }) {
  const view = useInternetNoticesView(sessionId);
  // A choice made while incognito is never written, whatever the chat is by the time it's asked.
  const confirm: Confirm = () => (remember ? recordedOutages(sessionId) : Promise.resolve(null));
  // What is fading out: already closed, drawn a moment longer.
  const [leaving, setLeaving] = useState<readonly ConnectivityNotice[] | null>(null);
  // Fade in only what was just unfolded. Animations are paused while the app is in
  // the background, so a notice arriving then would stay at its first, clear frame.
  const [unfolded, setUnfolded] = useState(false);
  const outages = outagesOf(notices);
  const shown = leaving ?? notices.filter((_, i) => !view.closed.has(outages[i]));
  if (!shown.length) return null;
  const close = () => {
    if (leaving) return;
    const open = [...new Set(outages)].filter((o) => !view.closed.has(o));
    void setOutagesClosed(sessionId, open, true, confirm);
    setUnfolded(false);
    setLeaving(shown);
    window.setTimeout(() => setLeaving(null), LEAVE_MS);
    useStore.getState().pushToast('info', tx('Internet notices closed.'), { action: { label: tx('Undo'), run: () => void setOutagesClosed(sessionId, open, false, confirm) } });
  };
  return <div className={`relative text-ink-soft transition-opacity duration-150 ${leaving ? 'opacity-0' : ''}`} data-internet-notices>
    <details className="fold-sub" open={!view.folded}>
      {/* The state is ours, not the browser's: it has to outlive this element. */}
      <summary className="pr-12! text-xs!" onClick={(e) => { e.preventDefault(); setUnfolded(!!view.folded); void foldInternetNotices(sessionId, !view.folded, confirm); }}>
        <ChevronIcon className="fold-sub-chevron" aria-hidden="true" />{tx('Internet connectivity')}
      </summary>
      <ol aria-label={tx('Internet connectivity notices')} className={`fold-sub-body space-y-2 text-xs ${unfolded ? '' : 'animate-none!'}`} aria-live="polite" aria-relevant="additions">
        {shown.map((notice) => <li key={notice.id} className="flex flex-wrap gap-x-2 gap-y-0.5">
          <time className="shrink-0 text-2xs tabular-nums text-ink-faint" dateTime={new Date(notice.createdAt).toISOString()} title={new Date(notice.createdAt).toLocaleString()}>
            {new Date(notice.createdAt).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })}
          </time>
          <span className="min-w-0 flex-1 basis-48 break-words">{notice.content}</span>
        </li>)}
      </ol>
    </details>
    <button type="button" className="btn btn-ghost absolute right-0 top-1 px-2!" aria-label={tx('Close internet notices')} title={tx('Close internet notices')} onClick={close}>
      <GfCloseIcon className="h-4 w-4" />
    </button>
  </div>;
}

// Ephemeral only, including incognito. Keep notices when a pane is unmounted;
// bounded independently of the transcript cache and never written by the UI.
const liveNotices = new Map<string, ConnectivityNotice[]>();
export function rememberConnectivityNotice(sessionId: string, notice: ConnectivityNotice): void {
  liveNotices.set(sessionId, mergeConnectivityNotices(liveNotices.get(sessionId), [notice]));
  if (liveNotices.size > 50) liveNotices.delete(liveNotices.keys().next().value!);
}
export function rememberedConnectivityNotices(sessionId: string): ConnectivityNotice[] {
  return liveNotices.get(sessionId) ?? [];
}
