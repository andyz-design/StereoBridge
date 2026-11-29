// Two languages, always side by side in the code: tr('中文', 'English').
// tests/test_lfe_i18n.py checks that no Chinese text in src/ is written without its English twin.
import { useSyncExternalStore } from 'react';
import { prefs } from './prefs';

export type Lang = 'zh' | 'en';

let lang: Lang = (() => {
  const saved = prefs.get('lang', null);
  if(saved === 'zh' || saved === 'en') return saved;
  const nav = (navigator.languages && navigator.languages[0]) || navigator.language || '';
  return /^zh\b/i.test(nav) ? 'zh' : 'en';
})();

const listeners = new Set<() => void>();

export function getLang(): Lang { return lang; }
export function tr(zh: string, en: string): string { return lang === 'en' ? en : zh; }

/** A server message in the page's language (old servers send Chinese only). */
export function srv(obj: unknown, key: string): string {
  if(!obj || typeof obj !== 'object') return '';
  const o = obj as Record<string, unknown>;
  const en = o[key + '_en'];
  if(lang === 'en' && typeof en === 'string' && en) return en;
  const zh = o[key];
  return typeof zh === 'string' ? zh : '';
}

function applyDocument(): void {
  document.documentElement.lang = lang === 'en' ? 'en' : 'zh-CN';
  document.title = tr('StereoBridge · 多设备环绕声', 'StereoBridge · Multi-device surround');
}

export function setLang(next: Lang): void {
  if(next === lang) return;
  lang = next;
  prefs.set('lang', lang);
  applyDocument();
  listeners.forEach(f => f());
}

/** Runs after every language switch (the engine re-words its status, the room its tags). */
export function onLang(f: () => void): () => void {
  listeners.add(f);
  return () => { listeners.delete(f); };
}

/** Components call this so they render again when the language changes. */
export function useTr(): typeof tr {
  useSyncExternalStore(onLang, getLang);
  return tr;
}
export function useLang(): Lang {
  return useSyncExternalStore(onLang, getLang);
}

applyDocument();
