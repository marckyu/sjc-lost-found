/**
 * Home headline hover effect.
 *
 * vanilla-disintegrate animates whole elements, so the headline is split into letters and a circle
 * around the pointer decides which letters go: every letter inside the circle turns to particles,
 * and each one returns once the circle has moved off it (all of them at once when the pointer
 * leaves the headline).
 */

/** Radius of the circle around the pointer, in px. */
const RADIUS = 96;
/** How long a letter stays gone after the circle leaves it, in ms. */
const RETURN_DELAY = 450;

type LetterState = 'idle' | 'removing' | 'gone' | 'restoring';

interface Letter {
    el: HTMLElement;
    state: LetterState;
    wanted: boolean;
    timer: number;
    cx: number;
    cy: number;
}

interface Fx {
    remove(el: HTMLElement, opts: { detach: (el: HTMLElement) => void; layout: false }): { finished: Promise<{ status: string }> };
    restore(el: HTMLElement): { finished: Promise<{ status: string }> };
    register(targets: Iterable<HTMLElement>): () => void;
    invalidate(targets: Iterable<HTMLElement>): void;
}

function hasWebGL2(): boolean {
    try {
        return !!document.createElement('canvas').getContext('webgl2');
    } catch {
        return false;
    }
}

/** Wraps every letter of each headline line in its own element. The original text stays readable to screen readers. */
function splitLetters(h1: HTMLElement): Letter[] {
    const letters: Letter[] = [];
    h1.querySelectorAll<HTMLElement>(':scope > span').forEach((line) => {
        const text = line.textContent ?? '';
        const readable = document.createElement('span');
        readable.className = 'sr-only';
        readable.textContent = text;

        const visual = document.createElement('span');
        visual.className = 'fx-line';
        visual.setAttribute('aria-hidden', 'true');

        text.split(' ').forEach((word, i) => {
            if (i > 0) visual.append(' ');
            const wordEl = document.createElement('span');
            wordEl.className = 'fx-word';
            for (const char of word) {
                const el = document.createElement('span');
                el.className = 'fx-ch';
                el.textContent = char;
                wordEl.append(el);
                letters.push({ el, state: 'idle', wanted: false, timer: 0, cx: 0, cy: 0 });
            }
            visual.append(wordEl);
        });

        line.textContent = '';
        line.append(readable, visual);
    });
    return letters;
}

async function init(): Promise<void> {
    const h1 = document.querySelector<HTMLElement>('.cover h1');
    if (!h1) return;
    // No hover on touch screens, nothing to do for people who asked for less motion, and the particles need WebGL2.
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    if (!matchMedia('(hover: hover) and (pointer: fine)').matches) return;
    if (!hasWebGL2()) return;

    let fx: Fx;
    try {
        const { Disintegrator, createParticleEffect } = await import('vanilla-disintegrate/snapdom');
        fx = new Disintegrator({
            effect: createParticleEffect({
                remove: {
                    curve: 'burst',
                    duration: 1000,
                    stagger: 120,
                    horizontalTravel: [-110, 110],
                    verticalTravel: [-90, 30],
                    release: 'random',
                    releaseRandomness: 1,
                    endScale: 0.4,
                },
                restore: {
                    curve: 'float',
                    duration: 800,
                    stagger: 100,
                    release: 'random',
                    releaseRandomness: 1,
                },
            }),
            // Letters are only hidden, never removed from the DOM, so the headline keeps its layout.
            layout: false,
            onError: (error) => console.warn('[headline-disintegrate]', error),
        }) as unknown as Fx;
    } catch (error) {
        console.warn('[headline-disintegrate] could not load', error);
        return;
    }

    const letters = splitLetters(h1);
    const elements = letters.map((l) => l.el);

    // The ring that shows the disintegration radius. It follows the pointer over the headline and nowhere else.
    const ring = document.createElement('div');
    ring.className = 'fx-ring';
    ring.setAttribute('aria-hidden', 'true');
    ring.style.width = ring.style.height = `${RADIUS * 2}px`;
    document.body.append(ring);

    // Snapshot the letters while the browser is idle so the first hover reacts instantly.
    void document.fonts.ready.then(() => fx.register(elements));

    function disintegrate(l: Letter): void {
        l.state = 'removing';
        void fx
            .remove(l.el, { detach: (el) => { el.style.visibility = 'hidden'; }, layout: false })
            .finished.then((result) => {
                l.state = result.status === 'rejected' ? 'idle' : 'gone';
                reconcile(l);
            });
    }

    function bringBack(l: Letter): void {
        l.state = 'restoring';
        l.el.style.visibility = '';
        void fx.restore(l.el).finished.then(() => {
            l.state = 'idle';
            reconcile(l);
        });
    }

    function reconcile(l: Letter): void {
        if (l.state === 'idle' && l.wanted) disintegrate(l);
        else if (l.state === 'gone' && !l.wanted) bringBack(l);
    }

    function want(l: Letter, value: boolean): void {
        l.wanted = value;
        reconcile(l);
    }

    let pointer: { x: number; y: number } | null = null;
    let frame = 0;

    function update(): void {
        frame = 0;
        if (!pointer) return;
        ring.style.transform = `translate3d(${pointer.x - RADIUS}px, ${pointer.y - RADIUS}px, 0)`;
        for (const l of letters) {
            const r = l.el.getBoundingClientRect();
            l.cx = r.left + r.width / 2;
            l.cy = r.top + r.height / 2;
            const inside = Math.hypot(l.cx - pointer.x, l.cy - pointer.y) <= RADIUS;
            if (inside) {
                window.clearTimeout(l.timer);
                l.timer = 0;
                want(l, true);
            } else if (l.wanted && !l.timer) {
                l.timer = window.setTimeout(() => {
                    l.timer = 0;
                    want(l, false);
                }, RETURN_DELAY);
            }
        }
    }

    function release(): void {
        pointer = null;
        ring.classList.remove('is-on');
        for (const l of letters) {
            window.clearTimeout(l.timer);
            l.timer = 0;
            want(l, false);
        }
    }

    h1.addEventListener('pointermove', (e) => {
        if (e.pointerType === 'touch') return;
        pointer = { x: e.clientX, y: e.clientY };
        ring.classList.add('is-on');
        if (!frame) frame = requestAnimationFrame(update);
    });
    h1.addEventListener('pointerleave', release);
    h1.addEventListener('pointercancel', release);
    window.addEventListener('blur', release);
    document.addEventListener('visibilitychange', () => { if (document.hidden) release(); });
}

void init();
