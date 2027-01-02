import { russian } from '../russian.js';

const guide = 'https://huggingface.co/FeraVolt/Nekko-AIO-Models';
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
  const title = russian ? 'Модели и установка · Hugging Face' : 'Models and setup · Hugging Face';
  if (!categories) return <ModelLink title={title} />;
  return <details className="py-2 text-sm text-ink-soft">
    <summary className="cursor-pointer transition-colors hover:text-ink">{title}</summary>
    <div className="flex flex-wrap gap-x-5">
      <ModelLink title={russian ? 'Все файлы и SHA-256' : 'All files and SHA-256'} />
      <ModelLink title="Muse Glimmer 1.5 · R3" url={guide + '#chat'} />
      {sections.map(([name, id]) => <ModelLink key={id} title={name} url={guide + '#' + id} />)}
    </div>
  </details>;
}
