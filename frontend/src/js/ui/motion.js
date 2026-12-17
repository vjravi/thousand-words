// ui/motion.js — step-to-step transition (owner feedback round 1): smooth scroll to the next step,
// brief arrival highlight + number pop, fade/slide-in reveal. All of it is skipped under
// prefers-reduced-motion (instant jump, no animation). Focus follows (preventScroll) for keyboard/SR users.
import { $, reduceMotion, replay } from './dom.js';

/** Scrolls to the step with id `id`, highlights it and moves focus to it. */
export function advance(id, { focus = true, block = 'start' } = {}) {
  const target = $(id);
  if (!target) return;
  const rm = reduceMotion();
  setTimeout(() => {
    const r = target.getBoundingClientRect();
    const inView = r.top >= 0 && r.top < window.innerHeight * 0.4;
    if (!inView) target.scrollIntoView({ behavior: rm ? 'auto' : 'smooth', block });
    target.classList.add('is-visible'); // never leave a target hidden by the reveal effect
    if (focus) {
      if (!target.hasAttribute('tabindex')) target.setAttribute('tabindex', '-1');
      target.focus({ preventScroll: true });
    }
    if (!rm) {
      replay(target, 'is-arriving');
      setTimeout(() => target.classList.remove('is-arriving'), 1800);
    }
  }, rm ? 0 : 200); // short pause so the user sees their answer register
}

/** Scrolls an element (not a step) into view without moving focus. */
export function reveal(node, block = 'center') {
  if (!node) return;
  node.scrollIntoView({ behavior: reduceMotion() ? 'auto' : 'smooth', block });
}

export function setupReveal() {
  if (reduceMotion() || !('IntersectionObserver' in window)) return;
  document.documentElement.classList.add('js-reveal');
  const io = new IntersectionObserver((entries) => {
    for (const e of entries) {
      if (e.isIntersecting) {
        e.target.classList.add('is-visible');
        io.unobserve(e.target);
      }
    }
  }, { threshold: 0.06 });
  document.querySelectorAll('.reveal').forEach((s) => io.observe(s));
}
