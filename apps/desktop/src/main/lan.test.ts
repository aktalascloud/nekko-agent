import { expect, it, vi } from 'vitest';
import type { EngineProcess } from './engine-process.js';
import { consult } from './atomicPeers.js';
import { swarm } from '../atomic/swarm.js';

vi.mock('electron', () => ({ipcMain:{}}));
const provider = {id:'lan', enabled:true, kind:'openai-compat', baseUrl:'http://10.0.0.2:8000/v1', apiKey:'test'};
const service = (chat = {}, p = provider) => ({
  call: async (channel: string) => {
    if (channel === 'session:get') return chat;
    if (channel === 'settings:get') return {providers:[p], promptProfiles:{coreInstructions:'personal'}};
    throw Error(channel);
  },
}) as unknown as EngineProcess;
const signal = new AbortController().signal;

it('uses the selected LAN roles without personal notes, core prompt or fallback', async () => {
  const fetcher = vi.spyOn(globalThis,'fetch').mockImplementation(async () =>
    new Response('data: {"choices":[{"delta":{"content":"42"}}]}\n\ndata: [DONE]\n'));
  try {
    const notes = [{kind:'preference' as const,key:'test',text:'private'}];
    const rows = await swarm({run:(job, delta) => consult(service(),job,signal,delta),cancel:vi.fn()},
      's',false,[1],'test',notes,signal,vi.fn(),notes,{auto:false, lan:true,onRoute:vi.fn()});
    expect(rows.map(row => row.answer)).toEqual(['42']);
    expect(fetcher).toHaveBeenCalledTimes(1);
    for (const [url, opts] of fetcher.mock.calls) {
      expect(url).toBe(provider.baseUrl + '/chat/completions');
      expect(opts?.redirect).toBe('error');
      expect(opts?.headers).toMatchObject({Authorization:'Bearer test'});
      expect(opts?.body).not.toMatch(/personal|private/);
      const payload = JSON.parse(String(opts?.body));
      expect(payload).toMatchObject({model:'glimmer-open-gsq',temperature:1,top_p:0.95,top_k:64,reasoning_effort:'xhigh'});
      expect(payload).not.toHaveProperty('chat_template_kwargs');
    }
  } finally { fetcher.mockRestore(); }
});

it('follows the LAN lead effort only for Glimmer chats', async () => {
  const fetcher = vi.spyOn(globalThis, 'fetch').mockImplementation(async () =>
    new Response('data: {"choices":[{"delta":{"content":"42"}}]}\n\ndata: [DONE]\n'));
  try {
    for (const effort of ['low', 'medium', 'high', 'xhigh', 'off']) {
      for (const providerId of ['lan', 'other']) {
        const chat = {providerId, modelId:'glimmer-open-gsq', effort};
        await consult(service(chat), {id:'a',sessionId:'s',kind:'lan',role:0,input:'test'}, signal, vi.fn());
        const payload = JSON.parse(String(fetcher.mock.calls.at(-1)?.[1]?.body));
        expect(payload.reasoning_effort).toBe(providerId === 'lan' && effort !== 'off' ? effort : 'xhigh');
      }
    }
  } finally { fetcher.mockRestore(); }
});

it('blocks restricted sessions, public addresses and disabled providers before fetching', async () => {
  const fetcher = vi.spyOn(globalThis,'fetch').mockRejectedValue(Error('unexpected'));
  try {
    await expect(consult(service(),{id:'a',sessionId:'s',kind:'lan',role:3,input:'test'},signal,vi.fn())).rejects.toThrow();
    for (const s of [service({offline:true}), service({cloudOnly:true}), service({incognito:true}),
      service({privacy:{mode:'strict'}}),service({}, {...provider,enabled:false}),
      service({}, {...provider,baseUrl:'http://10.0.0.2.example.org/v1'})]) {
      await expect(consult(s,{id:'a',sessionId:'s',kind:'lan',role:0,input:'test'},signal,vi.fn())).rejects.toThrow();
    }
    expect(fetcher).not.toHaveBeenCalled();
  } finally { fetcher.mockRestore(); }
});

