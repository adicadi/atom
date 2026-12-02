"use client";

import { useEffect, useRef, useState } from "react";
import { AnimatePresence, motion, useInView } from "framer-motion";
import { useReduced } from "./useReduced";
import { site } from "@/content/site";

const L = site.live;
const ease = [0.22, 1, 0.36, 1] as const;

// Line geometry in SVG units (viewBox 1200 x 260). Pipe leaves the die at x=270 and moves at 60 units/s.
const PIPE_START = 270;
const PIPE_END = 1180;
const SPEED = 60;
const CAMERA_X = 490;
const STATIC_DEFECT_X = 560; // where the defect sits when motion is reduced
const labelsX = [130, 250, 385, 610, 820, 950, 1040];

type Alert = "none" | "open" | "approved" | "rejected";

export default function LiveLine() {
  const ref = useRef<HTMLDivElement>(null);
  const inView = useInView(ref, { margin: "-10% 0px" });
  const reduce = useReduced();
  const [defectKey, setDefectKey] = useState(0);
  const [spawned, setDefectOn] = useState(false);
  const [alertState, setAlert] = useState<Alert>("none");
  // Reduced motion: a still line with the defect already caught and the alert waiting.
  const defectOn = spawned || reduce;
  const alert: Alert = reduce && alertState === "none" ? "open" : alertState;
  const [resin, setResin] = useState<number>(L.resinStartKg);
  const first = useRef(true);

  // Spawn a defect at the die ~8 s after the line is clear and no alert is waiting.
  useEffect(() => {
    if (reduce || !inView || defectOn || alert === "open") return;
    const t = setTimeout(() => {
      first.current = false;
      setDefectKey((k) => k + 1);
      setAlert("none");
      setDefectOn(true);
    }, first.current ? 1800 : 8000);
    return () => clearTimeout(t);
  }, [reduce, inView, defectOn, alert]);

  // Resin counter ticks while the line runs.
  useEffect(() => {
    if (reduce || !inView) return;
    const t = setInterval(() => setResin((r) => Math.round((r + 0.1) * 10) / 10), 1200);
    return () => clearInterval(t);
  }, [reduce, inView]);

  const cleared = alert === "approved";
  const flash = alert === "open";

  return (
    <div ref={ref} className={inView && !reduce ? "" : "paused"}>
      <figure>
        <div className="relative -mx-5 aspect-[7/4] overflow-hidden md:mx-0 md:aspect-[1200/260]">
          <svg viewBox="0 0 1200 260" preserveAspectRatio="xMidYMid slice" className="absolute inset-0 h-full w-full" role="img" aria-label={L.figureLabel}>
            <defs>
              <clipPath id="pipe-clip">
                <rect x={PIPE_START} y="137" width={PIPE_END - PIPE_START} height="26" />
              </clipPath>
            </defs>

            {/* Pipe */}
            <rect x={PIPE_START} y="137" width={PIPE_END - PIPE_START} height="26" fill="#262624" stroke="#6b6a65" strokeWidth="1" />
            <g clipPath="url(#pipe-clip)">
              <g className="line-ticks">
                {Array.from({ length: 17 }, (_, i) => (
                  <line key={i} x1={210 + i * 60} x2={210 + i * 60} y1="141" y2="159" stroke="#f6f5f1" strokeOpacity="0.28" />
                ))}
              </g>
              {/* Defect: a thick streak on the wall, riding the pipe to the saw */}
              <AnimatePresence>
                {defectOn && (
                  <motion.g
                    key={defectKey}
                    initial={{ x: reduce ? STATIC_DEFECT_X : PIPE_START, opacity: 1 }}
                    animate={{ x: reduce ? STATIC_DEFECT_X : PIPE_END + 60, opacity: cleared ? 0 : 1 }}
                    exit={{ opacity: 0 }}
                    transition={{
                      x: reduce ? { duration: 0 } : { duration: (PIPE_END + 60 - PIPE_START) / SPEED, ease: "linear" },
                      opacity: { duration: reduce ? 0 : 1.2, ease },
                    }}
                    onUpdate={(v) => {
                      // The camera sees the defect as it passes underneath.
                      if (!reduce && Number(v.x) >= CAMERA_X) setAlert((a) => (a === "none" ? "open" : a));
                    }}
                    onAnimationComplete={() => {
                      if (!reduce) setDefectOn(false);
                    }}
                  >
                    <rect x="-50" y="137" width="50" height="8" fill="#f6f5f1" />
                    <rect x="-50" y="145" width="50" height="2" fill="#f6f5f1" fillOpacity="0.5" />
                  </motion.g>
                )}
              </AnimatePresence>
            </g>

            {/* Stations: outlines over the pipe, translucent so the pipe reads through */}
            <g fill="#141414" fillOpacity="0.55" stroke="#d8d6ce" strokeWidth="1.2">
              {/* Extruder: hopper, barrel, motor */}
              <path d="M78 62h64l-18 64h-28z" />
              <rect x="40" y="126" width="190" height="48" rx="4" />
              <rect x="10" y="134" width="30" height="32" rx="2" />
              {/* Die */}
              <rect x="230" y="116" width="40" height="68" rx="3" />
              {/* Vacuum tank */}
              <rect x="300" y="108" width="170" height="84" rx="6" />
              <line x1="306" x2="464" y1="122" y2="122" strokeDasharray="6 6" />
              {/* Cooling with spray */}
              <rect x="510" y="108" width="210" height="84" rx="6" />
              {[540, 580, 620, 660, 700].map((x) => (
                <line key={x} x1={x} x2={x} y1="114" y2="128" />
              ))}
              {/* Haul-off belts */}
              <rect x="760" y="110" width="120" height="22" rx="11" />
              <rect x="760" y="168" width="120" height="22" rx="11" />
              {/* Printer */}
              <rect x="915" y="88" width="70" height="40" rx="3" />
              <line x1="950" x2="950" y1="128" y2="136" />
              {/* Saw */}
              <circle cx="1040" cy="110" r="22" />
              <line x1="1040" x2="1040" y1="88" y2="132" />
            </g>

            {/* Camera above the line, between vacuum tank and cooling */}
            <g>
              <path
                d={`M${CAMERA_X - 8} 50 L${CAMERA_X - 22} 136 M${CAMERA_X + 8} 50 L${CAMERA_X + 22} 136`}
                stroke={flash ? "#1f6feb" : "#6b6a65"}
                strokeDasharray="4 4"
                className="transition-[stroke] duration-300"
              />
              <rect x={CAMERA_X - 20} y="22" width="40" height="28" rx="4" fill={flash ? "#1f6feb" : "#141414"} stroke={flash ? "#1f6feb" : "#d8d6ce"} className="transition-[fill,stroke] duration-300" />
              <circle cx={CAMERA_X} cy="36" r="7" fill="none" stroke="#f6f5f1" />
              <text x={CAMERA_X + 30} y="41" className="t-mono" fontSize="16" fill="#a9a79f">
                {L.camera}
              </text>
              {flash && !reduce && (
                <circle cx={CAMERA_X} cy="36" r="7" fill="none" stroke="#1f6feb" strokeWidth="2">
                  <animate attributeName="r" from="7" to="30" dur="1.4s" repeatCount="indefinite" />
                  <animate attributeName="stroke-opacity" from="1" to="0" dur="1.4s" repeatCount="indefinite" />
                </circle>
              )}
            </g>

            {/* Station labels */}
            <g className="t-mono" fontSize="17" fill="#a9a79f" textAnchor="middle">
              {L.stations.map((s, i) => (
                <text key={s} x={labelsX[i]} y="232">
                  {s}
                </text>
              ))}
            </g>
          </svg>
        </div>
        <ol className="mt-4 flex flex-wrap gap-x-3 gap-y-1 md:hidden" aria-label="Stations">
          {L.stations.map((s, i) => (
            <li key={s} className="t-mono text-[12px] text-on-ink">
              {String(i + 1).padStart(2, "0")} {s}
            </li>
          ))}
        </ol>
      </figure>

      <div className="mt-8 grid gap-6 border-t border-white/15 pt-8 md:mt-10 md:grid-cols-12 md:gap-10">
        <div className="md:col-span-5">
          <p className="t-label text-on-ink">{L.resinLabel}</p>
          <p className="t-mono mt-3 text-[clamp(2.5rem,1.5rem+3vw,4rem)] leading-none tracking-[-0.04em] text-white">
            {resin.toFixed(1)}
            <span className="ml-2 text-[0.4em] tracking-normal text-on-ink">kg</span>
          </p>
        </div>

        {/* Alert slot: height reserved so nothing shifts when a card arrives */}
        <div className="min-h-[188px] md:col-span-7" aria-live="polite">
          <AnimatePresence mode="wait" initial={false}>
            {alert === "open" ? (
              <motion.div
                key="alert"
                initial={{ opacity: 0, x: -24 }}
                animate={{ opacity: 1, x: 0 }}
                exit={{ opacity: 0, x: 24 }}
                transition={{ duration: reduce ? 0 : 0.5, ease }}
                className="flex gap-5 rounded-[8px] border border-accent bg-[#1b1b1a] p-5"
              >
                <svg viewBox="0 0 60 60" className="size-14 shrink-0" role="img" aria-label={L.alert.crossSection}>
                  <circle cx="30" cy="30" r="24" fill="#f6f5f1" />
                  <circle cx="26" cy="30" r="16" fill="#1b1b1a" />
                  <path d="M54 30h5" stroke="#1f6feb" strokeWidth="2" />
                </svg>
                <div className="min-w-0">
                  <p className="font-medium text-white">{L.alert.title}</p>
                  <p className="mt-1 text-[15px] text-on-ink">
                    {L.alert.cause} {L.alert.fix}
                  </p>
                  <div className="mt-4 flex gap-3">
                    <button
                      type="button"
                      onClick={() => setAlert("approved")}
                      className="inline-flex h-10 items-center gap-2 rounded-[8px] bg-accent px-4 text-[15px] font-medium text-white transition-colors hover:bg-white hover:text-ink active:translate-y-px"
                    >
                      {L.alert.approve}
                      <span aria-hidden className="arrow">→</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => setAlert("rejected")}
                      className="inline-flex h-10 items-center rounded-[8px] border border-white/40 px-4 text-[15px] text-white transition-colors hover:border-white hover:bg-white hover:text-ink active:translate-y-px"
                    >
                      {L.alert.reject}
                    </button>
                  </div>
                </div>
              </motion.div>
            ) : (
              <motion.p
                key={alert}
                initial={{ opacity: 0, x: -12 }}
                animate={{ opacity: 1, x: 0 }}
                exit={{ opacity: 0 }}
                transition={{ duration: reduce ? 0 : 0.4, ease }}
                className="t-mono flex items-center gap-3 rounded-[8px] border border-white/15 p-5 text-[13px] text-white"
              >
                <span aria-hidden className={`size-2 rounded-full ${alert === "approved" ? "bg-accent" : "bg-on-ink"}`} />
                {alert === "approved" ? L.alert.approved : alert === "rejected" ? L.alert.rejected : L.alert.waiting}
              </motion.p>
            )}
          </AnimatePresence>
        </div>
      </div>
    </div>
  );
}
