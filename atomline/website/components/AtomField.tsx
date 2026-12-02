"use client";

import { useEffect, useRef } from "react";
import { useAnimationFrame, useInView, useReducedMotion } from "framer-motion";

// Atoms drift in scattered from the left and lock into production lines on the right.
type Atom = { x: number; y0: number; lane: number; v: number; ph: number };

const spawn = (w: number, h: number, lanes: number, x: number): Atom => ({
  x,
  y0: Math.random() * h,
  lane: Math.floor(Math.random() * lanes),
  v: 16 + Math.random() * 30,
  ph: Math.random() * Math.PI * 2,
});

const smooth = (a: number, b: number, x: number) => {
  const t = Math.min(1, Math.max(0, (x - a) / (b - a)));
  return t * t * (3 - 2 * t);
};

export default function AtomField({ lanes = 9, density = 520, lock = true, className = "" }: { lanes?: number; density?: number; lock?: boolean; className?: string }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const inView = useInView(ref, { margin: "80px" });
  const reduce = useReducedMotion();
  const state = useRef({ w: 0, h: 0, atoms: [] as Atom[], time: 0 });

  const draw = (dt: number) => {
    const c = ref.current;
    const ctx = c?.getContext("2d");
    if (!ctx) return;
    const s = state.current;
    const { w, h, atoms } = s;
    s.time += dt;
    const pad = h * 0.14;
    const gap = (h - pad * 2) / Math.max(1, lanes - 1);
    ctx.clearRect(0, 0, w, h);
    ctx.fillStyle = "rgba(255,255,255,0.92)";
    ctx.beginPath();
    for (const a of atoms) {
      const t = lock ? smooth(0.3, 0.74, a.x / w) : 0;
      a.x += a.v * (1 + t * 1.4) * dt;
      if (a.x > w + 30) Object.assign(a, spawn(w, h, lanes, -4));
      const drift = Math.sin(s.time * 0.7 + a.ph) * 7 * (1 - t);
      const y = a.y0 + drift + (pad + a.lane * gap - a.y0 - drift) * t;
      const len = 1.6 + t * 22;
      const th = 1.6 - t * 0.6;
      ctx.rect(a.x - len, y, len, th);
    }
    ctx.fill();
  };

  useEffect(() => {
    const c = ref.current;
    if (!c) return;
    const resize = () => {
      const { width: w, height: h } = c.getBoundingClientRect();
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      c.width = Math.round(w * dpr);
      c.height = Math.round(h * dpr);
      c.getContext("2d")?.setTransform(dpr, 0, 0, dpr, 0, 0);
      const n = Math.round((w * h) / density);
      state.current.w = w;
      state.current.h = h;
      state.current.atoms = Array.from({ length: n }, () => spawn(w, h, lanes, Math.random() * (w + 30)));
      draw(0);
    };
    const ro = new ResizeObserver(resize);
    ro.observe(c);
    return () => ro.disconnect();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [lanes, density]);

  // One clock: Framer's frame loop. Still under reduced motion or off screen.
  useAnimationFrame((_, delta) => {
    if (reduce || !inView) return;
    draw(Math.min(delta / 1000, 0.05));
  });

  return <canvas ref={ref} aria-hidden className={`block h-full w-full ${className}`} />;
}