const neo = {...provider, id:'neo-lan', baseUrl:'http://192.168.0.5:9001/v1/'};
const lead = {providerId:neo.id, modelId:'local/NeoHorse_Precision', effort:'medium'};
const job = {id:'a',sessionId:'s',kind:'lan' as const,role:0,input:'test',lanProviderId:'neo-lan' as const};
it('runs one role per LAN participant in parallel and keeps the two NeoHorse routes separate', async () => {
  let active = 0, peak = 0;
  const fetcher = vi.spyOn(globalThis,'fetch').mockImplementation(async () => {
    peak = Math.max(peak, ++active);
    await new Promise(resolve => setTimeout(resolve, 10));
    active--;
    return new Response('data: {"choices":[{"delta":{"content":"42"}}]}\n\ndata: [DONE]\n');
  });
  try {
    const rows = await swarm({run:async (j,delta) => {
      if (j.kind === 'local') {
        expect(j.role).toBe(2);
        expect(j.lanProviderId).toBeUndefined();
        expect(j.localModel).toBe(lead.modelId);
        return 'local';
      }
      return consult(service(lead,j.lanProviderId === 'neo-lan' ? neo : provider),j,signal,delta);
    },cancel:vi.fn()},
      's',false,[0,1,2,1,3],'test',[],signal,vi.fn(),[],{auto:true,lan:true,localModel:lead.modelId,onRoute:vi.fn()});
    expect(peak).toBe(2);
    expect(rows.map(row => row.answer)).toEqual(['42','42','local']);
    expect(fetcher.mock.calls.map(([url]) => url).sort()).toEqual([provider.baseUrl,neo.baseUrl.replace(/\/$/,'')].map(base => base + '/chat/completions').sort());
    for (const [url, opts] of fetcher.mock.calls) {
      if (url === provider.baseUrl + '/chat/completions') {
        expect(JSON.parse(String(opts?.body)).model).toBe('glimmer-open-gsq');
        continue;
      }
      expect(url).toBe('http://192.168.0.5:9001/v1/chat/completions');
      expect(opts?.body).not.toContain('personal');
      expect(JSON.parse(String(opts?.body))).toMatchObject({model:lead.modelId,temperature:0.7,thinking_budget_tokens:1024});
    }
  } finally { fetcher.mockRestore(); }
});
it('keeps the local reviewer when remote NeoHorse fails and Glimmer is unchecked', async () => {
  const run = vi.fn(async (peer: import('../atomic/bridge.js').PeerJob) => {
    if (peer.kind === 'lan') throw new Error('HTTP 503');
    return 'local';
  });
  const replies = await swarm({run,cancel:vi.fn()}, 's', false, [0,2], 'test', [], signal, vi.fn(), [],
    {auto:true,lan:true,onRoute:vi.fn()});
  expect(run.mock.calls.map(([peer]) => [peer.role,peer.kind,peer.lanProviderId])).toEqual([
    [0,'lan','neo-lan'],[2,'local',undefined],
  ]);
  expect(replies.map(row => row.answer)).toEqual(['local']);
});

it('rejects missing, invalid, disabled and offline NeoHorse LAN without falling through to Glimmer', async () => {
  const fetcher = vi.spyOn(globalThis,'fetch').mockRejectedValue(Error('unexpected network'));
  try {
    for (const s of [service(),service({offline:true},neo),service({cloudOnly:true},neo),
      service({}, {...neo,enabled:false}),service({}, {...neo,apiKey:''}),service({}, {...neo,baseUrl:'https://example.org/v1'})]) {
      await expect(consult(s,job,signal,vi.fn())).rejects.toThrow();
    }
    expect(fetcher).not.toHaveBeenCalled();
  } finally { fetcher.mockRestore(); }
});
