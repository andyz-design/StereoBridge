// The isometric room: constants and drawing code moved here unchanged from the single-file page
// (web/index.html up to v4.2.0); only the type annotations and isoMount's clean-up are new.
import { roleCode } from '../engine/roles';

export interface IsoStage {
  el: HTMLElement; scene: SVGSVGElement; leads: SVGSVGElement;
  spk: Record<string, SVGGElement>; kind: Record<string, string | null>; top: Record<string, number>;
  tags: Record<string, HTMLElement>;
  lines: Record<string, {line: SVGElement; ping: SVGElement; dot: SVGElement; knee: SVGElement}>;
  destroy(): void;
}

// A small isometric living room drawn in SVG: the TV wall at the back, a sofa in the middle, and a speaker
// model at each channel position.  The model follows what is connected there (phone, tablet, laptop, or the
// default speaker when nothing is), and a leader line joins it to its name tag.
// Floor coordinates: a runs along the TV wall (0 = left of the listener), b from the wall towards the
// viewer; h is the height in px.  The scene is drawn in a 1200 x 720 viewBox.
const SVGNS = 'http://www.w3.org/2000/svg';
export interface Spot { a: number; b: number; h: number; face: 'a' | 'b'; model: string }
export const ISO_SPOTS: Record<string, Spot> = {
  FRONT: {a: .5,  b: .035, h: 208, face: 'b', model: 'wallbar'},
  FL:    {a: .15, b: .08,  h: 0,   face: 'b', model: 'tower'},
  FR:    {a: .85, b: .08,  h: 0,   face: 'b', model: 'tower'},
  FC:    {a: .5,  b: .055, h: 34,  face: 'b', model: 'bar'},
  LFE:   {a: .92, b: .34,  h: 0,   face: 'b', model: 'sub'},
  SL:    {a: .1,  b: .9,   h: 0,   face: 'a', model: 'pole'},
  SR:    {a: .9,  b: .9,   h: 0,   face: 'a', model: 'pole'},
  REAR:  {a: .5,  b: .96,  h: 0,   face: 'b', model: 'pole2'}
};
// Name tags: (ax, ay) = the end of the tag's underline nearest the speaker, in scene units; side = which
// way the tag extends from there.  On narrow screens the tags sit in a grid above and below the scene.
export interface Slot { role: string; ax: number; ay: number; side: 'L' | 'R'; opt?: boolean }
export const SLOTS: Slot[] = [
  {role: 'FRONT', ax: 560, ay: 100, side: 'L', opt: true},
  {role: 'FL',    ax: 450, ay: 222, side: 'L'},
  {role: 'FC',    ax: 965, ay: 150, side: 'R', opt: true},
  {role: 'FR',    ax: 965, ay: 300, side: 'R'},
  {role: 'LFE',   ax: 965, ay: 474, side: 'R', opt: true},
  {role: 'SL',    ax: 236, ay: 336, side: 'L'},
  {role: 'SR',    ax: 730, ay: 652, side: 'R'},
  {role: 'REAR',  ax: 310, ay: 640, side: 'L', opt: true}
];

