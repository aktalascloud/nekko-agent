import React, { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import type { Session } from '@nekko-agent/shared';
import { localModelName } from '../../atomic/dispatch.js';
import { KILO, kiloAgents } from '../../atomic/kilo.js';
import { cloudAdvice, localAdvice, mergeNotes, parseReview, relevantNotes, reviewInput, semanticNotes, type Note } from '../../atomic/rsi.js';
import { roles, swarm, type Worker } from '../../atomic/swarm.js';
import { pickerPlacement } from './agent-console/pickerPlacement.js';
import { composerMenuAnchor } from './composerMenu.js';
import { useStore } from '../store.js';

type Brain = { providerId: string; modelId: string };
type Summary = { used: string[]; added: string[]; updated: string[] };
const status = {queued:'Ожидает', running:'Отвечает', done:'Готово', failed:'Ошибка', cancelled:'Отменён'};
const empty = (): Summary => ({ used:[], added:[], updated:[] });
function readNotes(key: string): Note[] {
  try { return mergeNotes([], JSON.parse(localStorage.getItem(key) ?? '[]').reverse()); }
  catch { return []; }
}
function write(key: string, value: unknown) { localStorage.setItem(key, JSON.stringify(value)); }
function enabled(key: string) { return localStorage.getItem(key + '.enabled') !== 'false'; }
const safe = (s: Session) => !s.incognito && !s.parentSessionId && !s.home?.deviceId && !s.imported &&
  (s.privacy?.mode ?? useStore.getState().settings?.privacyMode ?? 'off') === 'off';

export function useAtomicPanel(sessionId: string, chat: Session | null, remote: boolean, primary?: () => React.ReactNode, modelId?: string | null) {
  const bridge = typeof window === 'undefined' ? undefined : window.nekkoChrome?.atomic;
  const [profile, setProfile] = useState('');
  const [open, setOpen] = useState(false);
  const [selected, setSelected] = useState<number[]>(() => kiloAgents.map((_, i) => i));
  const [mode, setMode] = useState<'off'|'local'|'cloud'>('off');
  const [automatic, setAutomatic] = useState(true);
  const [routed, setRouted] = useState<boolean | null>(null);
  const [workers, setWorkers] = useState<Worker[]>([]);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const [summary, setSummary] = useState<Summary>(empty);
  const [revision, refresh] = useState(0);
  const active = useRef<AbortController | null>(null);
  const epoch = useRef(0);
  const reviews = useRef(new Set<string>());
  const vectors = useRef(new Map<string, number[]>());
  function stopReviews() {
    vectors.current = new Map();
    for (const id of reviews.current) bridge?.cancel(id);
    reviews.current.clear();
    setMessage('');
  }
  const menu = useRef<HTMLDivElement>(null);
  const popup = useRef<HTMLDivElement>(null);
  const [anchor, setAnchor] = useState<React.CSSProperties>({left: 12, bottom: 12});
  const privacy = useStore(s => s.settings?.privacyMode);
  const available = bridge && !remote && chat && chat.id === sessionId && safe(chat);
  const key = 'nekko.atomic.rsi.v1.' + profile + '.' + (chat?.memory === 'project' ? 'project.' + chat.workspaceId : 'all');
  const canLearn = available && profile && !chat.cloudOnly && chat.memory !== 'off' &&
    (chat.memory !== 'project' || chat.workspaceId);
  const learning = !!canLearn && enabled(key);
  const notes = open && canLearn ? readNotes(key) : [];
  const history = key + '.turns';
  function cancel() { active.current?.abort(); }
  useEffect(() => {
    const generation = ++epoch.current;
    setOpen(false); setMode('off'); setRouted(null); setAutomatic(true); setWorkers([]); setSummary(empty()); setMessage(''); setBusy(false); setProfile('');
    if (available) void window.nekko.profilesList().then(s => {
      if (generation === epoch.current) setProfile(s.activeProfileId || 'default');
    }).catch(() => {});
    return () => { ++epoch.current; cancel(); stopReviews(); };
  }, [sessionId, !!available, privacy, chat?.workspaceId, chat?.memory, chat?.cloudOnly]);
  useEffect(() => {
    if (!profile || !available || !learning) return;
    try {
      const last = JSON.parse(localStorage.getItem(history) ?? '[]').find((r: {chat:string}) => r.chat === sessionId);
      setSummary(last?.data ?? empty());
    } catch { setSummary(empty()); }
  }, [history, sessionId, learning]);
  useLayoutEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => {
      if (!menu.current?.contains(e.target as Node) && !popup.current?.contains(e.target as Node)) setOpen(false);
    };
    const escape = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpen(false); };
    const position = () => {
      if (menu.current) setAnchor(pickerPlacement(composerMenuAnchor(menu.current), innerWidth, innerHeight, 376, 112));
    };
    const resize = typeof ResizeObserver === 'function' ? new ResizeObserver(position) : null;
    if (menu.current) resize?.observe(menu.current.closest('[data-unified-composer]') ?? menu.current);
    const scroll = (e: Event) => { if (!(e.target instanceof Node && popup.current?.contains(e.target))) position(); };
    position();
    document.addEventListener('mousedown', close);
    document.addEventListener('keydown', escape);
    window.addEventListener('resize', position);
    window.addEventListener('scroll', scroll, true);
    return () => {
      resize?.disconnect();
      document.removeEventListener('mousedown', close);
      document.removeEventListener('keydown', escape);
      window.removeEventListener('resize', position);
      window.removeEventListener('scroll', scroll, true);
    };
  }, [open]);

  async function prepare(brain: Brain, question: string, plain: boolean) {
    if (!available || !chat || !bridge || ![KILO,'nekko-engine'].includes(brain.providerId) || !plain || !question.trim()) return;
    if (active.current) throw new Error('Дождитесь ответа Роя или остановите его.');
    const generation = epoch.current;
    const local = brain.providerId === 'nekko-engine';
    const records = learning ? readNotes(key) : [];
    const cache = vectors.current;
    const relevant = local && records.length ? await semanticNotes(records, question, cache, async texts => {
      if (cache !== vectors.current) throw Error('Чат изменился.');
      const id = crypto.randomUUID();
      reviews.current.add(id);
      try {
        return JSON.parse(await bridge.run({ id, sessionId, kind:'embed', role:0, input:JSON.stringify(texts) }, () => {}));
      } finally { reviews.current.delete(id); }
    }) : relevantNotes(records, question);
    if (epoch.current !== generation || cache !== vectors.current) throw Error('Чат изменился.');
    const advice = local ? localAdvice(relevant) : cloudAdvice(records, question);
    const used = local ? relevant.map(n => n.text) : advice.split('\n').filter(Boolean);
    const previous = [...chat.messages].reverse().find(m => m.role === 'assistant');
    let candidates: {role:string; answer:string}[] = [];
    if (mode !== 'off' && !selected.length) throw new Error('Выберите хотя бы одного участника Роя.');
    if (mode !== 'off') {
      if ((mode === 'cloud' && chat.offline) || (mode === 'local' && chat.cloudOnly)) throw new Error('Проверьте режим сети чата.');
      if (!local && mode === 'local') throw new Error('Локальный Рой доступен с локальной основной моделью.');
      const controller = new AbortController();
      active.current = controller;
      setBusy(true); setOpen(false); setMessage('');
      try {
        setWorkers([]);
        setRouted(null);
        candidates = await swarm(bridge, sessionId, mode === 'cloud', selected, question, records, controller.signal, setWorkers, relevant, {
          auto: automatic && !chat.cloudOnly, localModel: local ? brain.modelId : undefined, onRoute: setRouted,
        });
      } finally {
        active.current = null;
        setBusy(false);
      }
    } else setWorkers([]);
    if (epoch.current !== generation) throw new Error('Чат изменился.');
    const brief = candidates.length ? JSON.stringify(candidates) : '';
    const body = [advice, brief && 'Предложения участников роя в JSON. Проверьте их перед ответом.\n' + brief].filter(Boolean).join('\n');
    setSummary({ ...empty(), used });
    async function review() {
      if (!learning || epoch.current !== generation || !enabled(key)) return;
      const id = crypto.randomUUID();
      reviews.current.add(id);
      try {
        const current = await window.nekko.getSession(sessionId, {pictures:'refs'});
        if (!current || !safe(current) || current.cloudOnly || current.memory === 'off' || current.turnFailure) return;
        const last = [...current.messages].reverse().find(m => m.role === 'assistant' && m.content);
        if (!last || last.id === previous?.id) return;
        const data = reviewInput(question, last.content, previous?.content ?? '', brief);
        if (!data || epoch.current !== generation || !reviews.current.has(id)) return;
        setMessage('Проверяю, что запомнить…');
        const raw = await bridge!.run({id, sessionId, kind:'review', role:0, localModel: local ? brain.modelId : undefined, input:JSON.stringify({...data, existing: relevant})}, () => {});
        if (epoch.current !== generation || !enabled(key) || !reviews.current.has(id)) return;
        const currentNotes = readNotes(key);
        const next = mergeNotes(currentNotes, parseReview(raw, question));
        const change = { ...empty(), used };
        for (const note of next) {
          const old = currentNotes.find(n => note.key === n.key);
          if (!old) change.added.push(note.text);
          else if (old.text !== note.text) change.updated.push(note.text);
        }
        write(key, next);
        const turns = JSON.parse(localStorage.getItem(history) ?? '[]');
        write(history, [{chat:sessionId, answer:last.id, data:change}, ...turns].slice(0,120));
        setSummary(change); setMessage(''); refresh(n => n+1);
      } catch {
        if (reviews.current.has(id) && epoch.current === generation) setMessage('RSI не удалось обновить память. Проверьте локальную модель.');
      } finally { reviews.current.delete(id); }
    }
    return { context: body ? {...brain, body} : undefined, review };
  }

  const localName = localModelName(modelId ?? '');
  const auto = automatic && !chat?.cloudOnly && selected.length > 1;
  const modes = [
    ['off', 'Выкл.'],
    ...(!chat?.cloudOnly ? [['local', 'На ПК']] : []),
    ...(!chat?.offline ? [['cloud', 'Kilo Free']] : []),
  ];
  const control = available && <div ref={menu} className="relative flex shrink-0 items-center gap-1" data-atomic-controls>
    <button type="button" className="ctl-menu lifted-chip whitespace-nowrap" aria-expanded={open} onClick={() => setOpen(!open)}>
      Рой{mode !== 'off' && (auto ? ' · авто' : ' · ' + selected.length)}
    </button>
    {busy && <button type="button" className="ctl-menu lifted-chip" aria-label="Остановить рой" onClick={cancel}>Стоп</button>}
    {open && createPortal(<div ref={popup} data-atomic-panel style={anchor} role="region" aria-label="Настройки роя"
      className="quiet-popover fixed z-[100] overflow-y-auto overscroll-contain p-3 text-sm"
      onKeyDown={e => { e.stopPropagation(); if (e.key === 'Escape') { setOpen(false); menu.current?.querySelector('button')?.focus(); } }}>
      {primary?.()}
      <div className="flex items-center gap-2">
        <span className="font-medium">Рой</span>
        <div className="ml-auto inline-flex max-w-full flex-wrap gap-1 rounded-xl bg-surface-2 p-1" role="group" aria-label="Режим роя">
          {modes.map(([value, label]) => <button key={value} type="button" data-swarm-mode={value}
            aria-pressed={value === mode} disabled={busy}
            className={'rounded-lg px-3 py-1 text-xs font-medium transition-colors ' +
              (value === mode ? 'bg-surface text-accent shadow-sm' : 'text-ink-soft hover:text-ink')}
            onClick={() => setMode(value as typeof mode)}>{label}</button>)}
        </div>
      </div>
      {mode !== 'off' && <>
        {mode === 'cloud' && <p className="mt-2 text-xs leading-snug text-ink-soft">
          Kilo получит вопрос и общие правила RSI. Их могут использовать для обучения.
        </p>}
        {mode === 'local' && <p className="mt-2 text-xs leading-snug text-ink-soft">
          {localName ? localName + ' выполняет роли по очереди.' : 'Выберите Muse или Swift основной моделью.'}
        </p>}
        {!chat.cloudOnly && <label className="mt-2 flex cursor-pointer items-center gap-2 text-xs"
          title="Если Laya недоступна, ответят все отмеченные участники.">
          <input type="checkbox" className="shrink-0 accent-accent" checked={automatic} disabled={busy}
            onChange={e => setAutomatic(e.target.checked)} />
          Автовыбор
          <span className="ml-auto min-w-0 text-right text-ink-soft">
            {auto ? 'Laya выберет двоих' : selected.length === 1 ? 'Один участник' : 'Все отмеченные'}
          </span>
        </label>}
        <details className="mt-1" key={mode + String(automatic)} open={mode === 'cloud' || !automatic}>
          <summary className="cursor-pointer py-1 text-sm font-medium">{mode === 'cloud' ? 'Модели' : 'Роли'} · {selected.length} из {kiloAgents.length}</summary>
          <div className={mode === 'local' ? 'grid grid-cols-2 gap-x-2' : 'flex flex-col'}>
            {kiloAgents.map((a,i) => <label key={a.id} className="flex min-w-0 cursor-pointer items-center gap-2 rounded-lg px-1 py-1 text-xs hover:bg-surface-2"
              title={mode === 'cloud' ? (a.score != null ? 'Индекс интеллекта AA ' + a.score.toFixed(1).replace('.', ',')
                : a.hle != null ? 'HLE ' + (a.hle * 100).toFixed(1).replace('.', ',') + '%' : 'Без оценки AA и HLE') : undefined}>
              <input className="shrink-0 accent-accent" type="checkbox" checked={selected.includes(i)}
                disabled={busy || (selected.length === 1 && selected.includes(i))}
                onChange={e => setSelected(e.target.checked ? [...selected,i].sort((a,b) => a-b) : selected.filter(n => n !== i))}/>
              {mode === 'cloud' && <span className="min-w-0 break-words font-medium leading-snug">{a.name}</span>}
              <span className={mode === 'cloud' ? 'ml-auto shrink-0 text-ink-soft' : 'min-w-0 break-words'}>{roles[i]}</span>
            </label>)}
          </div>
        </details>
      </>}
      {canLearn && <details className="mt-1" data-version={revision}><summary className="cursor-pointer py-1 font-medium">Память RSI · {notes.length}</summary>
        <label className="my-2 flex gap-2"><input type="checkbox" checked={learning} onChange={e => {
          stopReviews(); write(key+'.enabled',e.target.checked); refresh(n => n+1);
        }}/>Анализировать ответы локально</label>
        <p className="text-xs text-ink-soft">Неко сохраняет выводы на этом ПК без шифрования. RSI передаёт в Kilo только общие правила. Локальная модель может повторить сведения из памяти в ответе или рассуждении. Они сохраняются в чате.</p>
        {notes.map(note => <div className="mt-2 flex items-start justify-between gap-2" key={note.key}>{note.text}
          <button className="btn btn-ghost text-xs" onClick={() => {
            stopReviews(); write(key, notes.filter(n => n.key !== note.key)); localStorage.removeItem(history); setSummary(empty()); refresh(n=>n+1);
          }}>Удалить</button></div>)}
        <button className="btn btn-ghost mt-2 text-xs" onClick={() => {
          if (!window.confirm('Очистить память RSI и сводки этого профиля?')) return;
          stopReviews(); localStorage.removeItem(key); localStorage.removeItem(history); setSummary(empty()); refresh(n=>n+1);
        }}>Очистить память</button>
      </details>}
    </div>, document.body)}
  </div>;
  const activity = available && workers.length > 0 && <details className="min-w-0 max-w-full text-xs text-ink-soft" data-atomic-activity>
    <summary>Рой {workers.filter(w => w.status === 'done').length}/{workers.length}{busy ? ' · работают' : workers.some(w => w.status === 'failed') ? ' · есть ошибки' : ''}</summary>
    {routed !== null && <p className="mt-2">{routed ? 'Участников выбрала Laya на ПК.' : 'Laya недоступна. Работают отмеченные участники.'}</p>}

    {workers.map(w => <details key={w.role} className="mt-2">
      <summary>{w.label} · {status[w.status]}</summary>
      <p className="max-h-44 overflow-auto whitespace-pre-wrap break-words">{w.answer || status[w.status]}</p>
    </details>)}
  </details>;
  const report = learning && (message || summary.used.length + summary.added.length + summary.updated.length > 0) &&
    <details className="min-w-0 max-w-full text-xs text-ink-soft" data-rsi-summary>
      <summary>Память · {message || [summary.used.length && 'взято ' + summary.used.length, summary.added.length && '+' + summary.added.length, summary.updated.length && 'обновлено ' + summary.updated.length].filter(Boolean).join(' · ')}</summary>
      {([['В контексте',summary.used],['Запомнила',summary.added],['Обновила',summary.updated]] as const).map(([title, lines]) =>
        lines.length > 0 && <div key={title}><strong>{title}</strong>{lines.map((v,i) => <p key={i}>{v}</p>)}</div>)}
    </details>;
  return { control, activity, report, prepare, busy, enabled: available && mode !== 'off' };
}
