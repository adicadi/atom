"use client";

import { useEffect, useRef, useState } from "react";
import { AnimatePresence, motion, useInView } from "framer-motion";
import { useReduced } from "./useReduced";
import { site } from "@/content/site";

const { stations, chainLabel } = site.hero;
const last = stations.length - 1;
const ease = [0.22, 1, 0.36, 1] as const;
const pad = (i: number) => String(i + 1).padStart(2, "0");

export default function StationChain() {
  const ref = useRef<HTMLDivElement>(null);
  const inView = useInView(ref);
  const reduce = useReduced();
  const [active, setActive] = useState(0);
  const shown = reduce ? last : active;

  // Pulse advances one station at a time, holds at the end, then drains and starts again.
  useEffect(() => {
    if (reduce || !inView) return;
    const t = setTimeout(() => setActive((a) => (a >= last ? 0 : a + 1)), active >= last ? 3200 : 2100);
    return () => clearTimeout(t);
  }, [active, inView, reduce]);

  const move = reduce ? { duration: 0 } : { duration: active === 0 ? 0.6 : 1.1, ease };
  const progress = shown / last;

  return (
    <div ref={ref} aria-label={chainLabel} role="group">
      <div className="relative">
        {/* Track from the first chip's centre to the last chip's centre. */}
        <div aria-hidden className="absolute inset-x-[calc(100%/14)] top-1/2 h-px -translate-y-1/2 bg-white/35" />
        <motion.div
          aria-hidden
          className="absolute inset-x-[calc(100%/14)] top-1/2 h-[2px] -translate-y-1/2 origin-left bg-white"
          initial={false}
          animate={{ scaleX: progress }}
          transition={move}
        />
        <motion.div
          aria-hidden
          className="pointer-events-none absolute inset-x-[calc(100%/14)] top-1/2"
          initial={false}
          animate={{ x: `${progress * 100}%` }}
          transition={move}
        >
          <span className="absolute -left-[7px] -top-[7px] block size-[14px] rounded-full border-2 border-white bg-accent" />
        </motion.div>

        <ol className="relative grid grid-cols-7">
          {stations.map((s, i) => {
            const state = i === shown ? "active" : i < shown ? "done" : "next";
            return (
              <li key={s.name} className="flex justify-center">
                <span
                  className={`relative z-10 inline-flex items-center gap-1.5 rounded-[8px] border px-2 py-1.5 transition-colors duration-500 md:px-3 ${
                    state === "active"
                      ? "border-white bg-white text-accent"
                      : state === "done"
                        ? "border-white bg-accent text-white"
                        : "border-white/45 bg-accent text-white"
                  }`}
                >
                  <span className="t-mono text-[11px] md:text-[12px]">{pad(i)}</span>
                  <span className="hidden text-[14px] font-medium tracking-[-0.01em] md:inline">{s.name}</span>
                  <span className="sr-only">
                    {" "}
                    {s.name}: {s.caption}
                  </span>
                </span>
              </li>
            );
          })}
        </ol>
      </div>

      {/* Captions: under the active chip on desktop, one line on phones. */}
      <div aria-hidden className="mt-3 hidden h-5 grid-cols-7 md:grid">
        {stations.map((s, i) => (
          <div key={s.name} className="flex justify-center">
            <AnimatePresence mode="wait">
              {i === shown && (
                <motion.span
                  className="t-mono whitespace-nowrap text-[12px] text-white"
                  initial={reduce ? false : { opacity: 0, x: -8 }}
                  animate={{ opacity: 1, x: 0 }}
                  exit={{ opacity: 0, x: 8 }}
                  transition={{ duration: reduce ? 0 : 0.45, ease }}
                >
                  {s.caption}
                </motion.span>
              )}
            </AnimatePresence>
          </div>
        ))}
      </div>
      <p aria-hidden className="t-mono mt-3 h-5 text-[12px] text-white md:hidden">
        {pad(shown)} {stations[shown].name} · {stations[shown].caption}
      </p>
    </div>
  );
}
