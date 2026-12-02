"use client";

import { motion, useReducedMotion } from "framer-motion";
import { site } from "@/content/site";

const p = site.how.passport;
const ease = [0.22, 1, 0.36, 1] as const;

// One document that fills stage by stage, left to right, as it scrolls into view.
export default function Passport() {
  const reduce = useReducedMotion();
  return (
    <motion.figure
      className="mt-12 rounded-[8px] bg-tint md:mt-16"
      initial="empty"
      whileInView="filled"
      viewport={{ once: true, amount: 0.2 }}
      transition={{ staggerChildren: reduce ? 0 : 0.12, delayChildren: reduce ? 0 : 0.1 }}
    >
      <figcaption className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1 border-b border-ink/15 px-5 py-4 md:px-6">
        <span className="text-[17px] font-medium tracking-[-0.01em]">{p.title}</span>
        <span className="t-mono text-[12px] text-ink/75">{p.order}</span>
        <span className="t-label text-ink/75">{p.note}</span>
      </figcaption>
      <ol className="grid lg:grid-cols-5">
        {p.sections.map((sec, i) => (
          <li key={sec.title} className="relative border-ink/15 px-5 py-5 not-first:border-t md:px-6 lg:not-first:border-t-0 lg:not-first:border-l">
            <p className="t-mono flex items-center gap-2 text-[12px]">
              <span>{String(i + 1).padStart(2, "0")}</span>
              <span className="font-medium">{sec.title}</span>
            </p>
            <div className="relative mt-3">
              {/* Empty form underneath (same rows, dashed, text hidden); the filled entries wipe in over it. */}
              <dl aria-hidden className="select-none space-y-1 text-[13px] leading-[19px] text-transparent">
                {sec.rows.map(([k, v]) => (
                  <div key={k} className="flex justify-between gap-3 border-b border-dashed border-ink/30 pb-[3px]">
                    <dt>{k}</dt>
                    <dd className="t-mono text-right text-[12px]">{v}</dd>
                  </div>
                ))}
              </dl>
              <motion.dl
                className="absolute inset-0 space-y-1 bg-tint text-[13px] leading-[19px]"
                variants={{
                  empty: { clipPath: "inset(0 100% 0 0)" },
                  filled: { clipPath: "inset(0 0% 0 0)", transition: { duration: reduce ? 0 : 0.6, ease } },
                }}
              >
                {sec.rows.map(([k, v]) => (
                  <div key={k} className="flex justify-between gap-3 border-b border-ink/15 pb-[3px]">
                    <dt className="text-ink/75">{k}</dt>
                    <dd className="t-mono text-right text-[12px]">{v}</dd>
                  </div>
                ))}
              </motion.dl>
            </div>
          </li>
        ))}
      </ol>
    </motion.figure>
  );
}
