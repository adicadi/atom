// All copy, links and numbers for the AtomLine site. Edit here; components only read this file.
// Anything marked PLACEHOLDER (or `placeholder: true`) was assumed and must be replaced.

export const site = {
  name: "AtomLine",
  url: "https://atomline.vercel.app", // PLACEHOLDER: production URL, used for canonical, OG and sitemap
  title: "AtomLine: AI agents from customer order to stable production",
  description:
    "AtomLine's agents research, design, test and run production, so new orders reach stable output in days, not weeks, with less material and less scrap.",

  links: {
    // The product walkthrough below; set NEXT_PUBLIC_HARNESS_URL at build time to send it to a hosted Atom instead.
    demo: process.env.NEXT_PUBLIC_HARNESS_URL ?? "#demo",
    contact: "mailto:hello@example.com?subject=AtomLine", // PLACEHOLDER: real inbox
    evaluation: "", // PLACEHOLDER: URL of the full evaluation. Empty hides the link.
  },

  nav: [
    { label: "How it works", href: "#how-it-works" },
    { label: "Live line", href: "#live-line" },
    { label: "Proof", href: "#proof" },
    { label: "Responsible AI", href: "#responsible-ai" },
    { label: "Team", href: "#team" },
  ],
  cta: { primary: "Try the live demo", secondary: "Talk to us", howItWorks: "See how it works", menu: "Menu", close: "Close" },

  hero: {
    label: "AI agents for materials-to-production",
    // The site shows headlines[headlineIndex]. "\n" marks the line break in the big headline.
    headlines: [
      "Order in.\nProduct out.",
      "From customer order to production line, with AI at every station.",
      "Right the first time.",
    ],
    headlineIndex: 0,
    subhead:
      "AtomLine's agents research, design, test and run production, so new orders reach stable output in days, not weeks, with less material and less scrap.",
    fieldIn: ["Customer order", "Materials and standards"],
    fieldOut: ["Stable production", "Every run logged"],
    chainLabel: "One order through seven stations",
    stations: [
      { name: "Research", caption: "Standard found" },
      { name: "Design", caption: "Tooling drawn" },
      { name: "Check", caption: "All dimensions in spec" },
      { name: "Plan", caption: "Line recipe set" },
      { name: "Trial", caption: "Trial passed" },
      { name: "Produce", caption: "Camera alert resolved" },
      { name: "Learn", caption: "Lesson saved" },
    ],
  },

  intro: {
    label: "What AtomLine is",
    statement:
      "AtomLine gives a manufacturer one source of truth, from the customer's order to the last metre off the line. When designs change or demand shifts, its agents update the process, so plants produce faster and at lower cost.",
  },

  problem: {
    label: "The problem",
    heading: "New orders start slow, run heavy and fail late.",
    items: [
      {
        figure: "Weeks",
        title: "From order to stable output",
        text: "A new spec goes through design, tooling and trials before it runs clean. Each step waits on the one before it.",
      },
      {
        figure: "Extra material",
        title: "Margin you pay for by the kilo",
        text: "Plants run products heavier than the standard needs to stay safe. Raw material is their largest cost.",
      },
      {
        figure: "Too late",
        title: "Defects found after the fact",
        text: "Faults often surface in final inspection, after the product is made. By then it is scrap.",
      },
    ],
  },

  how: {
    label: "How it works",
    heading: "Five verbs from order to output.",
    intro: "Agents do the work. People approve the gates. Everything lands in one Material Passport.",
    agentLabel: "Agent does",
    humanLabel: "Human approves",
    steps: [
      {
        verb: "Research",
        sentence: "Start from the standard, not from memory.",
        agent: "Finds the material, the ISO standard, tolerances and required tests, with citations.",
        human: "None. Every finding links to its source.",
      },
      {
        verb: "Design",
        sentence: "Drawings checked before anyone cuts steel.",
        agent:
          "Drafts product and tooling drawings in CAD. A checker agent verifies every dimension against the spec and sends errors back.",
        human: "Design engineer approves.",
      },
      {
        verb: "Prove",
        sentence: "A recipe earns its place on a real trial.",
        agent: "Turns the design into a line recipe, runs a trial and adjusts settings until QC passes.",
        human: "QA locks the golden recipe.",
      },
      {
        verb: "Run",
        sentence: "Eyes on the line, every metre.",
        agent: "Watches gauges and cameras on the live line, explains problems and proposes fixes within safe limits.",
        human: "Operator approves each action.",
      },
      {
        verb: "Learn",
        sentence: "The next order starts smarter.",
        agent: "Turns every run into lessons that make the next order's recipe better.",
        human: "None. Lessons ship with the next recipe.",
      },
    ],
    passport: {
      title: "Material Passport",
      order: "Example order 2611 · PE100 water pipe, Ø110 mm, SDR 11",
      note: "Sample data",
      sections: [
        { title: "Research", rows: [["Material", "PE100"], ["Standard", "ISO 4427-2"], ["Wall", "10.0 mm"]] },
        { title: "Design", rows: [["Die", "D-110-11 rev B"], ["Checker", "All dims in spec"], ["Approved", "Design eng."]] },
        { title: "Prove", rows: [["Melt", "205 °C"], ["Haul-off", "1.7 m/min"], ["Recipe", "Locked by QA"]] },
        { title: "Run", rows: [["Alerts", "1, fix approved"], ["Wall, mean", "10.2 mm"], ["Scrap", "0 m"]] },
        { title: "Learn", rows: [["Lesson", "Check die centring at 3.5 h"]] },
      ],
    },
  },

  demo: {
    label: "The product",
    heading: "One order, from chat to factory floor.",
    intro: "Screens from Atom, our agent workspace, taking one order through three stations. You chat; the agent does the work in the apps beside you.",
    steps: [
      {
        title: "Order to drawing",
        text: "You describe the part. The agent drafts it in CadCraft, live in the sidebar: outline, bore and holes on the right layers, saved as a DXF.",
        image: "/product/1-cadcraft-2d-drawing.jpg",
        alt: "Atom chat beside CadCraft, showing a 120 by 80 mm mounting plate with a centre bore and four corner holes",
      },
      {
        title: "Drawing to 3D part",
        text: "The same agent brings the drawing into SolidCraft and builds the solid part, with every step on an editable timeline.",
        image: "/product/2-solidcraft-3d-part.jpg",
        alt: "SolidCraft showing the extruded 3D mounting plate with its bore and holes, the model browser and the history timeline",
      },
      {
        title: "Recipe to production",
        text: "AtomLine takes the approved recipe to the line and watches it: wall thickness, haul-off speed, scrap and resin saved, in one dashboard.",
        image: "/product/3-atomline-3d-factory.jpg",
        alt: "Atom chat beside the AtomLine 3D factory dashboard showing the extrusion line, wall thickness, haul-off speed, good and scrap counts and resin saved",
      },
    ],
    note: "Screens from Atom running locally. The factory line and its data are simulated.",
  },

  live: {
    label: "Live line",
    example: "Example line: HDPE pipe extrusion",
    heading: "Run the line yourself.",
    intro:
      "Our line simulation, running in your browser: an HDPE pipe extruder with live wall thickness, speed and defect checks. Approve Gate 1 and take the order through planning, trial and production.",
    simTitle: "AtomLine simulation of an HDPE pipe extrusion line",
    disclaimer: "Simulated line and data, for demonstration.",
    demoButton: "Open the full live demo",
  },


  market: {
    label: "Where we start",
    heading: "First line: plastic pipe.",
    text: "HDPE and PE pipe for water and gas is made to tight standards, in high volume, from one expensive input. Every millimetre of wall above the safe minimum is resin paid for and never needed.",
    context:
      "Cities are replacing ageing water networks. A study cited by the World Bank estimates 32 billion cubic metres of water are lost to leaks every year.",
    source: {
      label: "World Bank Water Blog",
      href: "https://blogs.worldbank.org/en/water/what-non-revenue-water-how-can-we-reduce-it-better-water-service",
    },
    nextLabel: "Next",
    next: ["Profiles and tubing", "Sheet and film", "Cable jacketing", "Compounding", "Any materials-to-production workflow"],
  },

  proof: {
    label: "Proof",
    heading: "Measured against simpler setups.",
    intro: "The same orders go through the agent system and through single-prompt baselines. We count the risks each one catches.",
    columns: ["Setup", "Risks caught", "Cost per run", "Latency"],
    // Table rows. Numbers come only from content/evals.json, matched by `setup`. Never type numbers here.
    setups: [
      "AtomLine agents (Nemotron, tool-using)",
      "Baseline: same model, single prompt, no tools",
      "Baseline: DeepSeek, single prompt",
    ],
    updating: "Results updating",
    evaluationLink: "See the full evaluation",
  },

  openModels: {
    label: "Built on open models",
    statement:
      "Recipes are a manufacturer's crown jewels. AtomLine runs on open-weight models so plants can keep their data on infrastructure they control.",
    stackLabel: "Stack",
    // PLACEHOLDER: the brief was cut off at "Stack". Inferred from the eval rows and the repos next to this one; confirm.
    stack: [
      { name: "NVIDIA Nemotron", role: "Open-weight model for agent reasoning and tool use" },
      { name: "DeepSeek", role: "Open-weight baseline for evaluation" },
      { name: "Atom", role: "Plugin-based agent harness that runs every agent" },
      { name: "SolidCraft", role: "Parametric CAD, driven by agents through its MCP server" },
    ],
  },

  responsible: {
    label: "Responsible AI",
    heading: "People own every gate.",
    intro: "AtomLine proposes. Engineers, QA and operators decide.",
    // PLACEHOLDER: the brief was cut off before this section; these follow from the steps above.
    principles: [
      { title: "Approval at every gate", text: "Drawings, the golden recipe and every action on a running line need a named person to approve them." },
      { title: "Fixes stay inside safe limits", text: "Agents only propose settings within limits the plant sets. They never touch interlocks or safety systems." },
      { title: "Every claim has a source", text: "Research cites the standard it came from. Each decision is written to the passport with who approved it." },
      { title: "Your data stays yours", text: "Open-weight models run on hardware the plant controls. Recipes never leave it." },
    ],
  },

  team: {
    label: "Team",
    heading: "Built by people who like lines that run.",
    // PLACEHOLDER: replace every member with real names, roles and one true line each.
    members: [
      { name: "Team member", role: "Agents and evaluation", line: "Replace with a one-line bio.", placeholder: true },
      { name: "Team member", role: "CAD and tooling", line: "Replace with a one-line bio.", placeholder: true },
      { name: "Team member", role: "Process and quality", line: "Replace with a one-line bio.", placeholder: true },
      { name: "Team member", role: "Product and design", line: "Replace with a one-line bio.", placeholder: true },
    ],
  },

  footer: {
    lead: "Running a production line? We would like to see it.",
    note: "Built at a hackathon in 2026. Live line data is simulated.", // PLACEHOLDER: name the hackathon
    copyright: "© 2026 AtomLine",
    backToTop: "Back to top",
  },

  notFound: {
    heading: "Nothing on this line.",
    text: "The page you asked for was never produced.",
    back: "Back to the start",
  },
} as const;
