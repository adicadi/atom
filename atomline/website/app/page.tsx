import { site } from "@/content/site";
import evals from "@/content/evals.json";
import Nav from "@/components/Nav";
import AtomField from "@/components/AtomField";
import StationChain from "@/components/StationChain";
import Passport from "@/components/Passport";
import Image from "next/image";
import { Button, Label, SectionHead } from "@/components/ui";

// Shape of one entry in content/evals.json. Missing or null values render as "Results updating".
type Eval = { setup: string; risksCaught?: string | number | null; costPerRun?: string | number | null; latency?: string | number | null };

const { hero, intro, problem, how, demo, live, market, proof, openModels, responsible, team, footer } = site;
const pad = (i: number) => String(i + 1).padStart(2, "0");

export default function Home() {
  const headline = hero.headlines[hero.headlineIndex];
  const results = evals as Eval[];
  const row = (setup: string) => {
    const e = results.find((r) => r.setup === setup);
    return [e?.risksCaught, e?.costPerRun, e?.latency];
  };

  return (
    <>
      <Nav />
      <main id="main">
        {/* Hero */}
        <section id="top" aria-labelledby="hero-title" className="on-blue relative flex min-h-[100svh] flex-col overflow-hidden bg-accent text-white">
          <div className="wrap pt-24 md:pt-28">
            <Label className="fade-in">{hero.label}</Label>
          </div>

          <div className="relative min-h-[200px] flex-1">
            <AtomField className="absolute inset-0" />
            <div className="wrap pointer-events-none absolute inset-x-0 top-0 flex h-full flex-col justify-between py-6 md:py-10">
              <p className="t-mono self-start bg-accent py-1 pr-2 text-[12px] leading-[1.35]">
                <span aria-hidden className="mr-2 inline-block size-1.5 rounded-full bg-white align-middle" />
                {hero.fieldIn[0]}
                <br />
                <span className="ml-[14px]">{hero.fieldIn[1]}</span>
              </p>
              <p className="t-mono self-end bg-accent py-1 pl-2 text-right text-[12px] leading-[1.35]">
                {hero.fieldOut[0]}
                <span aria-hidden className="ml-2 inline-block size-1.5 rounded-full bg-white align-middle" />
                <br />
                <span className="mr-[14px]">{hero.fieldOut[1]}</span>
              </p>
            </div>
          </div>

          <div className="wrap pt-6">
            <StationChain />
          </div>

          <div className="wrap grid gap-8 pb-10 pt-10 md:grid-cols-12 md:items-end md:gap-10 md:pb-14 md:pt-12">
            <h1 id="hero-title" className="t-display md:col-span-7 lg:col-span-8">
              {headline.split("\n").map((line) => (
                <span key={line} className="rise">
                  <span>{line}</span>
                </span>
              ))}
            </h1>
            <div className="fade-in md:col-span-5 lg:col-span-4">
              <p className="text-[17px] leading-[1.5] md:text-[18px]">{hero.subhead}</p>
              <div className="mt-6 flex flex-wrap items-center gap-3">
                <Button href={site.links.demo} variant="white">
                  {site.cta.primary}
                </Button>
                <Button href="#how-it-works" variant="ghostLight">
                  {site.cta.howItWorks}
                </Button>
              </div>
            </div>
          </div>
        </section>

        {/* Intro statement */}
        <section id="intro" aria-labelledby="intro-title" className="wrap pt-20 md:pt-28">
          <Label className="text-muted">{intro.label}</Label>
          <h2 id="intro-title" className="mt-6 max-w-[30ch] text-[clamp(1.75rem,1rem+2.6vw,3.5rem)] font-medium leading-[1.08] tracking-[-0.035em] text-balance">
            {intro.statement}
          </h2>
        </section>

        {/* Problem */}
        <section id="problem" aria-labelledby="problem-title" className="wrap py-20 md:py-28">
          <SectionHead id="problem-title" label={problem.label} heading={problem.heading} />
          <ul className="mt-14 grid border-line md:mt-20 md:grid-cols-3">
            {problem.items.map((it) => (
              <li key={it.figure} className="border-t border-line py-8 [container-type:inline-size] md:border-l md:border-t-0 md:px-6 md:py-2 md:first:border-l-0 md:first:pl-0">
                <p className="t-mono whitespace-nowrap text-[clamp(2rem,11cqi,3.5rem)] leading-none tracking-[-0.05em]">{it.figure}</p>
                <h3 className="mt-8 text-[19px] font-medium tracking-[-0.015em] md:mt-12">{it.title}</h3>
                <p className="mt-2 max-w-[34ch] text-muted">{it.text}</p>
              </li>
            ))}
          </ul>
        </section>

        {/* How it works */}
        <section id="how-it-works" aria-labelledby="how-title" className="border-t border-line py-20 md:py-28">
          <div className="wrap">
            <SectionHead id="how-title" label={how.label} heading={how.heading} intro={how.intro} />
            <ol className="mt-14 grid md:mt-20 lg:grid-cols-5">
              {how.steps.map((s, i) => (
                <li key={s.verb} className="flex flex-col border-t border-line py-8 lg:border-l lg:border-t-0 lg:px-5 lg:py-0 lg:first:border-l-0 lg:first:pl-0">
                  <p className="t-mono text-[12px] text-muted">{pad(i)}</p>
                  <h3 className="t-h3 mt-3">{s.verb}</h3>
                  <p className="mt-4 font-medium leading-[1.4] tracking-[-0.01em]">{s.sentence}</p>
                  <dl className="mt-6 space-y-4 text-[15px] leading-[1.5]">
                    <div>
                      <dt className="t-label text-muted">{how.agentLabel}</dt>
                      <dd className="mt-1.5">{s.agent}</dd>
                    </div>
                    <div>
                      <dt className="t-label text-muted">{how.humanLabel}</dt>
                      <dd className="mt-1.5">{s.human}</dd>
                    </div>
                  </dl>
                </li>
              ))}
            </ol>
            <Passport />
          </div>
        </section>

        {/* Product walkthrough */}
        <section id="demo" aria-labelledby="demo-title" className="border-t border-line py-20 md:py-28">
          <div className="wrap">
            <SectionHead id="demo-title" label={demo.label} heading={demo.heading} intro={demo.intro} />
            <ol className="mt-14 space-y-16 md:mt-20 md:space-y-24">
              {demo.steps.map((s, i) => (
                <li key={s.title} className="grid gap-6 md:grid-cols-12 md:gap-10">
                  <div className="md:col-span-4">
                    <p className="t-mono text-[12px] text-muted">
                      {pad(i)} / {pad(demo.steps.length - 1)}
                    </p>
                    <h3 className="t-h3 mt-3">{s.title}</h3>
                    <p className="mt-4 leading-[1.5]">{s.text}</p>
                  </div>
                  <figure className="md:col-span-8">
                    <Image
                      src={s.image}
                      alt={s.alt}
                      width={3200}
                      height={1800}
                      sizes="(min-width: 768px) 66vw, 100vw"
                      className="h-auto w-full rounded-[10px] border border-line shadow-[0_12px_40px_-12px_rgba(0,0,0,0.25)]"
                    />
                  </figure>
                </li>
              ))}
            </ol>
            <p className="t-label mt-12 text-muted">{demo.note}</p>
          </div>
        </section>

        {/* Live line */}
        <section id="live-line" aria-labelledby="live-title" className="bg-ink py-20 text-white md:py-28">
          <div className="wrap">
            <div className="grid gap-6 md:grid-cols-12 md:gap-10">
              <div className="md:col-span-7">
                <Label className="text-on-ink">
                  {live.label} · {live.example}
                </Label>
                <h2 id="live-title" className="t-h2 mt-5">
                  {live.heading}
                </h2>
              </div>
              <p className="t-lead text-on-ink md:col-span-5 md:self-end lg:col-span-4 lg:col-start-9">{live.intro}</p>
            </div>
            <div className="mt-12 md:mt-16">
              <iframe
                // Vercel serves public/factory.html at the clean URL /factory; `next dev` serves only /factory.html.
                src={process.env.NODE_ENV === "production" ? "/factory" : "/factory.html"}
                title={live.simTitle}
                loading="lazy"
                className="block h-[880px] w-full rounded-[10px] border-0 bg-white"
              />
            </div>
            <div className="mt-8 flex flex-wrap items-center justify-between gap-4 border-t border-white/15 pt-6">
              <p className="t-label text-on-ink">{live.disclaimer}</p>
              {!site.links.demo.startsWith("#") && (
                <Button href={site.links.demo} variant="white">
                  {live.demoButton}
                </Button>
              )}
            </div>
          </div>
        </section>

        {/* Where we start */}
        <section id="market" aria-labelledby="market-title" className="wrap py-20 md:py-28">
          <div className="grid gap-10 md:grid-cols-12">
            <div className="md:col-span-5">
              <Label className="text-muted">{market.label}</Label>
              <h2 id="market-title" className="t-h2 mt-5">
                {market.heading}
              </h2>
            </div>
            <div className="md:col-span-6 md:col-start-7">
              <p className="t-lead">{market.text}</p>
              <p className="mt-6 text-muted">
                {market.context}{" "}
                <a href={market.source.href} className="link-under whitespace-nowrap text-ink" target="_blank" rel="noopener noreferrer">
                  {market.source.label}
                  <span className="sr-only"> (opens in a new tab)</span>
                </a>
              </p>
              <div className="mt-10 border-t border-line pt-5">
                <p className="t-label text-muted">{market.nextLabel}</p>
                <ul className="mt-4 flex flex-wrap gap-2">
                  {market.next.map((n) => (
                    <li key={n} className="rounded-[8px] border border-line px-3 py-1.5 text-[14px]">
                      {n}
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          </div>
        </section>

        {/* Proof */}
        <section id="proof" aria-labelledby="proof-title" className="border-t border-line py-20 md:py-28">
          <div className="wrap">
            <SectionHead id="proof-title" label={proof.label} heading={proof.heading} intro={proof.intro} />
            <table className="mt-14 hidden w-full border-collapse text-left md:mt-20 md:table">
              <caption className="sr-only">{proof.heading}</caption>
              <thead>
                <tr className="border-b border-ink">
                  {proof.columns.map((c, i) => (
                    <th key={c} scope="col" className={`t-label pb-3 font-normal text-muted ${i ? "w-[17%] text-right" : ""}`}>
                      {c}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {proof.setups.map((s, r) => (
                  <tr key={s} className="border-b border-line">
                    <th scope="row" className={`py-6 pr-6 text-[19px] tracking-[-0.015em] ${r === 0 ? "font-medium" : "font-normal"}`}>
                      {s}
                    </th>
                    {row(s).map((v, i) => (
                      <td key={i} className={`t-mono py-6 text-right ${v == null ? "text-[13px] text-muted" : "text-[19px]"}`}>
                        {v ?? proof.updating}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
            {/* Phones: one block per setup */}
            <ul className="mt-12 md:hidden">
              {proof.setups.map((s) => (
                <li key={s} className="border-t border-line py-6">
                  <p className="text-[18px] font-medium tracking-[-0.015em]">{s}</p>
                  <dl className="mt-3 grid grid-cols-3 gap-3">
                    {row(s).map((v, i) => (
                      <div key={i}>
                        <dt className="t-label text-muted">{proof.columns[i + 1]}</dt>
                        <dd className={`t-mono mt-1 ${v == null ? "text-[12px] text-muted" : "text-[17px]"}`}>{v ?? proof.updating}</dd>
                      </div>
                    ))}
                  </dl>
                </li>
              ))}
            </ul>
            {site.links.evaluation && (
              <a href={site.links.evaluation} className="link-flow mt-8 inline-flex items-center gap-2 font-medium">
                {proof.evaluationLink}
                <span aria-hidden className="arrow">→</span>
              </a>
            )}
          </div>
        </section>

        {/* Open models */}
        <section id="open-models" aria-labelledby="open-title" className="bg-tint py-24 md:py-32">
          <div className="wrap">
            <Label>{openModels.label}</Label>
            <h2 id="open-title" className="mt-6 max-w-[26ch] text-[clamp(1.75rem,1rem+2.6vw,3.5rem)] font-medium leading-[1.08] tracking-[-0.035em] text-balance">
              {openModels.statement}
            </h2>
            <div className="mt-14 md:mt-20">
              <p className="t-label">{openModels.stackLabel}</p>
              <ul className="mt-4 grid border-t border-ink/20 sm:grid-cols-2 lg:grid-cols-4">
                {openModels.stack.map((s) => (
                  <li key={s.name} className="border-b border-ink/20 py-5 sm:pr-6 lg:border-b-0 lg:border-l lg:px-5 lg:first:border-l-0 lg:first:pl-0">
                    <p className="text-[19px] font-medium tracking-[-0.015em]">{s.name}</p>
                    <p className="mt-1 text-[15px] text-ink/80">{s.role}</p>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </section>

        {/* Responsible AI */}
        <section id="responsible-ai" aria-labelledby="resp-title" className="wrap py-20 md:py-28">
          <div className="grid gap-10 md:grid-cols-12">
            <div className="md:col-span-5">
              <div className="md:sticky md:top-28">
                <Label className="text-muted">{responsible.label}</Label>
                <h2 id="resp-title" className="t-h2 mt-5">
                  {responsible.heading}
                </h2>
                <p className="t-lead mt-6 text-muted">{responsible.intro}</p>
              </div>
            </div>
            <ul className="md:col-span-6 md:col-start-7">
              {responsible.principles.map((p) => (
                <li key={p.title} className="border-t border-line py-7 last:border-b">
                  <h3 className="text-[22px] font-medium tracking-[-0.02em]">{p.title}</h3>
                  <p className="mt-2 max-w-[48ch] text-muted">{p.text}</p>
                </li>
              ))}
            </ul>
          </div>
        </section>

        {/* Team */}
        <section id="team" aria-labelledby="team-title" className="border-t border-line py-20 md:py-28">
          <div className="wrap">
            <SectionHead id="team-title" label={team.label} heading={team.heading} />
            <ul className="mt-14 grid sm:grid-cols-2 md:mt-20 lg:grid-cols-4">
              {team.members.map((m, i) => (
                <li key={i} className="border-t border-line py-6 sm:pr-6 lg:border-l lg:border-t-0 lg:px-5 lg:py-0 lg:first:border-l-0 lg:first:pl-0">
                  <p className="t-label text-muted">{m.role}</p>
                  <p className="mt-3 text-[24px] font-medium tracking-[-0.025em]">{m.name}</p>
                  <p className="mt-2 text-[15px] text-muted">{m.line}</p>
                </li>
              ))}
            </ul>
          </div>
        </section>
      </main>

      {/* Footer */}
      <footer className="on-blue relative overflow-hidden bg-accent text-white">
        <div className="wrap pb-10 pt-20 md:pt-28">
          <p className="t-lead max-w-[30ch]">{footer.lead}</p>
          <a href={site.links.contact} className="group mt-6 inline-flex items-baseline gap-4">
            <span className="t-display">{site.cta.secondary}</span>
            <span aria-hidden className="arrow text-[clamp(2rem,1rem+4vw,5rem)] leading-none">→</span>
          </a>
        </div>
        <div className="relative h-[140px] md:h-[180px]">
          <AtomField lanes={6} density={700} className="absolute inset-0" />
        </div>
        <div className="wrap">
        <div className="flex flex-col gap-6 border-t border-white/30 py-6 md:flex-row md:items-center md:justify-between">
          <ul className="flex flex-wrap gap-x-6 gap-y-2 text-[14px]">
            {site.nav.map((l) => (
              <li key={l.href}>
                <a href={l.href} className="inline-flex h-8 items-center">
                  <span className="link-flow">{l.label}</span>
                </a>
              </li>
            ))}
          </ul>
          <div className="t-mono flex flex-wrap gap-x-6 gap-y-1 text-[12px]">
            <span>{footer.note}</span>
            <span>{footer.copyright}</span>
            <a href="#top" className="inline-flex h-8 items-center">
              <span className="link-flow">{footer.backToTop}</span>
            </a>
          </div>
        </div>
        </div>
      </footer>
    </>
  );
}
