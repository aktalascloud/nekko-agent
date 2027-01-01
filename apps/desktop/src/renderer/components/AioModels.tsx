import { russian } from '../russian.js';

const guide = 'https://github.com/aktalascloud/nekko-agent/blob/main/docs/aio-gpt.md';
const sections = [
  ['MiniCPM5', 'minicpm5'],
  ['E5 · Laya', 'e5--laya'],
  ['MOSS · LoRA · MODNet', 'moss'],
  ['Wan 2.2', 'wan-22'],
  ['ACE-Step', 'ace-step'],
  ['Tiny Vanya · TinyASR · SA3', 'tiny-vanya--tinyasr--sa3'],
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
