import { lanProvider, LAN_MODEL, NEO_LAN, NEO_LAN_MODEL } from '../atomic/lan.js';
import localRules from '../../../../crates/nekkod/src/local-assistant.txt?raw';
import type { AppSettings, Session } from '@nekko-agent/shared';
import { chatEffort, IpcChannels } from '@nekko-agent/shared';
import { app, ipcMain } from 'electron';
import { join } from 'node:path';
import type { ExperienceRequest } from '../atomic/bridge.js';
import { journal } from './experience.js';
import type { EngineProcess } from './engine-process.js';
import { peerText } from './peerText.js';
import { routingRequest, localPeer } from '../atomic/dispatch.js';
import { atomicChannel, type PeerJob } from '../atomic/bridge.js';
import { KILO, KILO_URL, kiloAgents, kiloSampling, workerRoles, LAN_ROLES } from '../atomic/kilo.js';
import { cloudAdvice, isRule, reviewInstructions } from '../atomic/rsi.js';

export async function consult(service: EngineProcess, job: PeerJob, signal: AbortSignal, delta: (s: string) => void) {
  let answer = await attempt(service, job, signal, delta, false);
  // A reasoning model may exhaust its budget before producing a visible answer.
  // Retry only an empty success, rechecking permissions under the same timeout.
  if (!answer && job.kind === 'cloud') answer = await attempt(service, job, signal, delta, true);
  if (!answer) throw new Error('Модель не вернула текст.');
  return answer;
}

async function attempt(service: EngineProcess, job: PeerJob, signal: AbortSignal, delta: (s: string) => void, retry: boolean) {
  signal.throwIfAborted();
  if (!['local','lan','cloud','review','embed','route'].includes(job.kind) || !Number.isInteger(job.role) ||
      !workerRoles[job.role] || (job.kind === 'cloud' && !kiloAgents[job.role]) ||
      (job.kind === 'lan' && job.role >= LAN_ROLES) || typeof job.input !== 'string' || !job.input || job.input.length > 32000) {
    throw new Error('Invalid peer request');
  }
  const chat = await service.call<Session | null>(IpcChannels.sessionGet, job.sessionId, { pictures: 'refs' });
  const settings = await service.call<AppSettings>(IpcChannels.settingsGet);
  const lan = job.kind === 'lan';
  const cloud = job.kind === 'cloud';
  if (!chat || chat.incognito || chat.parentSessionId || chat.imported || chat.home?.deviceId ||
      (chat.privacy?.mode ?? settings.privacyMode ?? 'off') !== 'off' ||
      (lan && chat.offline) || (cloud ? chat.offline : chat.cloudOnly) || (['review','embed'].includes(job.kind) && chat.memory === 'off')) {
    throw new Error('Режим приватности чата не разрешает этот запрос.');
  }
  const neo = lan && job.lanProviderId === NEO_LAN;
  const lanModel = neo ? NEO_LAN_MODEL : LAN_MODEL;
  const effort = lan && chat.providerId === (job.lanProviderId ?? 'lan') && chat.modelId === lanModel
    ? chatEffort(chat, settings.effort) : undefined;
  if (job.kind === 'route') {
    signal.throwIfAborted();
    const request = routingRequest(job.input, job.candidates ?? []);
    const result = await service.call<{answers?: {lead?: {choice?: string; probabilities?: Record<string, number>}}}>('decide:run', request);
    signal.throwIfAborted();
    const answer = result?.answers?.lead;
    return JSON.stringify({ choice: answer?.choice, probabilities: answer?.probabilities });
  }
  if (job.kind === 'embed') {
    signal.throwIfAborted();
    const input: unknown = JSON.parse(job.input);
    if (!Array.isArray(input) || input.length > 32 || !input.every(s => typeof s === 'string')) throw new Error('Invalid E5 batch');
    // Direct daemon IPC. No HTTP port, provider fallback, output deltas or history.
    const result = await service.call<{data: {embedding: number[]}[]}>('decide:embed', {input});
    return JSON.stringify(result.data.map(row => row.embedding));
  }
  const peer = workerRoles[job.role];
  const headers: Record<string,string> = { 'Content-Type':'application/json' };
  let url: string, model: string;
  if (lan) {
    const provider = lanProvider(settings.providers, job.lanProviderId);
    if (!provider?.apiKey) throw new Error('Проверьте подключение LAN.');
    url = provider.baseUrl.replace(/\/$/, '');
    headers.Authorization = 'Bearer ' + provider.apiKey;
    model = lanModel;
  } else if (cloud) {
    if (!settings.providers.some(p => p.enabled && p.id === KILO && p.baseUrl === KILO_URL)) throw new Error('Kilo Free отключён.');
    url = KILO_URL;
    model = kiloAgents[job.role].id;
  } else {
    const models = await service.call<Array<{id: string; path: string}>>(IpcChannels.engineModels);
    const local = localPeer(models, job.localModel ?? settings.defaultModelId);
    if (!local) throw new Error('Подключите папку text в библиотеке моделей.');
    model = local.id;
    const server = await service.call<{running: boolean; settings: {port: number; apiKey?: string}}>(IpcChannels.engineStatus);
    if (!server.running) await service.call('engine:start');
    const port = server.settings?.port ?? 11500;
    if (!Number.isInteger(port) || port < 1 || port > 65535) throw new Error('Invalid local port');
    url = 'http://127.0.0.1:' + port + '/v1';
    if (settings.engine?.apiKey) headers.Authorization = 'Bearer ' + settings.engine.apiKey;
  }
  const rules = (job.rules ?? []).filter(isRule).slice(0,3).map(rule => ({ kind: 'solution' as const, rule, key:'', text:'' }));
  const instruction = job.kind === 'review' ? reviewInstructions :
    [lan ? '' : settings.promptProfiles?.coreInstructions?.trim() || localRules.trim(), peer.instruction, 'Ответьте кратко на языке вопроса без вызова инструментов.', cloud ? cloudAdvice(rules, job.input) : ''].join(' ');
  const budget = effort === 'low' ? 256 : effort === 'medium' ? 1024 : effort === 'high' ? 4096 : effort === 'xhigh' ? 8192 : 0;
  const res = await fetch(url + '/chat/completions', {
    method:'POST', headers, redirect:'error', signal,
    body: JSON.stringify({ model, messages:[{role:'system',content:instruction},{role:'user',content:job.input}],
      stream:true, max_tokens:cloud ? (retry ? 4096 : 2048) : job.kind === 'review' ? 768 : neo ? budget + 1024 : lan ? 4096 : 1024,
      ...(neo ? {temperature:0.7, chat_template_kwargs:{enable_thinking:budget > 0}, thinking_budget_tokens:budget} :
        lan ? {temperature:1.0, top_p:0.95, top_k:64, reasoning_effort: effort === 'low' || effort === 'medium' || effort === 'high' ? effort : 'xhigh'} :
        cloud ? { ...kiloSampling(model), reasoning: { effort: 'low' } } : { temperature:0.2, chat_template_kwargs:{enable_thinking:false} }) }),
  });
  return peerText(res, job.kind === 'review' ? undefined : delta);
}

