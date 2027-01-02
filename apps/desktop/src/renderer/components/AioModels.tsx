import { russian } from '../russian.js';

const guide = 'https://github.com/aktalascloud/nekko-agent/blob/main/docs/aio-gpt.md';
const sections = [
  ['E5 · Laya', 'agents'],
  ['Juggernaut Turbo V2', 'photo'],
  ['GPEN · GaterV3 · ClearReality', 'restore'],
  ['Wan 2.2 · RIFE', 'video'],
  ['Stable Audio 3', 'sfx'],
  ['ACE-Step 1.5 Turbo', 'music'],
  ['Tiny Vanya · TinyASR', 'voice'],
];

function ModelLink({ title, url = guide }: { title: string; url?: string }) {
  return <a className="inline-block py-2 text-sm text-ink-soft underline transition-colors hover:text-ink"
    href={url} rel="noreferrer" target="_blank"
    onClick={(e) => {
      e.preventDefault();
      void window.nekko.openPath(url).catch(() => {});
    }}>{title}</a>;
}

export function AioModels({ categories = false }: { categories?: boolean }) {
  const title = russian ? 'AIO GPT · Скачать модели и настроить папки' : 'AIO GPT · Download models and set up folders';
  if (!categories) return <ModelLink title={title} />;
  return <details className="py-2 text-sm text-ink-soft">
    <summary className="cursor-pointer transition-colors hover:text-ink">{title}</summary>
    <div className="flex flex-wrap gap-x-5">
      <ModelLink title={russian ? 'Все файлы и SHA-256' : 'All files and SHA-256'} />
      <ModelLink title="NeoHorse Precision · RX 580" url="https://huggingface.co/TalasCloud/NeoHorse-1-9B-Heretic-Polaris-Precision-GGUF" />
      {sections.map(([name, id]) => <ModelLink key={id} title={name} url={guide + '#' + id} />)}
    </div>
  </details>;
}
