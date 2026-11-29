// The Windows desktop client: always the control console.  It starts the audio service itself, so there
// is no role to choose and no code to type - only a short wait while the service comes up.
import { useEffect, useRef, useState } from 'react';
import { useTr } from '../i18n';
import { connectPanel, restartServer } from '../desktop';
import { setPin } from '../engine/engine';
import { useApp } from '../engine/store';
import { Console, ConsoleHead, JoinCard } from './Console';
import { Icon, Sheet } from './controls';
import { Flash, Toast, TopBar, cls } from './shared';

const NO_LOG: string[] = [];

function LogSheet({onClose}: {onClose: () => void}) {
  const tr = useTr();
  const log = useApp(s => s.desktop ? s.desktop.log : NO_LOG);
  const ref = useRef<HTMLPreElement>(null);
  useEffect(() => { const el = ref.current; if(el) el.scrollTop = el.scrollHeight; }, [log]);
  return (
    <Sheet title={tr('音频服务日志', 'Audio service log')} onClose={onClose} closeLabel={tr('关闭', 'Close')}>
      <pre className="log" ref={ref}>{log.length ? log.join('\n') : tr('还没有输出。', 'No output yet.')}</pre>
      <div className="btns">
        <button type="button" className="btn" onClick={() => { void restartServer(); }}><Icon id="a-restart" />{tr('重启音频服务', 'Restart the audio service')}</button>
      </div>
    </Sheet>
  );
}

/** Shown instead of the console while there is nothing to control yet. */
function Gate({onLog}: {onLog: () => void}) {
  const tr = useTr();
  const d = useApp(s => s.desktop), status = useApp(s => s.status), pin = useApp(s => s.pin);
  const phase = d ? d.phase : 'starting';
  let title: string, text: string, busy = false, retry = false, askPin = false;
  if(phase === 'starting'){
    title = tr('正在启动音频服务…', 'Starting the audio service…');
    text = tr('首次启动需要几秒钟。Windows 防火墙询问时请选择“允许”，手机才能连上这台电脑。',
              'The first start takes a few seconds. If Windows Firewall asks, choose "Allow" so phones can reach this PC.');
    busy = true;
  }else if(phase === 'failed' || phase === 'stopped'){
    title = tr('音频服务没有运行', 'The audio service is not running');
    text = (d && d.error) || tr('服务意外退出了。可以查看日志了解原因，然后重试。', 'The service exited unexpectedly. Check the log for the reason, then try again.');
    retry = true;
  }else if(d && (!d.pin || (!d.managed && status.cls === 'bad'))){
    // a service somebody else started: its pairing code may not be the one this program can read
    title = tr('输入配对码', 'Enter the pairing code');
    text = (status.cls === 'bad' ? status.hint + ' ' : '') +
      tr('这台电脑上已经有一个 StereoBridge 服务在运行（不是由本窗口启动的）。请输入它窗口里显示的 6 位配对码。',
         'A StereoBridge service is already running on this PC (not started by this window). Enter the 6-digit pairing code shown in its window.');
    askPin = true;
  }else if(status.cls === 'bad'){
    title = status.label; text = status.hint; retry = true;
  }else{
    title = tr('正在连接控制面板…', 'Connecting the control panel…');
    text = tr('马上就好。', 'Just a moment.');
    busy = true;
  }
  return (
    <div className="gate">
      <div className="gate-box">
        <div className="gate-mark"><Icon id="i-logo" /></div>
        <h1>{title}</h1>
        <p>{text}</p>
        {askPin && (
          <div className="pin-wrap">
            <Icon id="i-key" />
            <input id="pin" type="text" autoComplete="off" spellCheck={false} inputMode="numeric" maxLength={6} autoFocus
                   placeholder={tr('6 位数字', '6 digits')} value={pin} onChange={(e) => setPin(e.target.value)}
                   onKeyDown={(e) => { if(e.key === 'Enter' && /^\d{6}$/.test(pin)) connectPanel(pin); }} />
          </div>
        )}
        {busy && <div className="spinner" aria-hidden="true" />}
        <div className="btns">
          {askPin && <button type="button" className="btn on" disabled={!/^\d{6}$/.test(pin)} onClick={() => connectPanel(pin)}>{tr('连接', 'Connect')}</button>}
          {retry && <button type="button" className="btn on" onClick={() => { void restartServer(); }}><Icon id="a-restart" />{tr('重试', 'Try again')}</button>}
          <button type="button" className="btn" onClick={onLog}><Icon id="a-log" />{tr('查看日志', 'Show log')}</button>
        </div>
      </div>
    </div>
  );
}

export function DesktopApp() {
  const tr = useTr();
  const d = useApp(s => s.desktop);
  const running = useApp(s => s.running), sessionRole = useApp(s => s.sessionRole), hasJoin = useApp(s => s.join.length > 0);
  const devices = useApp(s => s.ctl && s.ctl.devices ? s.ctl.devices.length : 0);
  const [sheet, setSheet] = useState<'log' | 'join' | null>(null);
  const live = running && sessionRole === 'CONTROL' && !!d && d.phase === 'running';
  const phase = d ? d.phase : 'starting';
  const chip = phase === 'running'
    ? {c: 'ok', t: tr(`音频服务运行中 · 端口 ${d ? d.port : ''}`, `Audio service running · port ${d ? d.port : ''}`)}
    : phase === 'starting' ? {c: 'warn', t: tr('正在启动音频服务…', 'Starting the audio service…')}
    : {c: 'bad', t: tr('音频服务未运行', 'Audio service not running')};
  return (
    <>
      <TopBar>
        <span className={cls('bar-status', chip.c)}>{chip.t}</span>
        {live && hasJoin && <button type="button" className={cls('bar-btn', devices === 0 && 'attn')} onClick={() => setSheet('join')}><Icon id="i-qr" />{tr('添加设备', 'Add a device')}</button>}
        <button type="button" className="bar-btn icon" onClick={() => setSheet('log')} title={tr('音频服务日志', 'Audio service log')} aria-label={tr('音频服务日志', 'Audio service log')}><Icon id="a-log" /></button>
      </TopBar>
      <main id="main" className="layout wide">
        {live ? <><ConsoleHead standalone={false} /><Console /></> : <Gate onLog={() => setSheet('log')} />}
      </main>
      {sheet === 'log' && <LogSheet onClose={() => setSheet(null)} />}
      {sheet === 'join' && (
        <Sheet title={tr('添加设备', 'Add a device')} onClose={() => setSheet(null)} closeLabel={tr('关闭', 'Close')}>
          <JoinCard />
        </Sheet>
      )}
      <Toast />
      <Flash />
    </>
  );
}