export function registerPeers(getService: () => EngineProcess | null, trusted: (e: Electron.IpcMainInvokeEvent | Electron.IpcMainEvent) => boolean) {
  ipcMain.handle('nekko:experience', async (e, req: ExperienceRequest) => {
    const service = getService();
    if (!trusted(e) || !service || e.senderFrame !== e.sender.mainFrame || !req || typeof req.scope !== 'string') return [];
    const profile = await service.call<{activeProfileId: string}>(IpcChannels.profilesList);
    const active = profile.activeProfileId || 'default';
    const prefix = 'nekko.atomic.rsi.v1.' + active + '.';
    if (!req.scope.startsWith(prefix)) return [];
    const root = join(app.getPath('userData'), 'rsi');
    if (req.action === 'forget') return journal(root, req);
    if (!['observe','compact','recall'].includes(req.action) || typeof req.sessionId !== 'string') return [];
    const [chat, settings] = await Promise.all([
      service.call<Session | null>(IpcChannels.sessionGet, req.sessionId, {pictures:'refs'}),
      service.call<AppSettings>(IpcChannels.settingsGet),
    ]);
    if (!chat || chat.id !== req.sessionId || chat.incognito || chat.parentSessionId || chat.home?.deviceId ||
        chat.cloudOnly || chat.imported || chat.savedCopy || chat.memory === 'off' || (chat.profileId && chat.profileId !== active) ||
        (chat.privacy?.mode ?? settings.privacyMode ?? 'off') !== 'off' ||
        (chat.memory === 'project' && !chat.workspaceId) ||
        req.scope !== prefix + (chat.memory === 'project' ? 'project.' + chat.workspaceId : 'all')) return [];
    const goal = req.action === 'compact' && chat.trainingRunId
      ? (await service.call<import('@nekko-agent/shared').TrainingRun[]>(IpcChannels.trainingList)).find(g => g.id === chat.trainingRunId)
      : undefined;
    if (getService() !== service) return [];
    return journal(root, req, chat, goal);
  });
  const jobs = new Map<string, AbortController>();
  ipcMain.on(atomicChannel + ':cancel', (e, id) => {
    if (trusted(e)) jobs.get(e.sender.id + ':' + id)?.abort();
  });
  ipcMain.handle(atomicChannel, async (e, job: PeerJob) => {
    const service = getService();
    if (!trusted(e) || !service || e.senderFrame !== e.sender.mainFrame || !/^[a-z0-9-]{1,64}$/i.test(job.id)) throw new Error('Unavailable');
    const key = e.sender.id + ':' + job.id;
    if (jobs.has(key)) throw new Error('Already running');
    const controller = new AbortController();
    jobs.set(key, controller);
    const stop = () => controller.abort();
    e.sender.once('destroyed', stop);
    try {
      return await consult(service, job, AbortSignal.any([controller.signal, AbortSignal.timeout(180000)]),
        s => { if (!e.sender.isDestroyed()) e.sender.send(atomicChannel + ':delta:' + job.id, s); });
    } finally {
      jobs.delete(key);
      e.sender.off('destroyed', stop);
    }
  });
}
