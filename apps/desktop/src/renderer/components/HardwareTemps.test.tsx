import { describe, expect, it, vi } from 'vitest';
import { formatTemperature, modelGpu, temperatureTone } from '@nekko-agent/shared';
vi.mock('../store.js', () => ({ useStore: (select: (s: unknown) => unknown) => select({ settings: {} }) }));
import { hardwareRows } from './MonitorsDock.js';

const on = { cpu: true, memory: true, gpu: true, vram: true };
const system = { cpuPct: 20, cpuCores: 8, memUsedMB: 4096, memTotalMB: 16384 };
const gpu = (devices: Array<{ name: string; temperatureC?: number }>) => ({ source: 'nvidia-smi' as const, totalMB: 1, usedMB: 0, freeMB: 1, devices: devices.map((d) => ({ ...d, memoryTotalMB: 1, memoryUsedMB: 0, memoryFreeMB: 1, utilizationPct: 5 })) });

describe('Hardware monitor temperatures', () => {
  it('puts each sensor in its own row', () => {
    const rows = hardwareRows(on, { ...system, temps: { cpuC: 61, memoryC: 44 } }, gpu([{ name: 'RTX 5090', temperatureC: 50 }]));
    expect(rows.map((r) => [r.label, r.temp])).toEqual([['CPU', 61], ['Memory', 44], ['GPU 1: RTX 5090', 50], ['VRAM', undefined]]);
  });

  it('lets the board GPU sensor fill in only for a lone GPU without its own reading', () => {
    expect(hardwareRows(on, { ...system, temps: { gpuC: 70 } }, gpu([{ name: 'Radeon' }]))[2].temp).toBe(70);
    expect(hardwareRows(on, { ...system, temps: { gpuC: 70 } }, gpu([{ name: 'A' }, { name: 'B' }])).slice(2, 4).map((r) => r.temp)).toEqual([undefined, undefined]);
    expect(hardwareRows(on, { ...system, temps: { gpuC: 70 } }, gpu([{ name: 'A', temperatureC: 40 }]))[2].temp).toBe(40);
  });

  it('gives a laptop both GPUs, the integrated one with its own memory row', () => {
    const both = gpu([{ name: 'RTX 5070 Ti' }]);
    both.devices.push({ name: 'Intel Arc', memoryTotalMB: 18432, memoryUsedMB: 3072, memoryFreeMB: 15360, utilizationPct: 48, outsideTotals: true } as never);
    expect(hardwareRows(on, system, both).slice(2).map((r) => [r.label, r.text])).toEqual([
      ['GPU 1: RTX 5070 Ti', '5%'], ['GPU 2: Intel Arc', '48%'], ['VRAM', '0.0 / 0.0 GiB (0%)'], ['GPU 2 memory', '3.0 / 18.0 GiB (17%)'],
    ]);
    const only = { source: 'windows' as const, unified: true, totalMB: 18432, usedMB: 3072, freeMB: 15360, devices: [{ name: 'Intel Arc', memoryTotalMB: 18432, memoryUsedMB: 3072, memoryFreeMB: 15360, utilizationPct: 48 }] };
    expect(hardwareRows(on, system, only).slice(2).map((r) => [r.label, r.text])).toEqual([['GPU 1: Intel Arc', '48%'], ['GPU memory', '3.0 / 18.0 GiB (17%)']]);
    // For showing only: models are not placed by it, so no memory pool for them.
    expect(modelGpu(only)).toBeNull();
    expect(modelGpu(both)).toBe(both);
  });

  it('shows nothing where there is no sensor or the monitor is off', () => {
    expect(hardwareRows(on, system, null).map((r) => r.temp)).toEqual([undefined, undefined, undefined, undefined]);
    expect(hardwareRows({ ...on, cpu: false }, { ...system, temps: { cpuC: 60 } }, null)[0].temp).toBeUndefined();
    expect(formatTemperature(undefined)).toBeNull();
    expect(formatTemperature(61.6)).toBe('62°C');
    expect([79, 80, 90].map(temperatureTone)).toEqual(['ok', 'warn', 'hot']);
  });
});
