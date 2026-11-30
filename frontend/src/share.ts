// Shareable result cards. Source: frontend/src/share.ts (compiled to share.js).
//
// - Owner's choice: a student can share a study-streak, CGPA or quiz-score card, for example to
//   WhatsApp status or Instagram. The 1080x1920 picture is drawn in this browser on a canvas.
// - Nothing is stored and nothing is sent to UniCommand: the picture goes only where the student
//   sends it, through the phone's own share sheet (Web Share), or it is saved as a download.
// - No images or external files are loaded. Without JavaScript the share buttons stay hidden.

// - Look (owner's choice): a deep-emerald gradient with a faint grid and soft glows, a frosted-glass
//   stats panel, big tabular numbers, and the UniCommand mark with unicommand.com.ng at the bottom.
//   It is laid out on a 540x960 grid and drawn at 2x, so the PNG is a sharp 1080x1920 story picture.

type Stat = [label: string, value: string];
type Card = {
  emoji: string; title: string; value: string; suffix: string; caption: string; subline: string;
  progress: number; bar: Stat; stats: [Stat, Stat]; file: string; text: string;
};

const SCALE = 2;  // retina: every design pixel becomes 2x2 picture pixels
const W = 540;
const H = 960;
const SITE = 'unicommand.com.ng';
const SANS = '"Plus Jakarta Sans", system-ui, -apple-system, "Segoe UI", Roboto, Arial, sans-serif';
const MINT = '#A7F3D0';
const EMERALD = '#10B981';

function cardFor(kind: string, data: DOMStringMap): Card | null {
  if (kind === 'streak') {
    const days = Number(data.shareValue);
    const best = Number(data.shareBest);
    if (!Number.isInteger(days) || days < 1) return null;
    const top = Number.isInteger(best) && best > days ? best : days;
    const next = (Math.floor(days / 10) + 1) * 10;  // the flame changes every 10 days
    return {
      emoji: '\u{1F525}', title: 'Study streak', value: String(days), suffix: '', caption: days === 1 ? 'day of studying' : 'days in a row',
      subline: 'Studying every day.', progress: days / next, bar: ['Next milestone', `${next} days`],
      stats: [['Current', `${days} ${days === 1 ? 'day' : 'days'}`], ['Best', `${top} ${top === 1 ? 'day' : 'days'}`]],
      file: 'unicommand-streak.png', text: `I'm on a ${days}-day study streak on UniCommand \u{1F525}`,
    };
  }
  if (kind === 'cgpa') {
    const value = data.shareValue ?? '';
    const max = data.shareMax ?? '';
    if (!/^\d\.\d{2}$/.test(value) || !/^\d\.\d{2}$/.test(max) || Number(max) <= 0) return null;
    const share = Math.min(1, Number(value) / Number(max));
    return {
      emoji: '\u{1F393}', title: 'My CGPA', value, suffix: ` / ${max}`, caption: 'cumulative GPA so far',
      subline: 'Tracking my road to the top.', progress: share, bar: [`Road to ${max}`, `${Math.round(share * 100)}%`],
      stats: [['Grade scale', `${Number(max)}-point`], ['To the top', (Number(max) - Number(value)).toFixed(2)]],
      file: 'unicommand-cgpa.png', text: `My CGPA is ${value} / ${max}. I track it on UniCommand \u{1F393}`,
    };
  }
  if (kind === 'quiz') {
    const score = Number(data.shareValue);
    const total = Number(data.shareTotal);
    if (!Number.isInteger(score) || !Number.isInteger(total) || total < 1 || score < 0 || score > total) return null;
    const share = score / total;
    return {
      emoji: '\u{1F9E0}', title: 'Quiz score', value: String(score), suffix: `/${total}`, caption: 'on a quiz from my own notes',
      subline: 'Can you beat me?', progress: share, bar: ['Accuracy', `${Math.round(share * 100)}%`],
      stats: [['Correct', String(score)], ['Questions', String(total)]],
      file: 'unicommand-quiz.png', text: `I scored ${score}/${total} on a UniCommand practice quiz \u{1F9E0} Can you beat me?`,
    };
  }
  return null;
}

