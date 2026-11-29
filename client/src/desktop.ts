// The Windows desktop client (src-tauri): the shell starts the Python audio service, watches it and
// tells this page where it listens and what the pairing code is.  The page then connects to it over the
// same websocket a browser uses - the client holds no audio logic of its own.
//
// Loaded only inside the desktop app (main.tsx), so a browser never downloads the Tauri bindings.
import { invoke } from '@tauri-apps/api/core';
import { listen } from '@tauri-apps/api/event';
import { isRunning, selectRole, setPin, setServer, start } from './engine/engine';
import { appStore, patch, type DesktopState } from './engine/store';

interface ServerStatus {
  phase: DesktopState['phase'];
  managed: boolean;
  port: number;
  pin: string | null;
  error: string | null;
}
const LOG_LINES = 400;

function apply(s: ServerStatus): void {
  const prev = appStore.getState().desktop;
  patch({desktop: {phase: s.phase, managed: s.managed, port: s.port, pin: s.pin, error: s.error, log: prev ? prev.log : []}});
  if(s.phase !== 'running') return;
  setServer('127.0.0.1:' + s.port);
  if(s.pin && !isRunning()) connectPanel(s.pin);
}

/** Join the service as its control panel. */
export function connectPanel(pin: string): void {
  if(isRunning()) return;
  selectRole('CONTROL');
  setPin(pin);
  start();
}

function appendLog(line: string): void {
  const d = appStore.getState().desktop;
  if(!d) return;
  const log = d.log.length >= LOG_LINES ? d.log.slice(d.log.length - LOG_LINES + 1) : d.log.slice();
  log.push(line);
  patch({desktop: {...d, log}});
}

export async function restartServer(): Promise<void> {
  try{ apply(await invoke<ServerStatus>('restart_server')); }catch{ /* the status event reports the failure */ }
}

export async function initDesktop(): Promise<void> {
  patch({desktop: {phase: 'starting', managed: true, port: 8765, pin: null, error: null, log: []}});
  await listen<ServerStatus>('server-status', (e) => apply(e.payload));
  await listen<string>('server-log', (e) => appendLog(e.payload));
  try{
    const log = await invoke<string[]>('server_log');
    const d = appStore.getState().desktop;
    if(d) patch({desktop: {...d, log: log.slice(-LOG_LINES)}});
    apply(await invoke<ServerStatus>('server_status'));
  }catch(err){
    const d = appStore.getState().desktop;
    if(d) patch({desktop: {...d, phase: 'failed', error: String(err)}});
  }
}
