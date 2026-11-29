import { Suspense, lazy } from 'react';
import { IS_DESKTOP_APP } from './platform';
import { useApp } from './engine/store';
import { Console, ConsoleHead } from './ui/Console';
import { DevicePage } from './ui/DevicePage';
import { Flash, Toast, TopBar } from './ui/shared';

// Its own chunk: a phone's browser never downloads the desktop shell's code.
const DesktopApp = lazy(() => import('./ui/DesktopApp').then(m => ({default: m.DesktopApp})));

export function App() {
  const running = useApp(s => s.running), sessionRole = useApp(s => s.sessionRole);
  if(IS_DESKTOP_APP) return <Suspense fallback={null}><DesktopApp /></Suspense>;
  // A browser tab is a speaker (or is about to become one) unless it joined as the control panel.
  const panel = running && sessionRole === 'CONTROL';
  return (
    <>
      <TopBar />
      <main id="main" className={panel ? 'layout wide' : 'layout has-bar'}>
        {panel ? <><ConsoleHead standalone /><Console /></> : <DevicePage />}
      </main>
      <Toast />
      <Flash />
    </>
  );
}