/** Breaks text into lines that fit the given width. */
function wrap(context: CanvasRenderingContext2D, text: string, width: number): string[] {
  const lines: string[] = [];
  let line = '';
  for (const word of text.split(' ')) {
    const next = line ? `${line} ${word}` : word;
    if (line && context.measureText(next).width > width) {
      lines.push(line);
      line = word;
    } else {
      line = next;
    }
  }
  if (line) lines.push(line);
  return lines;
}

function roundRect(context: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, r: number): void {
  context.beginPath();
  context.moveTo(x + r, y);
  context.arcTo(x + w, y, x + w, y + h, r);
  context.arcTo(x + w, y + h, x, y + h, r);
  context.arcTo(x, y + h, x, y, r);
  context.arcTo(x, y, x + w, y, r);
  context.closePath();
}

/** Tabular numbers for the big figure: every digit gets the width of a zero, as a font's own
 *  tabular figures do, in any font. Returns the width, and draws it from x when draw is true. */
function tabular(context: CanvasRenderingContext2D, text: string, x: number, y: number, draw: boolean): number {
  const cell = context.measureText('0').width;
  let at = x;
  for (const char of text) {
    const width = /\d/.test(char) ? cell : context.measureText(char).width;
    if (draw) context.fillText(char, at + (width - context.measureText(char).width) / 2, y);
    at += width;
  }
  return at - x;
}

function glow(context: CanvasRenderingContext2D, x: number, y: number, r: number, colour: string): void {
  const light = context.createRadialGradient(x, y, 0, x, y, r);
  light.addColorStop(0, colour);
  light.addColorStop(1, 'rgba(6,78,59,0)');
  context.fillStyle = light;
  context.fillRect(x - r, y - r, r * 2, r * 2);
}

/** The frosted-glass panel: a light, slightly lit-from-above fill with a fine bright edge. */
function glass(context: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, r: number): void {
  const fill = context.createLinearGradient(0, y, 0, y + h);
  fill.addColorStop(0, 'rgba(255,255,255,0.14)');
  fill.addColorStop(1, 'rgba(255,255,255,0.05)');
  context.fillStyle = fill;
  roundRect(context, x, y, w, h, r);
  context.fill();
  context.strokeStyle = 'rgba(255,255,255,0.22)';
  context.lineWidth = 1;
  roundRect(context, x + 0.5, y + 0.5, w - 1, h - 1, r);
  context.stroke();
}

