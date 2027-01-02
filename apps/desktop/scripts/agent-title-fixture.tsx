// The real Agents panel with synthetic chats: where the reply time sits, and the three-dot menu on a row.
window.addEventListener('error', event => console.error(event.error?.stack || event.message));
const noop = () => () => {};
const writes: Array<Array<unknown>> = [];
(window as any).fixtureWrites = writes;
(window as any).nekko = new Proxy({
  onAgentEvent: noop, runningSessions: async () => [], pendingInput: async () => ({}),
  setSessionWorkspace: async (id: string, workspaceId: string) => { writes.push(['project', id, workspaceId]); },
  setSessionOptions: async (id: string, patch: object) => { writes.push(['options', id, patch]); return { id, ...patch }; },
  getGitStatus: async (key: string) => ({ workspaceId: key, repo: true, branch: 'main', dirtyCount: 0, ahead: 0, behind: 0 }),
}, { get(target, key: string) { return key in target ? target[key as keyof typeof target] : key.startsWith('on') ? noop : async () => null; } });
localStorage.setItem('nekko.agentPanelView', JSON.stringify({ groupBy: 'status', sortBy: 'updated', direction: 'desc', showMetadata: true }));
localStorage.setItem('nekko.wsSidebarWidth', '300');
Promise.all([import('react'), import('react-dom/client'), import('../src/renderer/store'), import('../src/renderer/views/WorkspacesView')]).then(async ([, { createRoot }, { useStore }, { AgentSidebar }]) => {
  await import('@fontsource-variable/geist');
  await import('@fontsource-variable/geist-mono');
  await import('../src/renderer/styles.css');
  const now = Date.now();
  const min = 60_000, hour = 60 * min, day = 24 * hour;
  const chat = (id: string, title: string, ago: number, extra: Record<string, unknown> = {}) => ({
    id, title, createdAt: now - ago - hour, updatedAt: now - ago, lastReplyAt: now - ago, mode: 'agent', chatType: 'multimodal', workspaceId: 'p1',
    providerId: 'local', modelId: 'qwen3-coder-30b', messageCount: 2, exchangeCount: 1, transcriptTokens: 4000, prUrls: [], imageCount: 0, stalled: false,
    ...extra,
  });
  const sessions = [
    chat('d1', 'Consolidate macOS keychain storage into one item', 2 * min, { prUrls: [] }),
    chat('d2', 'Restore summarized titles for Claude agent chats', 9 * min),
    chat('d3', 'Keep the agent rows readable at a narrow width', 4 * hour),
    chat('d4', 'Rename the environment variables in the deploy scripts', 27 * hour),
  ];
  const settings = {
    workspaces: [{ id: 'p1', name: 'Acme app', paths: [] }, { id: 'p2', name: 'Docs', paths: [] }],
    experimental: {},
    profiles: [
      { id: 'p_personal', name: 'Personal', color: 0, icon: { kind: 'cat', id: 'plain' }, createdAt: 0 },
      { id: 'p_work', name: 'Work', color: 3, icon: { kind: 'cat', id: 'plain' }, createdAt: 1 },
    ],
    providers: [], showTips: false, agentActivityAnimation: false, theme: 'dark', themePreset: 'x-plum-dark',
  };
  useStore.setState({ sessions, sessionsLoaded: true, workspaces: [], terminals: [], computers: [], settings, refreshSessions: async () => {}, refreshTerminals: async () => {}, refreshSessionPrs: async () => {} } as any);
  document.documentElement.dataset.theme = 'dark';
  document.documentElement.dataset.preset = 'x-plum-dark';
  createRoot(document.getElementById('root')!).render(
    <main style={{ height: '100vh', display: 'flex', padding: 12, background: 'var(--paper)', color: 'var(--ink)' }}>
      <AgentSidebar selectedId={null} onOpenChat={() => { (window as any).opened = ((window as any).opened ?? 0) + 1; }} onOpenTerminal={() => {}} onCreate={async () => {}} />
    </main>,
  );
});
