import React, { useId, useState } from 'react';
import type { AppSettings } from '@nekko-agent/shared';
import { PROFILE_CATS, profileCat } from '../../profileCats.js';
import { activeProfile, saveProfile } from '../../profiles.js';
import { tx, useTexts } from '../../texts.js';
import { goToSettingsPanel } from '../settingsPanels.js';
import { radioKeys } from '../primitives/radioKeys.js';
import { ProfileCatGlyph, profileColor } from '../profiles/ProfileMark.js';

/** The cat your profile wears, the same on Account and on Look and layout. The one you pick hops once. */
export function YourCat({ settings, onMore = () => goToSettingsPanel('profile') }: { settings: AppSettings; onMore?: () => void }) {
  useTexts();
  const heading = useId();
  const profile = activeProfile(settings);
  const saved = profile.icon.kind === 'cat' ? profileCat(profile.icon.id).id : null;
  // Shown at once; the saved one again when the save ends, so a failed one goes back.
  const [picked, setPicked] = useState<string | null>(null);
  const [hopped, setHopped] = useState<string | null>(null);
  const id = picked ?? saved;
  const pick = async (next: string) => {
    if (next === id) return;
    setPicked(next);
    setHopped(next);
    await saveProfile({ ...profile, icon: { kind: 'cat', id: next } }, false);
    setPicked((now) => (now === next ? null : now));
  };
  return (
    <section aria-labelledby={heading} data-your-cat>
      <div className="flex items-center justify-between gap-4">
        <h3 id={heading} className="text-sm font-semibold">{tx('Your cat')}</h3>
        <button type="button" className="btn btn-quiet" onClick={onMore}>{tx('Colour or your own picture')}</button>
      </div>
      <p className="mt-(--q-tight) text-xs text-ink-faint" aria-live="polite">{id ? tx(profileCat(id).trait) : tx('You use your own picture. Pick a cat to wear it instead.')}</p>
      <div className="cat-choices" role="radiogroup" aria-label={tx('Your cat')} style={{ '--cat-tint': profileColor(profile) } as React.CSSProperties}>
        {PROFILE_CATS.map((cat, i) => (
          <button key={cat.id} type="button" role="radio" aria-checked={cat.id === id} tabIndex={cat.id === id || (!id && i === 0) ? 0 : -1} data-hop={cat.id === hopped || undefined} onKeyDown={radioKeys} onClick={() => void pick(cat.id)}>
            <span><ProfileCatGlyph cat={cat} size={52} /></span>{cat.name}
          </button>
        ))}
      </div>
    </section>
  );
}
