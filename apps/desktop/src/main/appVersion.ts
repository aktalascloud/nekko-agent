import { execFileSync } from 'node:child_process';

/**
 * Release installers keep their stamped version. A local build reports the
 * newest reachable fork revision, falling back to legacy release tags.
 */
export function desktopVersion({ isPackaged, version, appPath }: { isPackaged: boolean; version: string; appPath: string }): string {
  if (isPackaged) return version;
  try {
    // Ignore nightlies, evidence tags and prereleases. Only tags reachable from
    // this checkout describe its release line, not a newer unrelated branch.
    const reachable = execFileSync('git', ['tag', '--merged', 'HEAD'], {
      cwd: appPath, encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'], timeout: 5000,
    }).trim().split('\n');
    const revisions = reachable.filter(t => /^v\d+\.\d+\.\d+-feravolt\.[1-9]\d{0,4}$/.test(t)
      && Number(t.split('-feravolt.')[1]) <= 65535);
    if (revisions.length) {
      return revisions.sort((a, b) => b.localeCompare(a, 'en', { numeric: true }))[0].slice(1);
    }
    const tags = reachable.filter(tag => /^v\d+\.\d+(?:\.\d+)?$/.test(tag))
      .sort((a, b) => {
        const left = a.slice(1).split('.').map(Number);
        const right = b.slice(1).split('.').map(Number);
        return (right[0] - left[0]) || (right[1] - left[1]) || ((right[2] ?? 0) - (left[2] ?? 0));
      });
    const tag = tags[0];
    if (!tag) return version;
    const parts = tag.slice(1).split('.');
    if (parts.length === 3) return parts.join('.');
    // A short tag names the line's release: v0.10 is 0.10.1000; before 0.10, v0.9 is 0.9.0.
    return `${parts.join('.')}.${Number(parts[1]) >= 10 ? 1000 : 0}`;
  } catch {
    // Source archives and machines without Git still launch, on the manifest version.
    return version;
  }
}
