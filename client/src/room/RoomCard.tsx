// The control panel's room.  React provides the container and the service's state; roomView.ts owns
// everything inside (see the note at the top of that file).
import { useLayoutEffect, useRef } from 'react';
import { useApp } from '../engine/store';
import { mountRoom, type RoomView } from './roomView';

declare global {
  interface Window { __sb?: Record<string, unknown> }
}

export function RoomCard() {
  const ref = useRef<HTMLDivElement>(null);
  const view = useRef<RoomView | null>(null);
  const ctl = useApp(s => s.ctl);

  useLayoutEffect(() => {
    const v = mountRoom(ref.current!);
    view.current = v;
    if(window.__sb) window.__sb.room = v;
    return () => { v.destroy(); view.current = null; if(window.__sb) window.__sb.room = null; };
  }, []);
  useLayoutEffect(() => { view.current?.render(ctl); }, [ctl]);

  return <div id="room" className="room" ref={ref} />;
}
