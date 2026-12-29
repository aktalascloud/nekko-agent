// Match a task to a role, never to an arbitrary URL, tool, or model from the text.
const labels = ['analysis', 'writing', 'review', 'research', 'testing', 'architecture', 'programming'];
const skills = [
  'Calculate a numerical answer, solve a math problem, interpret data or compute statistics',
  'General questions, translation or writing prose',
  'Audit code, find defects and security risks',
  'Research sources and verify facts',
  'Design test cases and reproduce crashes',
  'Software architecture and system design',
  'Implement or optimize a program in a programming language',
];

export function routingRequest(input: string, selected: number[]) {
  const roles = [...new Set(selected)];
  if (roles.length < 2 || !roles.every(i => Number.isInteger(i) && i >= 0 && i < skills.length)) {
    throw new Error('Неверный список участников роя.');
  }
  return {
    model: 'laya-multilingual',
    state: input.slice(0, 4096),
    questions: {
      lead: {
        type: 'choice', instructions: 'Which specialist should handle the user request?',
        criteria: Object.fromEntries(roles.map(i => [labels[i], skills[i]])),
      },
    },
  };
}

export function assignedRoles(choice: unknown, allowed: number[], limit = 3) {
  // A single Laya pass returns a probability for each eligible role.
  let result: { choice?: string; probabilities?: Record<string, number> } = {};
  if (typeof choice !== 'string') return [];
  if (choice.startsWith('{')) {
    try { result = JSON.parse(choice); } catch { return []; }
  } else result.choice = choice;
  const eligible = [...new Set(allowed)].filter(i => Number.isInteger(i) && !!labels[i]);
  const lead = eligible.find(i => result.choice === labels[i]);
  if (lead === undefined) return [];
  const score = (i: number) => {
    const value = result.probabilities?.[labels[i]];
    return typeof value === 'number' && Number.isFinite(value) ? value : -1;
  };
  const rest = eligible.filter(i => i !== lead).sort((a, b) => score(b) - score(a));
  return [lead, ...rest].slice(0, limit);
}

export function localPack(model: string) {
  const leaf = model.replaceAll('\\', '/').split('/').at(-1)?.toLowerCase().replace(/\.gguf$/, '');
  if (leaf === 'neohorse_1-9b-gsq-rco-iq4_xs' || leaf === 'neohorse-precision' || leaf === 'neohorse_precision') return 'NeoHorse';
  if (leaf === 'minicpm5-15b-a2.5b-abliterated-fit-iq3_xxs') return 'MiniCPM5';
  if (/(?:^|[\\/])Muse-Glimmer-1\.5-30B-(?:Uncensored-(?:GSQ-RCO-IQ2_S|IQ2_S-RU-RDNA2(?:-R3)?)|GSQ-RCO-IQ2_XS-R1(?:-RDNA2)?)(?:\.gguf)?$/i.test(model)) return 'Muse';
  if (/(?:^|[\\/])Swift-Qwen4-35B-A3B-Uncensored-Heretic-GSQ-RCO-IQ3_S-00001-of-00002(?:\.gguf)?$/i.test(model)) return 'Swift';
  return undefined;
}

export function localModelName(model: string) {
  const pack = localPack(model);
  if (pack === 'NeoHorse') return 'NeoHorse 1 · 9B';
  if (pack === 'MiniCPM5') return 'MiniCPM5 · 15B';
  if (pack === 'Swift') return 'Swift Qwen4';
  if (pack !== 'Muse') return undefined;
  if (model.includes('IQ2_S-RU-RDNA2-R3')) return 'Muse Glimmer 1.5 · RU RDNA2 R3';
  if (model.includes('IQ2_S-RU-RDNA2')) return 'Muse Glimmer 1.5 · RU RDNA2';
  if (model.includes('IQ2_XS-R1')) return model.includes('R1-RDNA2') ? 'Muse Glimmer 1.5 · R1 RDNA2' : 'Muse Glimmer 1.5 · R1';
  return 'Muse Glimmer 1.5 · IQ2_S';
}

export function localPeer(models: {id:string; path:string}[], preferred?: string | null) {
  const available = models.filter(m => localPack(m.path));
  return available.find(m => m.id === preferred) ?? available.find(m => localPack(m.path) === 'NeoHorse') ?? available.find(m => localPack(m.path) === 'MiniCPM5') ?? available.find(m => localPack(m.path) === 'Muse') ?? available[0];
}