/** Draws the card; returns the canvas, or null if this browser cannot draw. */
export function draw(card: Card): HTMLCanvasElement | null {
  const canvas = document.createElement('canvas');
  canvas.width = W * SCALE;
  canvas.height = H * SCALE;
  const context = canvas.getContext('2d');
  if (!context) return null;
  context.scale(SCALE, SCALE);
  context.imageSmoothingQuality = 'high';

  // Deep-emerald background, soft glows and a faint grid that fades out from the middle.
  const background = context.createLinearGradient(0, 0, W, H);
  background.addColorStop(0, '#064E3B');
  background.addColorStop(1, '#022C22');
  context.fillStyle = background;
  context.fillRect(0, 0, W, H);
  glow(context, 470, 130, 320, 'rgba(16,185,129,0.42)');
  glow(context, 40, 840, 340, 'rgba(52,211,153,0.20)');
  glow(context, 440, 690, 150, 'rgba(201,154,60,0.16)');
  const grid = context.createRadialGradient(270, 380, 0, 270, 380, 560);
  grid.addColorStop(0, 'rgba(255,255,255,0.10)');
  grid.addColorStop(1, 'rgba(255,255,255,0)');
  context.strokeStyle = grid;
  context.lineWidth = 0.5;  // one picture pixel at 2x
  context.beginPath();
  for (let x = 36; x < W; x += 36) { context.moveTo(x + 0.25, 0); context.lineTo(x + 0.25, H); }
  for (let y = 36; y < H; y += 36) { context.moveTo(0, y + 0.25); context.lineTo(W, y + 0.25); }
  context.stroke();
  context.strokeStyle = 'rgba(167,243,208,0.10)';
  context.lineWidth = 1;
  for (const r of [90, 140, 190]) { context.beginPath(); context.arc(470, 130, r, 0, Math.PI * 2); context.stroke(); }

  // Title pill: emoji and what this card is.
  context.textBaseline = 'middle';
  context.font = `700 20px ${SANS}`;
  const pill = context.measureText(card.title).width + 84;
  glass(context, 40, 56, pill, 52, 26);
  context.textAlign = 'left';
  context.font = `26px ${SANS}`;
  context.fillText(card.emoji, 58, 83);
  context.fillStyle = '#ffffff';
  context.font = `700 20px ${SANS}`;
  context.fillText(card.title, 100, 83);

  // The big number, with its suffix (/ 5.00, /10) smaller on the same baseline.
  // It shrinks until it fits, so "4.67 / 5.00" never runs off the edge.
  context.textBaseline = 'alphabetic';
  let size = 150;
  let big = 0;
  let small = 0;
  for (; size >= 60; size -= 6) {
    context.font = `800 ${size}px ${SANS}`;
    big = tabular(context, card.value, 0, 0, false);
    context.font = `700 ${Math.round(size * 0.31)}px ${SANS}`;
    small = card.suffix ? tabular(context, card.suffix, 0, 0, false) : 0;
    if (big + small <= W - 80) break;
  }
  const left = (W - big - small) / 2;
  context.shadowColor = 'rgba(16,185,129,0.55)';
  context.shadowBlur = 40;
  context.fillStyle = '#ffffff';
  context.font = `800 ${size}px ${SANS}`;
  tabular(context, card.value, left, 350, true);
  context.shadowBlur = 0;
  context.shadowColor = 'transparent';
  if (card.suffix) {
    context.fillStyle = MINT;
    context.font = `700 ${Math.round(size * 0.31)}px ${SANS}`;
    tabular(context, card.suffix, left + big, 350, true);
  }
  context.textAlign = 'center';
  context.fillStyle = MINT;
  context.font = `600 24px ${SANS}`;
  context.fillText(card.caption, W / 2, 400, W - 80);
  context.fillStyle = '#ffffff';
  context.font = `700 30px ${SANS}`;
  let y = 470;
  for (const line of wrap(context, card.subline, W - 100)) { context.fillText(line, W / 2, y); y += 40; }

  // Frosted stats panel: a progress bar and two figures.
  const top = 560;
  glass(context, 40, top, W - 80, 250, 28);
  context.textAlign = 'left';
  context.fillStyle = MINT;
  context.font = `600 18px ${SANS}`;
  context.fillText(card.bar[0], 72, top + 50);
  context.textAlign = 'right';
  context.fillStyle = '#ffffff';
  context.font = `800 20px ${SANS}`;
  context.fillText(card.bar[1], W - 72, top + 50);
  const track = W - 144;
  context.fillStyle = 'rgba(255,255,255,0.14)';
  roundRect(context, 72, top + 70, track, 14, 7);
  context.fill();
  const fill = context.createLinearGradient(72, 0, 72 + track, 0);
  fill.addColorStop(0, '#34D399');
  fill.addColorStop(1, EMERALD);
  context.fillStyle = fill;
  roundRect(context, 72, top + 70, Math.max(14, track * Math.min(1, Math.max(0, card.progress))), 14, 7);
  context.fill();
  context.fillStyle = 'rgba(255,255,255,0.18)';
  context.fillRect(W / 2, top + 120, 1, 100);
  card.stats.forEach(([label, value], index) => {
    const centre = index === 0 ? (40 + W / 2) / 2 : (W / 2 + W - 40) / 2;
    context.textAlign = 'center';
    context.fillStyle = MINT;
    context.font = `600 17px ${SANS}`;
    context.fillText(label, centre, top + 150);
    context.fillStyle = '#ffffff';
    context.font = `800 40px ${SANS}`;
    context.fillText(value, centre, top + 200, (W - 80) / 2 - 24);
  });

  // Footer: the UniCommand mark and the site address as a watermark.
  context.font = `800 24px ${SANS}`;
  const name = context.measureText('UniCommand').width;
  const markLeft = (W - (44 + 14 + name)) / 2;
  const mark = context.createLinearGradient(markLeft, 856, markLeft + 44, 900);
  mark.addColorStop(0, '#34D399');
  mark.addColorStop(1, EMERALD);
  context.fillStyle = mark;
  roundRect(context, markLeft, 856, 44, 44, 12);
  context.fill();
  context.textBaseline = 'middle';
  context.textAlign = 'center';
  context.fillStyle = '#022C22';
  context.font = `800 18px ${SANS}`;
  context.fillText('UC', markLeft + 22, 879);
  context.textAlign = 'left';
  context.fillStyle = '#ffffff';
  context.font = `800 24px ${SANS}`;
  context.fillText('UniCommand', markLeft + 58, 879);
  context.textAlign = 'center';
  context.fillStyle = 'rgba(255,255,255,0.62)';
  context.font = `600 16px ${SANS}`;
  context.fillText(SITE, W / 2, 926);
  return canvas;
}

