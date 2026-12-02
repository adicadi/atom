import Link from "next/link";
import { site } from "@/content/site";
import { Button } from "@/components/ui";
import AtomField from "@/components/AtomField";

export const metadata = { title: `${site.notFound.heading} · ${site.name}` };

export default function NotFound() {
  return (
    <main id="main" className="on-blue flex min-h-[100svh] flex-col bg-accent text-white">
      <div className="wrap flex h-16 items-center">
        <Link href="/" className="text-[18px] font-semibold tracking-[-0.03em]">
          <span className="link-flow">{site.name}</span>
        </Link>
      </div>
      {/* Atoms that never became a line. */}
      <div className="relative min-h-[180px] flex-1">
        <AtomField lock={false} density={900} className="absolute inset-0" />
      </div>
      <div className="wrap pb-14 pt-10">
        <p className="t-mono text-[12px]">404</p>
        <h1 className="t-display mt-4 max-w-[14ch] text-balance">{site.notFound.heading}</h1>
        <p className="t-lead mt-6">{site.notFound.text}</p>
        <Button href="/" variant="white" className="mt-8">
          {site.notFound.back}
        </Button>
      </div>
    </main>
  );
}
