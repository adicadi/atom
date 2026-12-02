"use client";

import { useEffect, useState } from "react";
import { site } from "@/content/site";

export default function Nav() {
  const [solid, setSolid] = useState(false);
  const [current, setCurrent] = useState("");
  const [open, setOpen] = useState(false);

  useEffect(() => {
    // Light text while over the blue hero, solid bar after it.
    const hero = document.getElementById("top");
    const heroObs = new IntersectionObserver(([e]) => setSolid(!e.isIntersecting), { rootMargin: "-64px 0px 0px 0px" });
    if (hero) heroObs.observe(hero);
    // Mark the section in the middle of the screen as current.
    const secObs = new IntersectionObserver(
      (entries) => entries.forEach((e) => e.isIntersecting && setCurrent(`#${e.target.id}`)),
      { rootMargin: "-45% 0px -50% 0px" },
    );
    document.querySelectorAll("main section[id]").forEach((s) => secObs.observe(s));
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    window.addEventListener("keydown", onKey);
    return () => {
      heroObs.disconnect();
      secObs.disconnect();
      window.removeEventListener("keydown", onKey);
    };
  }, []);

  const light = !solid && !open;

  return (
    <header
      className={`fixed inset-x-0 top-0 z-50 transition-colors duration-300 ${
        light ? "on-blue bg-accent text-white" : "border-b border-line bg-ground text-ink"
      }`}
    >
      <nav aria-label="Main" className="wrap flex h-16 items-center justify-between gap-6">
        <a href="#top" className="group flex items-center gap-2 text-[18px] font-semibold tracking-[-0.03em]" aria-label={`${site.name}, back to top`}>
          <svg aria-hidden viewBox="0 0 20 12" className="h-3 w-5 overflow-visible">
            <g className="transition-transform duration-500 ease-[var(--ease-line)] group-hover:translate-x-[3px]">
              <rect x="0" y="0" width="2" height="2" fill="currentColor" />
              <rect x="3" y="5" width="2" height="2" fill="currentColor" />
              <rect x="0" y="10" width="2" height="2" fill="currentColor" />
            </g>
            <rect x="7" y="0" width="13" height="1.5" fill="currentColor" />
            <rect x="7" y="5.25" width="13" height="1.5" fill="currentColor" />
            <rect x="7" y="10.5" width="13" height="1.5" fill="currentColor" />
          </svg>
          {site.name}
        </a>

        <ul className="hidden items-center gap-7 text-[14px] lg:flex">
          {site.nav.map((l) => (
            <li key={l.href}>
              <a href={l.href} className="inline-flex h-9 items-center" aria-current={current === l.href ? "true" : undefined}>
                <span className="link-flow">{l.label}</span>
              </a>
            </li>
          ))}
        </ul>

        <div className="flex items-center gap-4">
          <a href={site.links.contact} className="hidden h-9 items-center text-[14px] sm:inline-flex">
            <span className="link-flow">{site.cta.secondary}</span>
          </a>
          <a
            href={site.links.demo}
            {...(/^https?:\/\//.test(site.links.demo) && { target: "_blank", rel: "noopener noreferrer" })}
            className={`inline-flex h-9 items-center gap-2 rounded-[8px] px-3.5 text-[14px] font-medium transition-colors duration-300 active:translate-y-px ${
              light ? "bg-white text-ink hover:bg-ink hover:text-white" : "bg-accent text-white hover:bg-ink"
            }`}
          >
            {site.cta.primary}
            <span aria-hidden className="arrow">→</span>
          </a>
          <button
            type="button"
            className="t-label inline-flex h-9 items-center lg:hidden"
            aria-expanded={open}
            aria-controls="mobile-menu"
            onClick={() => setOpen((o) => !o)}
          >
            {open ? site.cta.close : site.cta.menu}
          </button>
        </div>
      </nav>

      <div id="mobile-menu" hidden={!open} className="border-t border-line bg-ground lg:hidden">
        <ul className="wrap py-4">
          {[...site.nav, { label: site.cta.secondary, href: site.links.contact }].map((l) => (
            <li key={l.href} className="border-b border-line last:border-0">
              <a
                href={l.href}
                onClick={() => setOpen(false)}
                aria-current={current === l.href ? "true" : undefined}
                className="flex items-center justify-between py-3.5 text-[22px] tracking-[-0.02em] aria-[current=true]:text-accent-deep"
              >
                {l.label}
                <span aria-hidden className="arrow text-muted">→</span>
              </a>
            </li>
          ))}
        </ul>
      </div>
    </header>
  );
}