/** Waits briefly for the site's own bold font (when this page has it), so the card is not drawn
 *  in a fallback font. Never waits long: the share sheet must open right after a tap. */
async function fontReady(): Promise<void> {
  if (!('fonts' in document)) return;
  try {
    await Promise.race([document.fonts.load(`800 40px "Plus Jakarta Sans"`),
      new Promise((resolve) => window.setTimeout(resolve, 400))]);
  } catch { /* fall back to the system font */ }
}

function say(button: HTMLElement, message: string): void {
  let status = button.parentElement?.querySelector<HTMLElement>('[data-share-status]');
  if (!status) {
    status = document.createElement('span');
    status.className = 'share-status muted';
    status.setAttribute('role', 'status');
    status.setAttribute('data-share-status', '');
    button.after(status);
  }
  status.textContent = message;
}

type Prepared = { card: Card; blob: Blob; file: File } | null;
const prepared = new WeakMap<HTMLButtonElement, Promise<Prepared>>();
const ready = new WeakMap<HTMLButtonElement, Prepared>();

/** Draws the picture ahead of time, so a tap can open the share sheet straight away
 *  (phones, iPhones especially, only allow sharing right after the tap). */
function prepare(button: HTMLButtonElement): Promise<Prepared> {
  let promise = prepared.get(button);
  if (!promise) {
    promise = fontReady().then(() => new Promise<Prepared>((resolve) => {
      const card = cardFor(button.dataset.shareCard ?? '', button.dataset);
      const canvas = card ? draw(card) : null;
      if (!card || !canvas) { resolve(null); return; }
      canvas.toBlob((blob) => resolve(blob ? { card, blob, file: new File([blob], card.file, { type: 'image/png' }) } : null),
        'image/png');
    })).then((result) => { ready.set(button, result); return result; });
    prepared.set(button, promise);
  }
  return promise;
}

function save(button: HTMLButtonElement, item: { card: Card; blob: Blob }): void {
  const link = document.createElement('a');
  link.href = URL.createObjectURL(item.blob);
  link.download = item.card.file;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(link.href), 10_000);
  say(button, 'Picture saved. Post it to your WhatsApp status or anywhere you like.');
}

async function share(button: HTMLButtonElement): Promise<void> {
  // Use the picture drawn in advance when there is one, with no waiting before the share sheet.
  const item = ready.has(button) ? ready.get(button) ?? null : await prepare(button);
  if (!item) { say(button, 'Sharing is not available in this browser.'); return; }
  const data = { files: [item.file], text: `${item.card.text} https://${SITE}` };
  if (navigator.canShare && navigator.canShare({ files: [item.file] })) {
    try {
      await navigator.share(data);
      say(button, 'Shared!');
    } catch (error) {
      if (!(error instanceof DOMException)) say(button, 'Could not share. Try again.');
      else if (error.name === 'NotAllowedError') save(button, item);  // the phone refused: save it instead
      else if (error.name !== 'AbortError') say(button, 'Could not share. Try again.');
    }
    return;
  }
  save(button, item);  // no share sheet (most computers): save the picture instead
}

function activate(button: HTMLButtonElement): void {
  if (button.dataset.shareReady) return;
  button.dataset.shareReady = '1';
  button.hidden = false;
  button.addEventListener('click', () => { void share(button); });
  window.setTimeout(() => { void prepare(button); }, 300);
}

function start(): void {
  document.querySelectorAll<HTMLButtonElement>('button[data-share-card]').forEach(activate);
  // The interactive quiz (ai.js) announces its result; offer a share button under it.
  document.addEventListener('ucc:quiz-finished', (event) => {
    const detail = (event as CustomEvent<{ score: number; total: number }>).detail;
    const final = event.target;
    if (!(final instanceof HTMLElement) || !detail) return;
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'button secondary';
    button.textContent = '\u{1F4F8} Share my score';
    button.dataset.shareCard = 'quiz';
    button.dataset.shareValue = String(detail.score);
    button.dataset.shareTotal = String(detail.total);
    final.appendChild(button);
    activate(button);
  });
}

if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