export function wavePath(w: number, h: number, amp: number, period: number, phase: number, harm: number): string {
  let d = '';
  for(let x = 0; x <= w; x += 8){
    const t = x / period * 2 * Math.PI + phase;
    const y = h / 2 + amp * (Math.sin(t) * 0.75 + Math.sin(t * harm) * 0.25);
    d += (x ? 'L' : 'M') + x + ' ' + y.toFixed(1);
  }
  return d;
}
export function isoP(a: number, b: number, h?: number): [number, number] { return [600 + 400 * (a - b), 262 + 200 * (a + b) - (h || 0)]; }
function isoPts(list: [number, number][]): string { return list.map(q => q[0].toFixed(1) + ',' + q[1].toFixed(1)).join(' '); }
function isoBox(a: number, b: number, h: number, w: number, d: number, H: number, cls?: string): string {
  const P = isoP;
  return `<g class="${cls || ''}">` +
    `<polygon class="fl" points="${isoPts([P(a, b + d, h), P(a + w, b + d, h), P(a + w, b + d, h + H), P(a, b + d, h + H)])}"/>` +
    `<polygon class="fr" points="${isoPts([P(a + w, b, h), P(a + w, b + d, h), P(a + w, b + d, h + H), P(a + w, b, h + H)])}"/>` +
    `<polygon class="ft" points="${isoPts([P(a, b, h + H), P(a + w, b, h + H), P(a + w, b + d, h + H), P(a, b + d, h + H)])}"/></g>`;
}
// Detail on a visible vertical face: face 'b' runs along a (front-left face), face 'a' along b (front-right).
// Inside, u is px along the face and v px downwards (the face's top edge is at v = -height).
function isoFace(a: number, b: number, h: number, face: string, inner: string): string {
  const [x, y] = isoP(a, b, h);
  return `<g transform="matrix(${face === 'a' ? '-.894' : '.894'} .447 0 1 ${x.toFixed(1)} ${y.toFixed(1)})">${inner}</g>`;
}
// A box centred on spot s whose face toward the listener carries some detail (cones, a screen).
type Detail = (W: number, H: number) => string;
function isoPiece(s: Pick<Spot, 'a' | 'b' | 'face'>, w: number, d: number, h: number, H: number, cls: string, detail?: Detail): string {
  const f = s.face, bw = f === 'a' ? d : w, bd = f === 'a' ? w : d;
  const a0 = s.a - bw / 2, b0 = s.b - bd / 2;
  let out = isoBox(a0, b0, h, bw, bd, H, cls);
  if(detail) out += f === 'a' ? isoFace(a0 + bw, b0, h, 'a', detail(447 * w, H)) : isoFace(a0, b0 + bd, h, 'b', detail(447 * w, H));
  return out;
}
function isoCone(x: number, y: number, r: number): string { return `<circle class="cone" cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${r}"/><circle class="cone-i" cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${(r * .38).toFixed(1)}"/>`; }
// Equaliser bars on a device screen; they dance while the device plays.
function isoEq(x0: number, W: number, base: number, H: number, n: number): string {
  const step = W / n, bw = step * .55;
  let out = '<g class="eq">';
  for(let i = 0; i < n; i++)
    out += `<rect x="${(x0 + i * step + (step - bw) / 2).toFixed(1)}" y="${(base - H).toFixed(1)}" width="${bw.toFixed(1)}" height="${H}" rx="${(bw / 2).toFixed(1)}" style="animation-delay:-${((i * .37) % 1.1).toFixed(2)}s"/>`;
  return out + '</g>';
}
// Detail on a horizontal top face (u along the face's width, v towards the front), e.g. a laptop keyboard.
function isoTop(a: number, b: number, h: number, face: string, inner: string): string {
  const [x, y] = isoP(a, b, h);
  return `<g transform="matrix(${face === 'a' ? '-.894 .447 .894 .447' : '.894 .447 -.894 .447'} ${x.toFixed(1)} ${y.toFixed(1)})">${inner}</g>`;
}
// The model at one position: kind = 'phone' | 'tablet' | 'desktop' for a connected device, else the speaker.
function isoModel(s: Spot, kind: string | null): {svg: string; top: number} {
  const out: string[] = [];
  let h = s.h, top = 0;
  const add = (w: number, d: number, H: number, cls: string, detail?: Detail) => { out.push(isoPiece(s, w, d, h, H, cls, detail)); };
  // speaker stand: base plate, column, top plate
  const stand = (H: number) => { add(.06, .06, 4, 'm-stand'); h += 4; add(.016, .016, H - 10, 'm-stand'); h += H - 10; add(.05, .05, 6, 'm-stand'); h += 6; };
  if(kind === 'phone' || kind === 'tablet' || kind === 'desktop'){
    if(s.h === 0) stand(s.model === 'sub' ? 30 : 84);
    else if(s.model === 'wallbar'){ add(.17, .07, 5, 'm-shelf'); h += 5; }
    if(kind === 'desktop'){
      const W = .085, D = .06, Wp = 447 * W, Dp = 447 * D;
      add(W, D, 3, 'm-dev');
      const a0 = s.face === 'a' ? s.a - D / 2 : s.a - W / 2, b0 = s.face === 'a' ? s.b - W / 2 : s.b - D / 2;
      let keys = '';
      for(let r = 0; r < 3; r++) for(let c = 0; c < 7; c++)
        keys += `<rect class="key" x="${(3 + c * (Wp - 6) / 7).toFixed(1)}" y="${(Dp * .34 + r * 4.2).toFixed(1)}" width="${((Wp - 6) / 7 - 1.2).toFixed(1)}" height="3.2" rx=".6"/>`;
      keys += `<rect class="key pad" x="${(Wp * .36).toFixed(1)}" y="${(Dp * .34 + 13.6).toFixed(1)}" width="${(Wp * .28).toFixed(1)}" height="${(Dp * .2).toFixed(1)}" rx="1"/>`;
      out.push(isoTop(a0, b0, h + 3, s.face, keys));
      h += 3;
      const back = {a: s.face === 'a' ? s.a - D / 2 + .0035 : s.a, b: s.face === 'a' ? s.b : s.b - D / 2 + .0035, face: s.face};
      out.push(isoPiece(back, W, .007, h, 46, 'm-dev', (Wd, H) => `<rect class="scr" x="3" y="${3 - H}" width="${(Wd - 6).toFixed(1)}" height="${H - 7}" rx="2"/>` +
        `<path class="scr-wave" d="${wavePath(Math.round(Wd - 12), 16, 5, 14, 0, 3)}" transform="translate(6 ${-H / 2 - 10})"/>`));
      top = h + 46;
    }else if(kind === 'tablet'){
      add(.09, .011, 54, 'm-dev', (W, H) => `<rect class="scr" x="3" y="${3 - H}" width="${(W - 6).toFixed(1)}" height="${H - 6}" rx="3"/>` +
        `<circle class="cam" cx="${(W / 2).toFixed(1)}" cy="${(1.6 - H).toFixed(1)}" r="1"/>` + isoEq(8, W - 16, -9, 26, 6));
      top = h + 54;
    }else{
      add(.034, .01, 64, 'm-dev', (W, H) => `<rect class="scr" x="2" y="${2.5 - H}" width="${(W - 4).toFixed(1)}" height="${H - 5}" rx="4"/>` +
        `<rect class="notch" x="${(W / 2 - 3).toFixed(1)}" y="${(4.5 - H).toFixed(1)}" width="6" height="2.4" rx="1.2"/>` + isoEq(3.5, W - 7, -10, 22, 3));
      top = h + 64;
    }
  }else if(s.model === 'tower'){
    add(.045, .045, 128, 'm-spk', (W, H) => isoCone(W / 2, -H * .86, 3.2) + isoCone(W / 2, -H * .62, 6) + isoCone(W / 2, -H * .32, 7.5)); top = 128;
  }else if(s.model === 'bar'){
    add(.2, .035, 16, 'm-spk', (W, H) => [.18, .39, .61, .82].map(x => isoCone(W * x, -H / 2, 4)).join('')); top = h + 16;
  }else if(s.model === 'wallbar'){
    add(.26, .03, 20, 'm-spk', (W, H) => isoCone(W * .13, -H / 2, 5.5) + isoCone(W * .87, -H / 2, 5.5) + `<path class="grille" d="M${(W * .27).toFixed(1)} ${-H / 2}H${(W * .73).toFixed(1)}"/>`); top = h + 20;
  }else if(s.model === 'sub'){
    add(.085, .085, 62, 'm-spk', (W, H) => isoCone(W / 2, -H * .48, 13)); top = 62;
  }else if(s.model === 'pole'){
    stand(88); add(.04, .04, 46, 'm-spk', (W, H) => isoCone(W / 2, -H * .62, 6.5) + isoCone(W / 2, -H * .24, 3)); top = h + 46;
  }else{
    stand(70); add(.12, .04, 34, 'm-spk', (W, H) => isoCone(W * .25, -H / 2, 7) + isoCone(W * .75, -H / 2, 7)); top = h + 34;
  }
  return {svg: out.join(''), top};
}
function isoTv(W: number, H: number): string {
  return `<rect class="tv-scr" x="5" y="${5 - H}" width="${(W - 10).toFixed(1)}" height="${H - 10}" rx="3"/>` +
         `<path class="tv-wave" d="${wavePath(Math.round(W - 30), 44, 15, 56, 0, 3)}" transform="translate(15 ${-H / 2 - 30})"/>` +
         `<text class="tv-txt" x="${(W / 2).toFixed(1)}" y="-16">PC · SCREEN</text>`;
}
function isoScene(): string {
  const B = isoBox, P = isoP;
  let s = '<g class="iso-waves">' + [[600, 26, 600, 0], [560, 18, 400, 1.3], [640, 14, 300, 2.2]]
    .map(([y, amp, per, ph], i) => `<path class="w${i}" transform="translate(0 ${y - 60})" d="${wavePath(2400, 120, amp, per, ph, 3)}"/>`).join('') + '</g>';
  s += B(0, 0, -18, 1, 1, 18, 'm-floor');
  let g = '';
  for(let i = 1; i < 10; i++){
    const t = i / 10;
    g += 'M' + isoPts([P(t, 0, 0)]) + 'L' + isoPts([P(t, 1, 0)]) + 'M' + isoPts([P(0, t, 0)]) + 'L' + isoPts([P(1, t, 0)]);
  }
  s += `<path class="iso-tiles" d="${g}"/>`;
  s += `<polygon class="iso-rug" points="${isoPts([P(.3, .3, 0), P(.72, .3, 0), P(.72, .92, 0), P(.3, .92, 0)])}"/>`;
  s += B(0, -.03, 0, 1, .03, 240, 'm-wall');
  // bias light behind the TV and a neon strip along the foot of the wall
  s += isoFace(.25, 0, 50, 'b', `<rect class="tv-glow" x="0" y="-180" width="${(447 * .5).toFixed(1)}" height="180" rx="60" filter="url(#isoBlur)"/>`);
  s += `<path class="led-strip" d="M${isoPts([P(0, .004, 3)])}L${isoPts([P(1, .004, 3)])}"/>`;
  s += B(.3, 0, 70, .4, .014, 130, 'm-tv') + isoFace(.3, .014, 70, 'b', isoTv(447 * .4, 130));
  s += '<g class="spk" data-role="FRONT"></g><g class="spk" data-role="FL"></g>';
  s += B(.28, 0, 0, .44, .1, 34, 'm-wood');
  s += '<g class="spk" data-role="FC"></g><g class="spk" data-role="FR"></g><g class="spk" data-role="LFE"></g>';
  // coffee table with the laptop (the PC that plays the sound)
  s += B(.4, .4, 0, .2, .1, 22, 'm-wood');
  s += B(.45, .43, 22, .09, .05, 2.5, 'm-dev pc') + B(.45, .43, 24.5, .09, .006, 32, 'm-dev pc') +
       isoFace(.45, .436, 24.5, 'b', `<rect class="scr" x="3" y="-29" width="${(447 * .09 - 6).toFixed(1)}" height="26" rx="2"/>`);
  // a plant in the corner
  s += B(.94, .6, 0, .04, .04, 24, 'm-pot');
  const [px, py] = P(.96, .62, 24);
  s += `<g class="plant" transform="translate(${px.toFixed(1)} ${py.toFixed(1)})"><path d="M0 0C-4 -18 -16 -30 -28 -34C-18 -22 -10 -10 0 0"/>` +
       '<path d="M0 0C2 -22 0 -42 -5 -56C5 -42 7 -20 0 0"/><path d="M0 0C6 -16 18 -28 30 -30C20 -18 9 -8 0 0"/><path d="M0 0C-1 -12 -10 -22 -20 -22C-12 -14 -6 -6 0 0"/></g>';
  s += '<g class="spk" data-role="SL"></g>';
  // sofa facing the screen, and you on it
  s += B(.2, .6, 0, .05, .25, 34, 'm-sofa') + B(.25, .6, 0, .5, .22, 20, 'm-sofa') +
       B(.27, .6, 20, .225, .18, 8, 'm-sofa') + B(.505, .6, 20, .225, .18, 8, 'm-sofa') +
       B(.75, .6, 0, .05, .25, 34, 'm-sofa') + B(.2, .8, 0, .6, .05, 48, 'm-sofa');
  const [yx, yy] = P(.5, .68, 62);
  s += `<g class="you" transform="translate(${yx.toFixed(1)} ${yy.toFixed(1)})"><g class="you-rings" transform="scale(1 .5)"><circle r="44"/><circle r="44"/><circle r="44"/></g>` +
       `<circle class="you-dot" r="15"/><text class="you-txt" y="4">YOU</text></g>`;
  s += '<g class="spk" data-role="REAR"></g><g class="spk" data-role="SR"></g>';
  return s;
}
/** Draw the scene into `el` and tie each speaker to its name tag (tagFor).  destroy() undoes all of it. */
export function isoMount(el: HTMLElement, tagFor: (role: string) => HTMLElement): IsoStage {
  el.insertAdjacentHTML('afterbegin', `<svg class="iso" viewBox="0 0 1200 720" preserveAspectRatio="xMidYMid meet" aria-hidden="true">${isoScene()}</svg>` +
                                      '<svg class="leads" aria-hidden="true"></svg>');
  const scene = el.querySelector<SVGSVGElement>('.iso')!, leads = el.querySelector<SVGSVGElement>('.leads')!;
  const st: IsoStage = {el, scene, leads, spk: {}, kind: {}, top: {}, tags: {}, lines: {}, destroy: () => {}};
  for(const g of scene.querySelectorAll<SVGGElement>('.spk')){
    const role = g.dataset.role!, sl = SLOTS.find(x => x.role === role)!, tag = tagFor(role);
    st.spk[role] = g; st.tags[role] = tag;
    tag.classList.add('side-' + sl.side);
    tag.style.setProperty('--ax', (sl.ax / 12).toFixed(2) + '%');
    tag.style.setProperty('--ay', (sl.ay / 7.2).toFixed(2) + '%');
    tag.style.gridArea = role;
    const mk = (name: string, cls: string, r?: string): SVGElement => {
      const e = document.createElementNS(SVGNS, name) as SVGElement;
      if(cls) e.setAttribute('class', cls);
      if(r) e.setAttribute('r', r);
      leads.appendChild(e);
      return e;
    };
    st.lines[role] = {line: mk('path', 'lead'), ping: mk('circle', 'ping', '4'), dot: mk('circle', 'dot', '3'), knee: mk('circle', 'knee', '3.5')};
    isoSetModel(st, role, null);
  }
  const relayout = (): void => isoLayout(st);
  const ro = 'ResizeObserver' in window ? new ResizeObserver(relayout) : null;
  if(ro) ro.observe(el);
  const io = 'IntersectionObserver' in window
    ? new IntersectionObserver((es) => { for(const e of es) el.classList.toggle('offscreen', !e.isIntersecting); }) : null;
  if(io) io.observe(el);
  try{ LAND_MQ.addEventListener('change', relayout); }catch{ /* old Safari */ }
  window.addEventListener('resize', relayout);
  st.destroy = () => {
    if(ro) ro.disconnect();
    if(io) io.disconnect();
    try{ LAND_MQ.removeEventListener('change', relayout); }catch{ /* old Safari */ }
    window.removeEventListener('resize', relayout);
    scene.remove(); leads.remove();
    el.classList.remove('narrow', 'land', 'offscreen');
  };
  return st;
}
export function isoSetModel(st: IsoStage, role: string, kind: string | null): boolean {
  if(st.kind[role] === kind && st.top[role] !== undefined) return false;
  const s = ISO_SPOTS[role], m = isoModel(s, kind), [x, y] = isoP(s.a, s.b, s.h);
  st.spk[role].innerHTML = `<ellipse class="halo" cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" rx="46" ry="23"/>` +
    `<g class="rings" transform="translate(${x.toFixed(1)} ${y.toFixed(1)}) scale(1 .5)"><circle r="48"/><circle r="48"/><circle r="48"/></g>` + m.svg +
    isoCode(role, s, m.top) + isoPlus(s, m.top);
  st.kind[role] = kind; st.top[role] = m.top;
  return true;
}
// The channel code floating above a speaker (shown on narrow stages, where there are no leader lines).
// "+" hovering over an empty position in the room view: drop a device here.
function isoPlus(s: Spot, top: number): string {
  const [x, y] = isoP(s.a, s.b, top + 28);
  return `<g class="plus" transform="translate(${x.toFixed(1)} ${y.toFixed(1)})"><circle r="12"/><path d="M-5 0H5M0 -5V5"/></g>`;
}
// Mark one position's leader: hot = playing / this device, empty = nothing connected, lv = level 0..1.
export function isoMark(st: IsoStage, role: string, hot: boolean, empty: boolean, lv: number): void {
  const L = st.lines[role];
  for(const e of [L.line, L.knee, L.ping]){ e.classList.toggle('hot', hot); e.classList.toggle('void', !!empty); }
  L.line.style.setProperty('--lv', String(lv || 0));
}
function isoCode(role: string, s: Spot, top: number): string {
  const text = roleCode(role), w = 22 + text.length * 15.5;
  const [x, y] = isoP(s.a, s.b, top + 30);
  return `<g class="spk-code" transform="translate(${x.toFixed(1)} ${y.toFixed(1)})"><rect x="${(-w / 2).toFixed(1)}" y="-19" width="${w.toFixed(1)}" height="34" rx="17"/><text y="7">${text}</text></g>`;
}
const LAND_MQ = window.matchMedia('(orientation: landscape) and (max-height: 520px)');
export function isoLayout(st: IsoStage): void {
  const land = LAND_MQ.matches, narrow = land || st.el.clientWidth < 600;
  st.el.classList.toggle('land', land);
  if(st.el.classList.contains('narrow') !== narrow){
    st.el.classList.toggle('narrow', narrow);
    st.scene.setAttribute('viewBox', narrow ? '175 6 850 680' : '0 0 1200 720');
  }
  isoLeads(st);
}
// Leader lines: from the top of each speaker to the near end of its tag's underline.
export function isoLeads(st: IsoStage | null): void {
  if(!st) return;
  const sr = st.el.getBoundingClientRect();
  if(!sr.width || !sr.height) return;
  const m = st.scene.getScreenCTM();
  if(!m) return;
  st.leads.setAttribute('viewBox', `0 0 ${sr.width.toFixed(1)} ${sr.height.toFixed(1)}`);
  if(st.el.classList.contains('narrow')) return;      // narrow: codes on the speakers instead of lines
  for(const role in st.lines){
    const tag = st.tags[role], s = ISO_SPOTS[role];
    const q = new DOMPoint(...isoP(s.a, s.b, (st.top[role] || 0) + 7)).matrixTransform(m);
    const sx = q.x - sr.left, sy = q.y - sr.top;
    // speaker -> elbow at the near end of the tag -> along the tag as its underline
    const r = tag.getBoundingClientRect(), left = r.left - sr.left, right = r.right - sr.left, by = r.bottom - sr.top;
    const near = left + r.width / 2 > sx ? left : right, far = near === left ? right : left;
    const {line, dot, ping, knee} = st.lines[role];
    line.setAttribute('d', `M${sx.toFixed(1)} ${sy.toFixed(1)}L${near.toFixed(1)} ${by.toFixed(1)}L${far.toFixed(1)} ${by.toFixed(1)}`);
    for(const c of [dot, ping]){ c.setAttribute('cx', sx.toFixed(1)); c.setAttribute('cy', sy.toFixed(1)); }
    knee.setAttribute('cx', near.toFixed(1)); knee.setAttribute('cy', by.toFixed(1));
  }
}
