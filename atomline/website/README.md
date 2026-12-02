# AtomLine website

Single-page marketing site. Next.js (App Router) + TypeScript + Tailwind + Framer Motion, exported as static HTML.

## Edit content
- All copy, links and numbers: `content/site.ts`. Lines marked `PLACEHOLDER` need real values.
- Evaluation results: `content/evals.json`. An empty array shows "Results updating". Each entry:
  `{ "setup": "<exact name from site.ts proof.setups>", "risksCaught": "12 / 14", "costPerRun": "$0.08", "latency": "41 s" }`
- Live demo link: `links.demo` in `content/site.ts`. While it starts with `#`, the "Open the full live demo" button stays hidden.

## Run
```bash
npm install
npm run dev        # http://localhost:3000
npm run build      # static site in ./out
```

## Deploy to Vercel
Push to GitHub, import the repo in Vercel, keep the Next.js preset, deploy. No settings needed.
Or from this folder: `npx vercel --prod`.
After the first deploy, set `url` in `content/site.ts` to the real domain (canonical, sitemap, OG).
