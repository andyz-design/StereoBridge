// Per-device preferences in localStorage, every key prefixed "sb." (lang, role, delay, swap, hpf, pin,
// outbuf, ceil, fx, theme).  Private browsing may refuse storage: reads fall back, writes are dropped.
export const prefs = {
  get<T extends string | null>(k: string, d: T): string | T {
    try{ const v = localStorage.getItem('sb.' + k); return v === null ? d : v; }catch{ return d; }
  },
  set(k: string, v: string | number): void {
    try{ localStorage.setItem('sb.' + k, String(v)); }catch{ /* storage unavailable */ }
  },
};
