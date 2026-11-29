// Small building blocks.  Sliders and switches listen to the DOM directly instead of going through
// React's change tracking: a drag sends its value straight to the engine (no render in between), and a
// value pushed by the service never moves a control the user is holding.
import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from 'react';

export function Icon({id, className}: {id: string; className?: string}) {
  return <svg className={className ? 'ico ' + className : 'ico'} aria-hidden="true"><use href={'#' + id} /></svg>;
}

/** Text with <b>…</b> in it (the only markup the translations use), without innerHTML. */
export function Rich({text}: {text: string}) {
  const parts = text.split(/<b>(.*?)<\/b>/g);
  return <>{parts.map((p, i) => (i % 2 ? <b key={i}>{p}</b> : p))}</>;
}

interface RangeProps {
  id?: string; min: number; max: number; step: number; value: number;
  onInput: (v: number) => void;
  onCommit?: () => void;
  ariaLabel?: string;
  dataK?: string;
  /** Fill from the middle (an offset around zero) instead of from the left. */
  bipolar?: boolean;
}
export function Range({id, min, max, step, value, onInput, onCommit, ariaLabel, dataK, bipolar}: RangeProps) {
  const ref = useRef<HTMLInputElement>(null);
  const cb = useRef({onInput, onCommit});
  cb.current = {onInput, onCommit};
  const touched = useRef(-1e9);        // when the user last moved it
  const paint = (el: HTMLInputElement): void => {
    const p = (Number(el.value) - min) / (max - min || 1);
    el.style.setProperty('--lo', String(bipolar ? Math.min(.5, p) : -1));
    el.style.setProperty('--hi', String(bipolar ? Math.max(.5, p) : p));
  };
  useLayoutEffect(() => {
    const el = ref.current!;
    const input = (): void => { touched.current = performance.now(); paint(el); cb.current.onInput(Number(el.value)); };
    const change = (): void => { cb.current.onCommit?.(); };
    el.addEventListener('input', input);
    el.addEventListener('change', change);
    return () => { el.removeEventListener('input', input); el.removeEventListener('change', change); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  useLayoutEffect(() => {
    const el = ref.current!;
    // not under the user's finger, and not while the service is still catching up with a move just made
    if(document.activeElement !== el && performance.now() - touched.current > 700) el.value = String(value);
    paint(el);
  });
  return <input ref={ref} id={id} className="range" type="range" min={min} max={max} step={step} defaultValue={value}
                aria-label={ariaLabel} data-k={dataK} />;
}

interface SwitchProps {
  id?: string; checked: boolean; onChange: (v: boolean) => void; dataK?: string;
  /** A value echoed by the service: leave the control alone while it has the focus. */
  remote?: boolean;
}
export function Switch({id, checked, onChange, dataK, remote}: SwitchProps) {
  const ref = useRef<HTMLInputElement>(null);
  const cb = useRef(onChange);
  cb.current = onChange;
  useLayoutEffect(() => {
    const el = ref.current!;
    const change = (): void => cb.current(el.checked);
    el.addEventListener('change', change);
    return () => el.removeEventListener('change', change);
  }, []);
  useLayoutEffect(() => {
    const el = ref.current!;
    if(!(remote && document.activeElement === el)) el.checked = checked;
  });
  return <input ref={ref} id={id} className="sw" type="checkbox" role="switch" defaultChecked={checked} data-k={dataK} />;
}

/** While the user drags, show their value at once; a moment after they stop, the service's value again. */
export function useLive(server: number): [number, (v: number) => void] {
  const [local, setLocal] = useState<number | null>(null);
  const timer = useRef(0);
  useEffect(() => () => window.clearTimeout(timer.current), []);
  const set = (v: number): void => {
    setLocal(v);
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setLocal(null), 700);
  };
  return [local === null ? server : local, set];
}

export function Segmented<T extends string>({id, value, options, onChange}: {
  id?: string; value: T; options: {value: T; label: string}[]; onChange: (v: T) => void;
}) {
  return (
    <div className="seg" id={id} role="group">
      {options.map(o => (
        <button key={o.value} type="button" data-v={o.value} aria-pressed={o.value === value} onClick={() => onChange(o.value)}>{o.label}</button>
      ))}
    </div>
  );
}

export function Sheet({title, onClose, closeLabel, children}: {title: string; onClose: () => void; closeLabel: string; children: ReactNode}) {
  useEffect(() => {
    const key = (e: KeyboardEvent): void => { if(e.key === 'Escape') onClose(); };
    document.addEventListener('keydown', key);
    return () => document.removeEventListener('keydown', key);
  }, [onClose]);
  return (
    <>
      <div className="sheet-veil" onClick={onClose} />
      <div className="sheet" role="dialog" aria-modal="true" aria-label={title}>
        <div className="sheet-head">
          <h2>{title}</h2>
          <button type="button" className="bar-btn icon" onClick={onClose} aria-label={closeLabel}><Icon id="a-close" /></button>
        </div>
        <div className="sheet-body">{children}</div>
      </div>
    </>
  );
}
