import type { ReactNode } from "react";

export function Label({ children, className = "" }: { children: ReactNode; className?: string }) {
  return (
    <p className={`t-label flex items-center gap-2 ${className}`}>
      <span aria-hidden className="size-1.5 shrink-0 rounded-full bg-current" />
      {children}
    </p>
  );
}

const variants = {
  blue: "bg-accent text-white hover:bg-ink",
  white: "bg-white text-ink hover:bg-ink hover:text-white",
  ghostLight: "text-white border border-white/50 hover:border-white hover:bg-white hover:text-accent-deep",
  ghostDark: "text-ink border border-ink/25 hover:border-ink hover:bg-ink hover:text-white",
} as const;

export function Button({
  href,
  children,
  variant = "blue",
  className = "",
}: {
  href: string;
  children: ReactNode;
  variant?: keyof typeof variants;
  className?: string;
}) {
  return (
    <a
      href={href}
      {...(/^https?:\/\//.test(href) && { target: "_blank", rel: "noopener noreferrer" })}
      className={`inline-flex h-11 items-center gap-2 rounded-[8px] px-5 text-[15px] font-medium tracking-[-0.01em] transition-colors duration-300 active:translate-y-px ${variants[variant]} ${className}`}
    >
      {children}
      <span aria-hidden className="arrow">→</span>
    </a>
  );
}

/** Section shell: label + heading on the shared 12-column grid. */
export function SectionHead({
  label,
  heading,
  intro,
  id,
}: {
  label: string;
  heading: string;
  intro?: string;
  id: string;
}) {
  return (
    <div className="grid gap-6 md:grid-cols-12 md:gap-10">
      <div className="md:col-span-8">
        <Label className="text-muted">{label}</Label>
        <h2 id={id} className="t-h2 mt-5">
          {heading}
        </h2>
      </div>
      {intro && <p className="t-lead text-muted md:col-span-4 md:self-end">{intro}</p>}
    </div>
  );
}
