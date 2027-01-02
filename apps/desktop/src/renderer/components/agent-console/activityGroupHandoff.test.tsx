// @vitest-environment jsdom
import { act } from 'react';
import { createRoot } from 'react-dom/client';
import { expect, it, vi } from 'vitest';
import type { ChatMessage } from '@nekko-agent/shared';
import { applyEvent, clearLiveRun, takeFinishedRun } from '../../liveRuns.js';
import { ProjectChatContext } from '../../simpleMode.js';
import { ActivityGroup } from './ActivityGroup.js';
import { LiveTurn } from './LiveTurn.js';
import { toTranscriptRows } from './transcript.js';
import { VirtualTranscript } from './VirtualTranscript.js';

it.each(['plain reply', 'successful lookup'] as const)('keeps a live fold scoped to its group after handoff: %s', async (scenario) => {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true);
  vi.stubGlobal('ResizeObserver', class { observe() {} unobserve() {} disconnect() {} });
  const host = document.createElement('div');
  const root = createRoot(host);
  const sessionId = `activity-handoff-${scenario}`;
  const call = { id: 'read-a', name: 'read_file', input: { path: 'a' } };
  const lookup = scenario === 'successful lookup';
  const other = { ...call, id: 'read-b', input: { path: 'b' } };
  const narration = 'I’ll check the reference page.';
  const web = { id: 'fetch-reference', name: 'fetch_url', input: { url: 'https://example.com/reference' } };
  const result = { toolCallId: web.id, output: 'Reference found.' };
  const messages: ChatMessage[] = [
    { id: 'work', role: 'assistant', content: '', toolCalls: [call], createdAt: 1 },
    ...(lookup ? [
      { id: 'lookup', role: 'assistant' as const, content: narration, toolCalls: [web], createdAt: 2 },
      { id: 'lookup-result', role: 'tool' as const, content: '', toolResult: result, createdAt: 3 },
    ] : []),
    { id: 'answer', role: 'assistant', content: 'Done.', createdAt: 4 },
    { id: 'other-work', role: 'assistant', content: '', toolCalls: [other], createdAt: 5 },
  ];
  const render = (saved: boolean, held?: ReturnType<typeof takeFinishedRun>) => act(async () => {
    root.render(
      <ProjectChatContext.Provider value>
        <VirtualTranscript
          rows={saved ? toTranscriptRows(messages, () => [], () => []) : []}
          renderRow={(row) => row.kind === 'activity' ? <ActivityGroup items={row.items} /> : null}
          estimate={() => 50} cacheKey={sessionId} className=""
          footer={!saved && <LiveTurn sessionId={sessionId} held={held ?? null} />}
        />
      </ProjectChatContext.Provider>,
    );
  });
  const groups = () => Array.from(host.querySelectorAll('[data-activity-group]'));
  const toggle = (index = 0) => groups()[index].querySelector('button')!;
  try {
    applyEvent({ type: 'tool_call', sessionId, call });
    await render(false);
    expect(toggle().getAttribute('aria-expanded')).toBe('true');
    await act(async () => toggle().click());
    expect(toggle().getAttribute('aria-expanded')).toBe('false');

    if (lookup) {
      await act(async () => {
        applyEvent({ type: 'text', sessionId, delta: narration });
        applyEvent({ type: 'tool_call', sessionId, call: web });
        applyEvent({ type: 'tool_result', sessionId, result });
        await new Promise<void>((resolve) => requestAnimationFrame(() => resolve()));
      });
      expect(groups()).toHaveLength(2);
      expect(toggle(1).getAttribute('aria-expanded')).toBe('true');
      expect(groups()[1].textContent).toContain('fetch_url');
    }

    await act(async () => applyEvent({ type: 'done', sessionId, messageId: 'answer' }));
    const held = takeFinishedRun(sessionId);
    expect(held).toBeDefined();
    await render(false, held);
    expect(toggle().getAttribute('aria-expanded')).toBe('false');

    await render(true);
    expect(toggle().getAttribute('aria-expanded')).toBe('false');
    expect(groups()[0].querySelector('li')).toBeNull();
    expect(toggle(1).getAttribute('aria-expanded')).toBe('true');
    if (lookup) {
      const rows = groups()[1].querySelectorAll('li');
      expect(rows[0]?.textContent).toContain(narration);
      expect(rows[1]?.textContent).toContain('fetch_url');
    }
    expect(groups()).toHaveLength(lookup ? 3 : 2);
    await act(async () => toggle().click());
    expect(groups()[0].querySelectorAll('li')).toHaveLength(1);
  } finally {
    await act(async () => root.unmount());
    clearLiveRun(sessionId);
    vi.unstubAllGlobals();
  }
});
