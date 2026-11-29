// What kind of device is this page running on?  Decides the audio buffer, speaker protection and effects.
import { tr } from './i18n';

const UA = navigator.userAgent || '';
export const IS_IOS = /iPhone|iPad|iPod/.test(UA) || (/Macintosh/.test(UA) && navigator.maxTouchPoints > 1);
// Android / HarmonyOS tablets often browse in "desktop site" mode and then claim to be a Linux PC
// ("X11; Linux x86_64"); a touch screen gives them away.  Treated as the tablets they are: bigger audio
// buffer, speaker protection, lighter effects.
export const IS_DESKTOP_MODE_TABLET = !IS_IOS && /X11|Linux/.test(UA) && !/Android/.test(UA) && navigator.maxTouchPoints > 1;
export const IS_MOBILE = IS_IOS || IS_DESKTOP_MODE_TABLET || /Android|Mobile|HarmonyOS/.test(UA);
export const OUT_MODE: AudioContextLatencyCategory = IS_MOBILE ? 'playback' : 'interactive';
// Phones get a bigger ScriptProcessor buffer: a 2048-frame (43 ms) buffer underruns - crackles - as soon as
// a low-end phone's main thread is busy for a moment.  The extra delay is compensated (see audibleDelay).
export const BUFFER_SIZE = IS_MOBILE ? 4096 : 2048;

/** The Windows desktop client (Tauri + WebView2) rather than a browser tab. */
export const IS_DESKTOP_APP = '__TAURI_INTERNALS__' in window;

export type DeviceKind = 'phone' | 'tablet' | 'desktop';

export function deviceName(): string {
  if(/iPhone/.test(UA)) return 'iPhone';
  if(/iPad/.test(UA)) return 'iPad';
  const a = UA.match(/Android[^;]*;\s*([^;)]+)/);
  if(a) return a[1].trim();
  if(/Windows/.test(UA)) return 'Windows';
  if(/Macintosh/.test(UA)) return 'Mac';
  if(IS_DESKTOP_MODE_TABLET) return tr('平板', 'Tablet');
  return tr('设备', 'Device');
}

// phone / tablet / desktop: the control panel's room view draws the matching device model
export function deviceKind(): DeviceKind {
  if(/iPad|Tablet|MatePad|SM-T|SM-X|Lenovo TB/i.test(UA) || (IS_IOS && /Macintosh/.test(UA)) || (/Android/.test(UA) && !/Mobile/.test(UA)) || IS_DESKTOP_MODE_TABLET) return 'tablet';
  if(IS_MOBILE) return 'phone';
  return 'desktop';
}
