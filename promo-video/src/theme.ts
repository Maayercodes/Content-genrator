// ─── BrandFlux Design Tokens ───────────────────────────────────────
// Extracted from frontend/tailwind.config.ts so every scene is on-brand.

export const BRAND = {
  bg:           "#05060A",
  surface:      "#0D0F16",
  surfaceAlt:   "#131722",
  border:       "#1C2030",

  primary:      "#1558C9",   // cobalt
  primaryLight: "#4C8DFF",
  primaryGlow:  "rgba(21, 88, 201, 0.25)",

  accent:       "#D4FF24",   // electric lime
  accentHover:  "#C5F216",

  text:         "#F4F5F7",
  muted:        "#8A90A2",

  success:      "#10B981",
  danger:       "#EF4444",

  // Social platform colours
  facebook:  "#1877F2",
  instagram: "#E1306C",
  linkedin:  "#0A66C2",
  twitter:   "#F5F5F5",   // X uses near-white on dark
  tiktok:    "#25F4EE",
} as const;

export const FONT = {
  heading: "Plus Jakarta Sans, Inter, -apple-system, sans-serif",
  body:    "Plus Jakarta Sans, Inter, -apple-system, sans-serif",
} as const;

// 1920×1080 @ 30 fps
export const VIDEO = {
  width:  1920,
  height: 1080,
  fps:    30,
  durationInFrames: 30 * 30,   // 30 seconds total
} as const;
