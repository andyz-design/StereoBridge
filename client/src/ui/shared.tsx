// Pieces used by both the device page and the control console.
import { useEffect, useState, type ReactNode } from 'react';
import { APP_VERSION } from '../version';
import { setLang, srv, useLang, useTr } from '../i18n';
import { cycleTheme } from '../theme';
import { toggle } from '../engine/engine';
import { isRear, layoutName, type Role } from '../engine/roles';
import { useApp } from '../engine/store';
import { Icon, Rich } from './controls';

export function cls(...parts: (string | false | null | undefined)[]): string { return parts.filter(Boolean).join(' '); }

export function TopBar({children}: {children?: ReactNode}) {
  const tr = useTr(), lang = useLang();
  const theme = useApp(s => s.theme);
  const other = lang === 'en' ? '中文' : 'EN';      // i18n-ok: each language's own name for itself
  const themeName = theme === 'auto' ? tr('跟随系统', 'System') : theme === 'dark' ? tr('深色', 'Dark') : tr('浅色', 'Light');
  return (
    <header className="topbar">
      <div className="topbar-in">
        <div className="brand">
          <span className="brand-mark"><Icon id="i-logo" /></span>
          <span>StereoBridge</span>
          <span className="brand-ver">{APP_VERSION.split('.').slice(0, 2).join('.')}</span>
        </div>
        <div className="topbar-space" />
        {children}
        <button type="button" id="themeBtn" className="bar-btn icon" onClick={cycleTheme}
                title={tr('外观：', 'Appearance: ') + themeName} aria-label={tr('外观：', 'Appearance: ') + themeName}>
          <Icon id={theme === 'auto' ? 'a-auto' : theme === 'dark' ? 'a-moon' : 'a-sun'} />
        </button>
        <button type="button" id="langBtn" className="bar-btn" lang={lang === 'en' ? 'zh-CN' : 'en'}
                aria-label={lang === 'en' ? '切换到中文' : 'Switch to English'}   /* i18n-ok: said in the language it switches to */
                onClick={() => setLang(lang === 'en' ? 'zh' : 'en')}>{other}</button>
      </div>
    </header>
  );
}

/** Says plainly what the PC is really sending: real multi-channel, or only stereo (never faked surround). */
export function SourceBanner({role}: {role: Role}) {
  const tr = useTr();
  const running = useApp(s => s.running), source = useApp(s => s.source);
  const show = running && !!source && (role === 'CONTROL' || isRear(role));
  if(!show || !source) return <div id="srcBanner" className="banner" hidden role="status" />;
  const layout = layoutName(source.layout);
  return (
    <div id="srcBanner" className={source.real_surround ? 'banner ok' : 'banner warn'} role="status">
      <div>
        <Rich text={source.real_surround
          ? tr('<b>真实多声道输入：' + layout + '</b>　输出格式：PCM 声道型 4.0 / 5.1（不是 Dolby Atmos）',
               '<b>Real multi-channel input: ' + layout + '</b> · Output: PCM channel-based 4.0 / 5.1 (not Dolby Atmos)')
          : tr('<b>当前不是真实 4.0 环绕声</b>（电脑只输出' + layout + '）',
               '<b>This is not real 4.0 surround</b> (the PC only outputs ' + layout + ')')} />
      </div>
      <div>{srv(source, 'note')}</div>
    </div>
  );
}

export function connectLabel(tr: (zh: string, en: string) => string, role: Role): string {
  return role === 'CONTROL' ? tr('连接控制面板', 'Connect control panel') : tr('开始接收并播放', 'Start playing');
}
export function stopLabel(tr: (zh: string, en: string) => string, role: Role): string {
  return role === 'CONTROL' ? tr('断开控制面板', 'Disconnect control panel') : tr('停止播放', 'Stop');
}

/** The one main action: start, or stop.  Only text inside (tests and screen readers read it as is). */
export function ConnectButton({compact}: {compact?: boolean}) {
  const tr = useTr();
  const running = useApp(s => s.running), role = useApp(s => s.role), sessionRole = useApp(s => s.sessionRole);
  const cur = running && sessionRole ? sessionRole : role;
  return (
    <button id="connect" type="button" onClick={toggle}
            className={cls('primary', running && 'stop', !running && cur === 'CONTROL' && 'for-panel', compact && 'compact')}>
      {running ? stopLabel(tr, cur) : connectLabel(tr, cur)}
    </button>
  );
}

export function Tips() {
  const tips = useApp(s => s.tips);
  return (
    <ul id="tips" className="tips" hidden={!tips.length} aria-live="polite">
      {tips.map((t, i) => <li key={i}>{t}</li>)}
    </ul>
  );
}

/** A short message from the control panel ("switched to …").  The text stays in place after it hides. */
export function Toast() {
  const toast = useApp(s => s.toast);
  const [shown, setShown] = useState(0);
  useEffect(() => {
    if(!toast) return;
    setShown(toast.seq);
    const t = window.setTimeout(() => setShown(0), 3800);
    return () => window.clearTimeout(t);
  }, [toast]);
  return (
    <div id="toast" key={toast ? toast.seq : 0} className="toast" role="status" aria-live="polite" hidden={!toast || shown !== toast.seq}>
      {toast ? toast.text : ''}
    </div>
  );
}

/** "Locate this device": the whole screen pulses for two seconds. */
export function Flash() {
  const flash = useApp(s => s.flash);
  const [shown, setShown] = useState(0);
  useEffect(() => {
    if(!flash) return;
    setShown(flash);
    const t = window.setTimeout(() => setShown(0), 2000);
    return () => window.clearTimeout(t);
  }, [flash]);
  return <div id="flash" key={flash} className="flash" hidden={!flash || shown !== flash} aria-hidden="true" />;
}
