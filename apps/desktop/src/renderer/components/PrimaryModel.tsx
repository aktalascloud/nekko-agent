import { useEffect, useState } from 'react';
import type { ProviderConfig } from '@nekko-agent/shared';
import { LAN, LAN_MODEL, NEO_LAN, NEO_LAN_MODEL, lanProvider } from '../../atomic/lan.js';
import { KILO, KILO_URL, kiloAgents, kiloSampling } from '../../atomic/kilo.js';
import { localModelName } from '../../atomic/dispatch.js';
import { russian } from '../russian.js';

type Choice = {
  providers: ProviderConfig[];
  provider?: string | null;
  model?: string | null;
  offline?: boolean;
  cloudOnly?: boolean;
  disabled?: boolean;
  choose: (provider: string, model: string) => void;
};

export function PrimaryModel({ providers, provider, model, offline, cloudOnly, disabled, choose }: Choice) {
  const [localOptions, setLocalOptions] = useState<{id:string; label:string; pid:string}[]>([]);
  const cloud = !offline && providers.some(p => p.enabled && p.id === KILO && p.baseUrl?.replace(/\/$/, '') === KILO_URL);
  const local = !cloudOnly && providers.some(p => p.enabled && p.id === 'nekko-engine');
  useEffect(() => {
    if (!local || !window.nekko.engineModels) return;
    let alive = true;
    void window.nekko.engineModels().then(models => {
      const choices = models.flatMap(m => {
        const name = localModelName(m.id);
        return name ? [{pid: 'nekko-engine', id: m.id, label: name + (russian ? ' · на ПК' : ' · local')}] : [];
      });
      if (alive) setLocalOptions(choices.sort((a,b) => a.label.localeCompare(b.label)));
    }).catch(() => {});
    return () => { alive = false; };
  }, [local]);
  const options = [
    ...(local ? localOptions : []),
    ...(!offline && !cloudOnly && lanProvider(providers, NEO_LAN) ? [{pid:NEO_LAN, id:NEO_LAN_MODEL, label:'NeoHorse LAN'}] : []),
    ...(!offline && !cloudOnly && lanProvider(providers) ? [{pid:LAN, id:LAN_MODEL, label:'LAN · ' + LAN_MODEL}] : []),
    ...(cloud ? kiloAgents.map(a => ({ pid: KILO, id: a.id, label: 'Kilo · ' + a.name })) : []),
  ];
  if (!options.length) return null;
  const selected = options.find(o => o.pid === provider && o.id === model);
  const sample = selected?.pid === KILO ? kiloSampling(selected.id) : {};
  const optionId = (o: {pid: string; id: string}) => o.pid === NEO_LAN ? NEO_LAN + ':' + o.id : o.id;
  const vision = selected?.pid === KILO ? kiloSampling(selected.id, true) : {};
  const params = Object.entries(sample);
  const number = (v: unknown) => Number(v).toLocaleString(russian ? 'ru' : 'en');
  return <div className="mb-2 min-w-0 space-y-1" data-primary-model>
    <label className="flex items-center gap-2">
      <span className="shrink-0 text-xs text-ink-soft">{russian ? 'Модель' : 'Primary model'}</span>
      <select className="quiet-field block min-w-0 flex-1 truncate text-xs" disabled={disabled}
        value={selected ? optionId(selected) : ''} onChange={e => {
          const next = options.find(o => optionId(o) === e.target.value);
          if (next) choose(next.pid, next.id);
        }}>
        {!selected && <option value="" disabled>{russian ? 'Выберите модель' : 'Select a model'}</option>}
        {options.map(o => <option key={optionId(o)} value={optionId(o)}>{o.label}</option>)}
      </select>
    </label>
    {params.length > 0 && <p className="text-xs text-ink-soft">{params.map(([name, value]) => (
      (name === 'temperature' && russian ? 'Температура' : name) + ' ' + number(value)
    )).join(' · ')}{'temperature' in vision && 'temperature' in sample && vision.temperature !== sample.temperature
      ? (russian ? ' · с фото ' : ' · with photos ') + number(vision.temperature) : ''}</p>}
    {selected?.pid === KILO && <p className="text-xs leading-relaxed text-ink-soft">{russian
      ? 'Kilo Free работает без роя. История чата и вложения передаются провайдеру, который может использовать их для обучения.'
      : 'Kilo Free works without a swarm. Chat history and attachments go to the provider and may be used for training.'}</p>}
  </div>;
}
