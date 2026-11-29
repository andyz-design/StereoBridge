// Light / dark: follows the system unless the user picked one in the top bar (saved as sb.theme).
// index.html sets data-theme before the first paint; this keeps it up to date afterwards.
import { prefs } from './prefs';
import { appStore, patch, type Theme } from './engine/store';

const dark = window.matchMedia('(prefers-color-scheme: dark)');

function apply(): void {
  const t = appStore.getState().theme;
  const isDark = t === 'dark' || (t === 'auto' && dark.matches);
  document.documentElement.setAttribute('data-theme', isDark ? 'dark' : 'light');
  const meta = document.querySelector('meta[name="theme-color"]');
  if(meta) meta.setAttribute('content', isDark ? '#000000' : '#F5F5F7');
}

export function setTheme(t: Theme): void {
  patch({theme: t});
  prefs.set('theme', t);
  apply();
}
export function cycleTheme(): void {
  const t = appStore.getState().theme;
  setTheme(t === 'auto' ? 'light' : t === 'light' ? 'dark' : 'auto');
}
export function initTheme(): void {
  const saved = prefs.get('theme', 'auto');
  patch({theme: saved === 'light' || saved === 'dark' ? saved : 'auto'});
  apply();
  try{ dark.addEventListener('change', apply); }catch{ /* old Safari */ }
}
