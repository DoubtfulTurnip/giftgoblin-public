type Origin = { x: number; y: number };

interface Piece {
  x: number;
  y: number;
  vx: number;
  vy: number;
  size: number;
  rotation: number;
  spin: number;
  wobble: number;
  wobbleSpeed: number;
  colour: string;
  round: boolean;
  life: number;
}

const COLOURS = ['#22c55e', '#16a34a', '#facc15', '#fb923c', '#f472b6', '#60a5fa', '#a78bfa', '#f87171'];
const GRAVITY = 0.32;
const DRAG = 0.985;

let lastOrigin: Origin | null = null;
let tracking = false;

function reducedMotion(): boolean {
  return typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches === true;
}

function centreOf(el: Element | null): Origin | null {
  if (!el || el === document.body) return null;
  const r = el.getBoundingClientRect();
  if (r.width === 0 && r.height === 0) return null;
  return { x: r.left + r.width / 2, y: r.top + r.height / 2 };
}

function trackInteractions() {
  if (tracking || typeof document === 'undefined') return;
  tracking = true;
  document.addEventListener(
    'pointerdown',
    (e) => {
      lastOrigin = { x: e.clientX, y: e.clientY };
    },
    { capture: true, passive: true },
  );
  document.addEventListener(
    'keydown',
    (e) => {
      if (e.key === 'Enter' || e.key === ' ') {
        lastOrigin = centreOf(document.activeElement) ?? lastOrigin;
      }
    },
    { capture: true, passive: true },
  );
}

trackInteractions();

function spawn(origin: Origin, count: number, spread: number, angle: number, power: number): Piece[] {
  return Array.from({ length: count }, () => {
    const a = angle + (Math.random() - 0.5) * spread;
    const speed = power * (0.45 + Math.random() * 0.75);
    return {
      x: origin.x,
      y: origin.y,
      vx: Math.cos(a) * speed,
      vy: Math.sin(a) * speed,
      size: 6 + Math.random() * 6,
      rotation: Math.random() * Math.PI * 2,
      spin: (Math.random() - 0.5) * 0.35,
      wobble: Math.random() * Math.PI * 2,
      wobbleSpeed: 0.08 + Math.random() * 0.12,
      colour: COLOURS[Math.floor(Math.random() * COLOURS.length)],
      round: Math.random() < 0.3,
      life: 1,
    };
  });
}

function run(pieces: Piece[]) {
  const canvas = document.createElement('canvas');
  canvas.setAttribute('aria-hidden', 'true');
  Object.assign(canvas.style, {
    position: 'fixed',
    inset: '0',
    width: '100%',
    height: '100%',
    pointerEvents: 'none',
    zIndex: '2147483000',
  });
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  canvas.width = Math.floor(window.innerWidth * dpr);
  canvas.height = Math.floor(window.innerHeight * dpr);
  const ctx = canvas.getContext('2d');
  if (!ctx) return;
  document.body.appendChild(canvas);
  ctx.scale(dpr, dpr);

  const floor = window.innerHeight + 40;
  const step = () => {
    ctx.clearRect(0, 0, window.innerWidth, window.innerHeight);
    let alive = 0;
    for (const p of pieces) {
      if (p.life <= 0) continue;
      p.vx *= DRAG;
      p.vy = p.vy * DRAG + GRAVITY;
      p.x += p.vx;
      p.y += p.vy;
      p.rotation += p.spin;
      p.wobble += p.wobbleSpeed;
      if (p.vy > 0) p.life -= 0.012;
      if (p.y > floor) p.life = 0;
      if (p.life <= 0) continue;
      alive++;
      ctx.save();
      ctx.globalAlpha = Math.max(0, Math.min(1, p.life * 1.6));
      ctx.translate(p.x, p.y);
      ctx.rotate(p.rotation);
      ctx.scale(1, Math.abs(Math.cos(p.wobble)) * 0.8 + 0.2);
      ctx.fillStyle = p.colour;
      if (p.round) {
        ctx.beginPath();
        ctx.arc(0, 0, p.size / 2, 0, Math.PI * 2);
        ctx.fill();
      } else {
        ctx.fillRect(-p.size / 2, -p.size / 4, p.size, p.size / 2);
      }
      ctx.restore();
    }
    if (alive > 0) {
      requestAnimationFrame(step);
    } else {
      canvas.remove();
    }
  };
  requestAnimationFrame(step);
}

function resolveOrigin(from?: Element | Origin | null): Origin {
  if (from && 'x' in from && 'y' in from) return from;
  if (from instanceof Element) {
    const c = centreOf(from);
    if (c) return c;
  }
  return lastOrigin ?? { x: window.innerWidth / 2, y: window.innerHeight / 3 };
}

/** A small pop of confetti from where the user just clicked (or from the given element or point). */
export function confettiPop(from?: Element | Origin | null): void {
  if (typeof window === 'undefined' || reducedMotion()) return;
  const origin = resolveOrigin(from);
  const small = window.innerWidth < 480;
  run(spawn(origin, small ? 36 : 56, Math.PI * 1.1, -Math.PI / 2, small ? 9 : 11));
}

/** A bigger celebration for milestones: cannons from both sides of the screen. */
export function confettiCelebrate(): void {
  if (typeof window === 'undefined' || reducedMotion()) return;
  const w = window.innerWidth;
  const h = window.innerHeight;
  const count = w < 480 ? 50 : 80;
  const power = Math.min(24, Math.max(15, h / 40));
  run([
    ...spawn({ x: 0, y: h * 0.75 }, count, Math.PI / 4, -Math.PI / 3, power),
    ...spawn({ x: w, y: h * 0.75 }, count, Math.PI / 4, (-2 * Math.PI) / 3, power),
    ...spawn({ x: w / 2, y: h * 0.35 }, count / 2, Math.PI * 1.4, -Math.PI / 2, power * 0.55),
  ]);
}
