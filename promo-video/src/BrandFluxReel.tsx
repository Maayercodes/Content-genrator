import React from "react";
import {
  AbsoluteFill,
  Sequence,
  Audio,
  useCurrentFrame,
  interpolate,
  staticFile,
  spring,
  useVideoConfig,
  Img,
} from "remotion";
import { BRAND, FONT } from "./theme";

// Real BrandFlux SVG Logo
const LOGO_SVG = `data:image/svg+xml,${encodeURIComponent(`<svg width="64" height="64" viewBox="0 0 64 64" fill="none" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <linearGradient id="bfBgGrad" x1="0" y1="0" x2="64" y2="64" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#161B28" />
      <stop offset="100%" stop-color="#07090F" />
    </linearGradient>
    <linearGradient id="bfBlueGrad" x1="16" y1="14" x2="48" y2="34" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#3B82F6" />
      <stop offset="100%" stop-color="#1D4ED8" />
    </linearGradient>
    <linearGradient id="bfVoltGrad" x1="16" y1="30" x2="48" y2="50" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#E2FF4A" />
      <stop offset="100%" stop-color="#A3E635" />
    </linearGradient>
    <filter id="bfVoltGlow" x="-20%" y="-20%" width="140%" height="140%">
      <feGaussianBlur stdDeviation="2.5" result="blur" />
      <feComposite in="SourceGraphic" in2="blur" operator="over" />
    </filter>
  </defs>
  <rect width="64" height="64" rx="18" fill="url(#bfBgGrad)" />
  <rect x="0.75" y="0.75" width="62.5" height="62.5" rx="17.25" stroke="#252D40" stroke-width="1.5" />
  <path d="M19 16C19 14.8954 19.8954 14 21 14H35C40.5228 14 45 18.4772 45 24C45 29.5228 40.5228 34 35 34H21C19.8954 34 19 33.1046 19 32V16Z" fill="url(#bfBlueGrad)" />
  <path d="M26 20H34C36.2091 20 38 21.7909 38 24C38 26.2091 36.2091 28 34 28H26V20Z" fill="#0C0F17" />
  <path d="M19 28H37C42.5228 28 47 32.4772 47 38C47 43.5228 42.5228 48 37 48H21C19.8954 48 19 47.1046 19 46V28Z" fill="url(#bfVoltGrad)" filter="url(#bfVoltGlow)" />
  <path d="M26 34H36C38.2091 34 40 35.7909 40 38C40 40.2091 38.2091 42 36 42H26V34Z" fill="#07090F" />
  <circle cx="45" cy="18" r="2.5" fill="#E2FF4A" />
</svg>`)}`;

// Full-bleed studio background with generous ambient lighting
const VerticalBackdrop: React.FC<{ accentColor?: string }> = ({ accentColor = BRAND.primary }) => (
  <>
    <div
      style={{
        position: "absolute",
        inset: 0,
        backgroundImage: `linear-gradient(${BRAND.border} 1px, transparent 1px), linear-gradient(90deg, ${BRAND.border} 1px, transparent 1px)`,
        backgroundSize: "72px 72px",
        opacity: 0.35,
      }}
    />
    <div
      style={{
        position: "absolute",
        top: "20%",
        left: "50%",
        width: 1100,
        height: 1100,
        marginLeft: -550,
        borderRadius: "50%",
        background: `radial-gradient(circle, ${accentColor}25 0%, transparent 65%)`,
        filter: "blur(110px)",
      }}
    />
  </>
);

// ── Scene 1 (0-5s): Spacious Hero Hook (Not Congested!) ──────────
const ReelScene1: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const logoScale = spring({ frame: frame - 4, fps, from: 0.4, to: 1, durationInFrames: 28, config: { damping: 11 } });
  const logoOp = interpolate(frame, [4, 18], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const textOp = interpolate(frame, [18, 36], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const pillOp = interpolate(frame, [36, 54], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });

  return (
    <AbsoluteFill
      style={{
        background: BRAND.bg,
        display: "flex",
        flexDirection: "column",
        justifyContent: "space-between",
        alignItems: "center",
        padding: "200px 54px 230px 54px",
      }}
    >
      <VerticalBackdrop accentColor={BRAND.primary} />

      {/* Top Badge */}
      <div
        style={{
          zIndex: 2,
          padding: "14px 36px",
          borderRadius: 999,
          background: `${BRAND.primary}25`,
          border: `2px solid ${BRAND.primaryLight}70`,
          boxShadow: `0 0 35px ${BRAND.primary}30`,
        }}
      >
        <span
          style={{
            fontFamily: FONT.heading,
            fontSize: 22,
            fontWeight: 800,
            color: BRAND.primaryLight,
            letterSpacing: 4,
            textTransform: "uppercase",
          }}
        >
          AI Social Media Engine
        </span>
      </div>

      {/* Hero Center: Large Glowing Logo & Grand Brand Title */}
      <div
        style={{
          zIndex: 2,
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          gap: 24,
          textAlign: "center",
        }}
      >
        <div
          style={{
            width: 220,
            height: 220,
            transform: `scale(${logoScale})`,
            opacity: logoOp,
            filter: `drop-shadow(0 0 70px ${BRAND.primary}B0) drop-shadow(0 0 30px ${BRAND.accent}70)`,
          }}
        >
          <Img src={LOGO_SVG} style={{ width: "100%", height: "100%" }} />
        </div>

        <div style={{ opacity: textOp, marginTop: 12 }}>
          <h1
            style={{
              fontFamily: FONT.heading,
              fontSize: 104,
              fontWeight: 900,
              color: BRAND.text,
              letterSpacing: "-4px",
              lineHeight: 1,
            }}
          >
            Brand<span style={{ color: BRAND.accent }}>flux</span>
          </h1>
          <p
            style={{
              fontFamily: FONT.heading,
              fontSize: 36,
              fontWeight: 700,
              color: BRAND.muted,
              marginTop: 20,
              lineHeight: 1.35,
              maxWidth: 820,
            }}
          >
            Turn Your Website Into Daily Social Content
          </p>
        </div>
      </div>

      {/* Spacious Floating Feature Banner at Bottom */}
      <div
        style={{
          zIndex: 2,
          opacity: pillOp,
          width: "100%",
          maxWidth: 900,
          padding: "26px 40px",
          borderRadius: 999,
          background: `${BRAND.surface}F0`,
          border: `2px solid ${BRAND.primaryLight}50`,
          boxShadow: `0 20px 50px rgba(0,0,0,0.7), 0 0 40px ${BRAND.primary}25`,
          display: "flex",
          justifyContent: "space-around",
          alignItems: "center",
        }}
      >
        <span style={{ fontFamily: FONT.heading, fontSize: 22, fontWeight: 800, color: BRAND.text }}>
          ⚡ 1-Click Sync
        </span>
        <span style={{ color: BRAND.primaryLight, fontSize: 20 }}>•</span>
        <span style={{ fontFamily: FONT.heading, fontSize: 22, fontWeight: 800, color: BRAND.accent }}>
          🎯 AI Brand Kit
        </span>
        <span style={{ color: BRAND.primaryLight, fontSize: 20 }}>•</span>
        <span style={{ fontFamily: FONT.heading, fontSize: 22, fontWeight: 800, color: BRAND.text }}>
          🌐 5 Platforms
        </span>
      </div>
    </AbsoluteFill>
  );
};

// ── Scene 2 (5-10s): Pain Points (3 Spacious Cards with Breathing Room) ──────────
const PROBLEMS = [
  { text: "Managing 5 social accounts manually", sub: "Hours lost everyday copying, pasting & formatting", icon: "⏰" },
  { text: "Inconsistent brand voice and designs", sub: "Unprofessional and disjointed look across channels", icon: "🎭" },
  { text: "Endless writer's block for captions", sub: "Creative burnout trying to keep up with algorithms", icon: "😤" },
];

const ReelScene2: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const wipe = interpolate(frame, [105, 140], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });

  return (
    <AbsoluteFill
      style={{
        background: BRAND.bg,
        display: "flex",
        flexDirection: "column",
        justifyContent: "space-between",
        alignItems: "center",
        padding: "200px 54px 230px 54px",
      }}
    >
      <VerticalBackdrop accentColor={BRAND.danger} />

      {/* Header */}
      <div style={{ zIndex: 2, textAlign: "center" }}>
        <div
          style={{
            display: "inline-block",
            padding: "12px 32px",
            borderRadius: 999,
            background: `${BRAND.danger}25`,
            border: `2px solid ${BRAND.danger}70`,
          }}
        >
          <span
            style={{
              fontFamily: FONT.heading,
              fontSize: 22,
              fontWeight: 800,
              color: BRAND.danger,
              textTransform: "uppercase",
              letterSpacing: 4,
            }}
          >
            Social Media Burnout?
          </span>
        </div>
        <h2
          style={{
            fontFamily: FONT.heading,
            fontSize: 70,
            fontWeight: 900,
            color: BRAND.text,
            marginTop: 18,
            letterSpacing: "-2px",
          }}
        >
          Sound Familiar?
        </h2>
      </div>

      {/* 3 Spacious Cards with Large Typography */}
      <div style={{ zIndex: 2, display: "flex", flexDirection: "column", gap: 32, width: "100%", maxWidth: 940 }}>
        {PROBLEMS.map((p, i) => {
          const delay = 8 + i * 18;
          const op = interpolate(frame, [delay, delay + 14], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
          const y = spring({ frame: frame - delay, fps, from: 50, to: 0, durationInFrames: 20 });
          return (
            <div
              key={i}
              style={{
                position: "relative",
                padding: "36px 36px",
                borderRadius: 26,
                background: `${BRAND.surface}F8`,
                border: `2px solid ${BRAND.danger}40`,
                display: "flex",
                alignItems: "center",
                gap: 26,
                opacity: op,
                transform: `translateY(${y}px)`,
                boxShadow: `0 20px 50px rgba(0,0,0,0.7)`,
                overflow: "hidden",
              }}
            >
              <div
                style={{
                  width: 80,
                  height: 80,
                  borderRadius: 22,
                  background: `${BRAND.danger}20`,
                  border: `2px solid ${BRAND.danger}60`,
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  fontSize: 38,
                  flexShrink: 0,
                }}
              >
                {p.icon}
              </div>
              <div style={{ flex: 1 }}>
                <span
                  style={{
                    fontFamily: FONT.heading,
                    fontSize: 30,
                    fontWeight: 800,
                    color: BRAND.text,
                    display: "block",
                    lineHeight: 1.25,
                  }}
                >
                  {p.text}
                </span>
                <span
                  style={{
                    fontFamily: FONT.body,
                    fontSize: 20,
                    color: BRAND.muted,
                    display: "block",
                    marginTop: 8,
                    lineHeight: 1.35,
                  }}
                >
                  {p.sub}
                </span>
              </div>
              {/* Strike-through line */}
              <div
                style={{
                  position: "absolute",
                  left: 0,
                  top: "50%",
                  height: 6,
                  width: `${wipe * 105}%`,
                  background: BRAND.accent,
                  boxShadow: `0 0 25px ${BRAND.accent}`,
                }}
              />
            </div>
          );
        })}
      </div>

      {/* Bottom Solution Bar */}
      <div
        style={{
          zIndex: 2,
          padding: "18px 44px",
          borderRadius: 999,
          background: `${BRAND.surfaceAlt}EE`,
          border: `2px solid ${BRAND.accent}80`,
          boxShadow: `0 0 35px ${BRAND.accent}25`,
        }}
      >
        <span style={{ fontFamily: FONT.heading, fontSize: 24, fontWeight: 800, color: BRAND.accent }}>
          Brandflux Automates It All ↓
        </span>
      </div>
    </AbsoluteFill>
  );
};

// ── Scene 3 (10-15s): Workflow (3 Clean Native Mobile Steps) ──────────
const ReelScene3: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const steps = [
    {
      num: "01",
      title: "1. Scan Website URL",
      desc: "Auto-extracts logo, brand voice, fonts and colors in 1 click",
      tag: "EXTRACTED",
      icon: "🌐",
      color: BRAND.primaryLight,
    },
    {
      num: "02",
      title: "2. AI Post Generation",
      desc: "Generates high-res visuals, tailored captions & hashtags instantly",
      tag: "1K · 2K · 4K",
      icon: "✨",
      color: BRAND.accent,
    },
    {
      num: "03",
      title: "3. One-Click Multi-Publish",
      desc: "Instant live publish to Facebook, Instagram, LinkedIn, X & TikTok",
      tag: "✓ SYNC ACTIVE",
      icon: "🚀",
      color: BRAND.success,
    },
  ];

  return (
    <AbsoluteFill
      style={{
        background: BRAND.bg,
        display: "flex",
        flexDirection: "column",
        justifyContent: "space-between",
        alignItems: "center",
        padding: "200px 54px 230px 54px",
      }}
    >
      <VerticalBackdrop accentColor={BRAND.primaryLight} />

      {/* Header */}
      <div style={{ zIndex: 2, textAlign: "center" }}>
        <div
          style={{
            display: "inline-block",
            padding: "12px 32px",
            borderRadius: 999,
            background: `${BRAND.primary}25`,
            border: `2px solid ${BRAND.primaryLight}70`,
          }}
        >
          <span
            style={{
              fontFamily: FONT.heading,
              fontSize: 22,
              fontWeight: 800,
              color: BRAND.primaryLight,
              textTransform: "uppercase",
              letterSpacing: 4,
            }}
          >
            Automated Pipeline
          </span>
        </div>
        <h2
          style={{
            fontFamily: FONT.heading,
            fontSize: 70,
            fontWeight: 900,
            color: BRAND.text,
            marginTop: 18,
            letterSpacing: "-2px",
          }}
        >
          From URL to Live Content
        </h2>
      </div>

      {/* 3 Native Mobile Step Cards */}
      <div style={{ zIndex: 2, display: "flex", flexDirection: "column", gap: 32, width: "100%", maxWidth: 940 }}>
        {steps.map((s, idx) => {
          const delay = 10 + idx * 16;
          const op = interpolate(frame, [delay, delay + 14], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
          const sc = spring({ frame: frame - delay, fps, from: 0.88, to: 1, durationInFrames: 20 });
          return (
            <div
              key={idx}
              style={{
                padding: "36px 36px",
                borderRadius: 26,
                background: `${BRAND.surface}F8`,
                border: `2px solid ${s.color}60`,
                boxShadow: `0 20px 50px rgba(0,0,0,0.7), 0 0 35px ${s.color}20`,
                display: "flex",
                alignItems: "center",
                gap: 26,
                opacity: op,
                transform: `scale(${sc})`,
              }}
            >
              <div
                style={{
                  width: 80,
                  height: 80,
                  borderRadius: 22,
                  background: `${s.color}25`,
                  border: `2px solid ${s.color}`,
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  fontSize: 38,
                  flexShrink: 0,
                }}
              >
                {s.icon}
              </div>
              <div style={{ flex: 1 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
                  <span style={{ fontFamily: FONT.heading, fontSize: 30, fontWeight: 900, color: BRAND.text }}>
                    {s.title}
                  </span>
                  <span
                    style={{
                      padding: "6px 16px",
                      borderRadius: 999,
                      background: `${s.color}25`,
                      color: s.color,
                      fontSize: 16,
                      fontWeight: 800,
                      fontFamily: FONT.heading,
                    }}
                  >
                    {s.tag}
                  </span>
                </div>
                <p style={{ fontFamily: FONT.body, fontSize: 20, color: BRAND.muted, lineHeight: 1.35 }}>
                  {s.desc}
                </p>
                {/* Social icons row on Step 3 */}
                {idx === 2 && (
                  <div style={{ display: "flex", gap: 12, alignItems: "center", marginTop: 14 }}>
                    <div style={{ width: 36, height: 36, borderRadius: "50%", background: "#1877F2", display: "flex", alignItems: "center", justifyContent: "center", color: "#fff", fontWeight: 800, fontSize: 16 }}>f</div>
                    <div style={{ width: 36, height: 36, borderRadius: 10, overflow: "hidden", display: "flex", alignItems: "center", justifyContent: "center" }}>
                      <svg width="36" height="36" viewBox="0 0 24 24" fill="none">
                        <defs>
                          <radialGradient id="igReelMiniS3" cx="20%" cy="115%" r="140%">
                            <stop offset="0%" stopColor="#FFDC80" />
                            <stop offset="10%" stopColor="#FCAF45" />
                            <stop offset="30%" stopColor="#F77737" />
                            <stop offset="50%" stopColor="#F56040" />
                            <stop offset="70%" stopColor="#FD1D1D" />
                            <stop offset="85%" stopColor="#E1306C" />
                            <stop offset="95%" stopColor="#C13584" />
                            <stop offset="100%" stopColor="#833AB4" />
                          </radialGradient>
                        </defs>
                        <rect width="24" height="24" rx="6" fill="url(#igReelMiniS3)" />
                        <rect x="4.5" y="4.5" width="15" height="15" rx="4.2" stroke="#FFFFFF" strokeWidth="1.8" fill="none" />
                        <circle cx="12" cy="12" r="3.6" stroke="#FFFFFF" strokeWidth="1.8" fill="none" />
                        <circle cx="16.5" cy="7.5" r="1.1" fill="#FFFFFF" />
                      </svg>
                    </div>
                    <div style={{ width: 36, height: 36, borderRadius: "50%", background: "#0A66C2", display: "flex", alignItems: "center", justifyContent: "center", color: "#fff", fontWeight: 800, fontSize: 14 }}>in</div>
                    <div style={{ width: 36, height: 36, borderRadius: "50%", background: "#000", border: "1px solid #333", display: "flex", alignItems: "center", justifyContent: "center", color: "#fff", fontWeight: 800, fontSize: 15 }}>𝕏</div>
                    <div style={{ width: 36, height: 36, borderRadius: "50%", background: "#010101", border: "1px solid #25F4EE", display: "flex", alignItems: "center", justifyContent: "center", color: "#25F4EE", fontWeight: 800, fontSize: 15 }}>♪</div>
                  </div>
                )}
              </div>
            </div>
          );
        })}
      </div>

      {/* Bottom Status */}
      <div style={{ zIndex: 2 }}>
        <span style={{ fontFamily: FONT.heading, fontSize: 24, fontWeight: 800, color: BRAND.accent }}>
          ● Live AI Engine · No Manual Work
        </span>
      </div>
    </AbsoluteFill>
  );
};

// ── Scene 4 (15-20s): Features (3 Spacious, Elegant Cards) ──────────
const REEL_FEATURES = [
  { icon: "✦", title: "AI Visual & Copy Creation", desc: "1K, 2K & 4K brand visuals, high-converting captions and viral hashtags", color: BRAND.primaryLight },
  { icon: "📅", title: "Smart Content Calendar", desc: "Visual scheduler auto-timed for peak audience engagement hours", color: "#10B981" },
  { icon: "👥", title: "One-Click Team Approvals", desc: "Collaborate with clients and get instant sign-offs with zero shared passwords", color: "#8B5CF6" },
];

const ReelScene4: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  return (
    <AbsoluteFill
      style={{
        background: BRAND.bg,
        display: "flex",
        flexDirection: "column",
        justifyContent: "space-between",
        alignItems: "center",
        padding: "200px 54px 230px 54px",
      }}
    >
      <VerticalBackdrop accentColor={BRAND.primary} />

      {/* Header */}
      <div style={{ zIndex: 2, textAlign: "center" }}>
        <div
          style={{
            display: "inline-block",
            padding: "12px 32px",
            borderRadius: 999,
            background: `${BRAND.primaryLight}25`,
            border: `2px solid ${BRAND.primaryLight}70`,
          }}
        >
          <span
            style={{
              fontFamily: FONT.heading,
              fontSize: 22,
              fontWeight: 800,
              color: BRAND.primaryLight,
              textTransform: "uppercase",
              letterSpacing: 4,
            }}
          >
            Powerful Capabilities
          </span>
        </div>
        <h2
          style={{
            fontFamily: FONT.heading,
            fontSize: 70,
            fontWeight: 900,
            color: BRAND.text,
            marginTop: 18,
            letterSpacing: "-2px",
          }}
        >
          Everything You Need
        </h2>
      </div>

      {/* 3 Spacious Feature Cards */}
      <div style={{ zIndex: 2, display: "flex", flexDirection: "column", gap: 32, width: "100%", maxWidth: 940 }}>
        {REEL_FEATURES.map((f, i) => {
          const delay = 8 + i * 16;
          const op = interpolate(frame, [delay, delay + 14], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
          const sc = spring({ frame: frame - delay, fps, from: 0.88, to: 1, durationInFrames: 20 });
          return (
            <div
              key={i}
              style={{
                padding: "36px 36px",
                borderRadius: 26,
                background: `${BRAND.surface}F8`,
                border: `2px solid ${f.color}50`,
                display: "flex",
                alignItems: "center",
                gap: 26,
                boxShadow: `0 20px 50px rgba(0,0,0,0.7), 0 0 35px ${f.color}25`,
                opacity: op,
                transform: `scale(${sc})`,
              }}
            >
              <div
                style={{
                  width: 80,
                  height: 80,
                  borderRadius: 22,
                  background: `${f.color}25`,
                  border: `2px solid ${f.color}`,
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  fontSize: 38,
                  color: f.color,
                  flexShrink: 0,
                }}
              >
                {f.icon}
              </div>
              <div style={{ flex: 1 }}>
                <span
                  style={{
                    fontFamily: FONT.heading,
                    fontSize: 30,
                    fontWeight: 900,
                    color: BRAND.text,
                    display: "block",
                  }}
                >
                  {f.title}
                </span>
                <p
                  style={{
                    fontFamily: FONT.body,
                    fontSize: 20,
                    color: BRAND.muted,
                    marginTop: 8,
                    lineHeight: 1.35,
                  }}
                >
                  {f.desc}
                </p>
              </div>
            </div>
          );
        })}
      </div>

      {/* Bottom Value Highlight */}
      <div style={{ zIndex: 2 }}>
        <span style={{ fontFamily: FONT.heading, fontSize: 24, color: BRAND.accent, fontWeight: 800 }}>
          Scale your brand without agency costs
        </span>
      </div>
    </AbsoluteFill>
  );
};

// ── Scene 5 (20-25s): 5 Platforms with OFFICIAL INSTAGRAM SVG ──────────
const ReelScene5: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  return (
    <AbsoluteFill
      style={{
        background: BRAND.bg,
        display: "flex",
        flexDirection: "column",
        justifyContent: "space-between",
        alignItems: "center",
        padding: "190px 54px 220px 54px",
      }}
    >
      <VerticalBackdrop accentColor={BRAND.accent} />

      {/* Header */}
      <div style={{ zIndex: 2, textAlign: "center" }}>
        <div
          style={{
            display: "inline-block",
            padding: "12px 32px",
            borderRadius: 999,
            background: `${BRAND.accent}25`,
            border: `2px solid ${BRAND.accent}70`,
          }}
        >
          <span
            style={{
              fontFamily: FONT.heading,
              fontSize: 22,
              fontWeight: 800,
              color: BRAND.accent,
              textTransform: "uppercase",
              letterSpacing: 4,
            }}
          >
            Direct API Publishing
          </span>
        </div>
        <h2
          style={{
            fontFamily: FONT.heading,
            fontSize: 70,
            fontWeight: 900,
            color: BRAND.text,
            marginTop: 16,
            letterSpacing: "-2px",
          }}
        >
          Publish Everywhere
        </h2>
      </div>

      {/* 5 Platforms Stack */}
      <div style={{ zIndex: 2, display: "flex", flexDirection: "column", gap: 18, width: "100%", maxWidth: 940 }}>
        {/* 1. Facebook */}
        <div style={{ padding: "20px 32px", borderRadius: 22, background: `${BRAND.surface}F8`, border: `2px solid #1877F270`, display: "flex", alignItems: "center", justifyContent: "space-between", boxShadow: "0 10px 30px rgba(24,119,242,0.25)" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 22 }}>
            <div style={{ width: 62, height: 62, borderRadius: 18, background: "#1877F2", display: "flex", alignItems: "center", justifyContent: "center" }}>
              <svg width="34" height="34" viewBox="0 0 24 24" fill="#FFFFFF">
                <path d="M15.1 13.2l.5-3.3h-3.1V7.8c0-.9.4-1.7 1.8-1.7H15.7V3.3s-1.3-.2-2.5-.2c-2.5 0-4.2 1.5-4.2 4.3v2.5H6.2v3.3H9v8.2a12.5 12.5 0 003.5 0v-8.2h2.6z" />
              </svg>
            </div>
            <div>
              <span style={{ fontFamily: FONT.heading, fontSize: 28, fontWeight: 900, color: BRAND.text, display: "block" }}>Facebook</span>
              <span style={{ fontFamily: FONT.body, fontSize: 17, color: BRAND.muted }}>Pages & Business Groups</span>
            </div>
          </div>
          <span style={{ padding: "8px 18px", borderRadius: 999, background: `${BRAND.success}25`, color: BRAND.success, fontSize: 16, fontWeight: 800 }}>● Connected</span>
        </div>

        {/* 2. Official Instagram Icon */}
        <div style={{ padding: "20px 32px", borderRadius: 22, background: `${BRAND.surface}F8`, border: `2px solid #E1306C70`, display: "flex", alignItems: "center", justifyContent: "space-between", boxShadow: "0 10px 30px rgba(225,48,108,0.3)" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 22 }}>
            <div style={{ width: 62, height: 62, borderRadius: 18, overflow: "hidden", display: "flex", alignItems: "center", justifyContent: "center" }}>
              <svg width="62" height="62" viewBox="0 0 24 24" fill="none">
                <defs>
                  <radialGradient id="igReelGradMain" cx="20%" cy="115%" r="140%">
                    <stop offset="0%" stopColor="#FFDC80" />
                    <stop offset="10%" stopColor="#FCAF45" />
                    <stop offset="30%" stopColor="#F77737" />
                    <stop offset="50%" stopColor="#F56040" />
                    <stop offset="70%" stopColor="#FD1D1D" />
                    <stop offset="85%" stopColor="#E1306C" />
                    <stop offset="95%" stopColor="#C13584" />
                    <stop offset="100%" stopColor="#833AB4" />
                  </radialGradient>
                </defs>
                <rect width="24" height="24" rx="6" fill="url(#igReelGradMain)" />
                <rect x="4.5" y="4.5" width="15" height="15" rx="4.2" stroke="#FFFFFF" strokeWidth="1.8" fill="none" />
                <circle cx="12" cy="12" r="3.6" stroke="#FFFFFF" strokeWidth="1.8" fill="none" />
                <circle cx="16.5" cy="7.5" r="1.1" fill="#FFFFFF" />
              </svg>
            </div>
            <div>
              <span style={{ fontFamily: FONT.heading, fontSize: 28, fontWeight: 900, color: BRAND.text, display: "block" }}>Instagram</span>
              <span style={{ fontFamily: FONT.body, fontSize: 17, color: BRAND.muted }}>Reels, Feed & Stories</span>
            </div>
          </div>
          <span style={{ padding: "8px 18px", borderRadius: 999, background: `${BRAND.success}25`, color: BRAND.success, fontSize: 16, fontWeight: 800 }}>● Connected</span>
        </div>

        {/* 3. LinkedIn */}
        <div style={{ padding: "20px 32px", borderRadius: 22, background: `${BRAND.surface}F8`, border: `2px solid #0A66C270`, display: "flex", alignItems: "center", justifyContent: "space-between", boxShadow: "0 10px 30px rgba(10,102,194,0.25)" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 22 }}>
            <div style={{ width: 62, height: 62, borderRadius: 18, background: "#0A66C2", display: "flex", alignItems: "center", justifyContent: "center" }}>
              <svg width="34" height="34" viewBox="0 0 24 24" fill="#FFFFFF">
                <path d="M19 3a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h14m-.5 15.5v-5.3a3.26 3.26 0 0 0-3.26-3.26c-.85 0-1.84.52-2.28 1.3v-1.11h-2.79v8.37h2.79v-4.93c0-.77.62-1.4 1.39-1.4a1.4 1.4 0 0 1 1.4 1.4v4.93h2.75M6.88 8.56a1.68 1.68 0 0 0 1.68-1.68c0-.93-.75-1.69-1.68-1.69a1.69 1.69 0 0 0-1.69 1.69c0 .93.76 1.68 1.69 1.68m1.39 9.94v-8.37H5.5v8.37h2.77z" />
              </svg>
            </div>
            <div>
              <span style={{ fontFamily: FONT.heading, fontSize: 28, fontWeight: 900, color: BRAND.text, display: "block" }}>LinkedIn</span>
              <span style={{ fontFamily: FONT.body, fontSize: 17, color: BRAND.muted }}>Personal & Company Page</span>
            </div>
          </div>
          <span style={{ padding: "8px 18px", borderRadius: 999, background: `${BRAND.success}25`, color: BRAND.success, fontSize: 16, fontWeight: 800 }}>● Connected</span>
        </div>

        {/* 4. X (Twitter) */}
        <div style={{ padding: "20px 32px", borderRadius: 22, background: `${BRAND.surface}F8`, border: `2px solid #FFFFFF40`, display: "flex", alignItems: "center", justifyContent: "space-between", boxShadow: "0 10px 30px rgba(0,0,0,0.5)" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 22 }}>
            <div style={{ width: 62, height: 62, borderRadius: 18, background: "#000000", border: "1.5px solid #333333", display: "flex", alignItems: "center", justifyContent: "center" }}>
              <svg width="30" height="30" viewBox="0 0 24 24" fill="#FFFFFF">
                <path d="M18.244 2.25h3.308l-7.227 8.26 8.502 11.24H16.17l-5.214-6.817L4.99 21.75H1.68l7.73-8.835L1.254 2.25H8.08l4.713 6.231zm-1.161 17.52h1.833L7.084 4.126H5.117z" />
              </svg>
            </div>
            <div>
              <span style={{ fontFamily: FONT.heading, fontSize: 28, fontWeight: 900, color: BRAND.text, display: "block" }}>X / Twitter</span>
              <span style={{ fontFamily: FONT.body, fontSize: 17, color: BRAND.muted }}>Threads & Viral Posts</span>
            </div>
          </div>
          <span style={{ padding: "8px 18px", borderRadius: 999, background: `${BRAND.success}25`, color: BRAND.success, fontSize: 16, fontWeight: 800 }}>● Connected</span>
        </div>

        {/* 5. TikTok */}
        <div style={{ padding: "20px 32px", borderRadius: 22, background: `${BRAND.surface}F8`, border: `2px solid #25F4EE70`, display: "flex", alignItems: "center", justifyContent: "space-between", boxShadow: "0 10px 30px rgba(37,244,238,0.25)" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 22 }}>
            <div style={{ width: 62, height: 62, borderRadius: 18, background: "#010101", border: "1.5px solid #25F4EE", display: "flex", alignItems: "center", justifyContent: "center" }}>
              <svg width="34" height="34" viewBox="0 0 24 24" fill="#FFFFFF">
                <path d="M19.59 6.69a4.83 4.83 0 0 1-3.77-4.25V2h-3.45v13.67a2.89 2.89 0 0 1-5.2 1.74 2.89 2.89 0 0 1 2.31-4.64 2.93 2.93 0 0 1 .88.13V9.4a6.84 6.84 0 0 0-1-.05A6.33 6.33 0 0 0 3 15.67a6.34 6.34 0 0 0 6.34 6.33 6.34 6.34 0 0 0 6.33-6.33V9.22a8.16 8.16 0 0 0 4.92 1.63V7.4a4.85 4.85 0 0 1-1-.71z" />
              </svg>
            </div>
            <div>
              <span style={{ fontFamily: FONT.heading, fontSize: 28, fontWeight: 900, color: BRAND.text, display: "block" }}>TikTok</span>
              <span style={{ fontFamily: FONT.body, fontSize: 17, color: BRAND.muted }}>Viral Video Stories</span>
            </div>
          </div>
          <span style={{ padding: "8px 18px", borderRadius: 999, background: `${BRAND.success}25`, color: BRAND.success, fontSize: 16, fontWeight: 800 }}>● Connected</span>
        </div>
      </div>

      {/* Bottom Summary */}
      <div style={{ zIndex: 2 }}>
        <span style={{ fontFamily: FONT.heading, fontSize: 24, fontWeight: 800, color: BRAND.text }}>
          1 Click = 5 Live Channels
        </span>
      </div>
    </AbsoluteFill>
  );
};

// ── Scene 6 (25-30s): CTA Outro (Spacious, Clean, High Production) ──────────
const ReelScene6: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const hScale = spring({ frame, fps, from: 0.85, to: 1, durationInFrames: 25, config: { damping: 11 } });
  const shimmerX = interpolate(frame % 50, [0, 50], [-150, 700], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });

  return (
    <AbsoluteFill
      style={{
        background: BRAND.bg,
        display: "flex",
        flexDirection: "column",
        justifyContent: "space-between",
        alignItems: "center",
        padding: "190px 54px 220px 54px",
      }}
    >
      <VerticalBackdrop accentColor={BRAND.primary} />

      {/* Top: Brand Logo & Name */}
      <div style={{ zIndex: 2, display: "flex", flexDirection: "column", alignItems: "center", gap: 18 }}>
        <div style={{ width: 160, height: 160, filter: `drop-shadow(0 0 55px ${BRAND.primary}B0) drop-shadow(0 0 25px ${BRAND.accent}80)` }}>
          <Img src={LOGO_SVG} style={{ width: "100%", height: "100%" }} />
        </div>
        <div style={{ display: "flex", alignItems: "baseline", gap: 2 }}>
          <span style={{ fontFamily: FONT.heading, fontSize: 62, fontWeight: 900, color: BRAND.text }}>Brand</span>
          <span style={{ fontFamily: FONT.heading, fontSize: 62, fontWeight: 900, color: BRAND.accent }}>flux</span>
        </div>
      </div>

      {/* Center: Punchy Headline */}
      <h1
        style={{
          zIndex: 2,
          fontFamily: FONT.heading,
          fontSize: 74,
          fontWeight: 900,
          color: BRAND.text,
          letterSpacing: "-3px",
          lineHeight: 1.2,
          textAlign: "center",
          transform: `scale(${hScale})`,
        }}
      >
        Automate Your<br />
        <span
          style={{
            background: `linear-gradient(90deg, ${BRAND.primaryLight}, ${BRAND.accent})`,
            WebkitBackgroundClip: "text",
            WebkitTextFillColor: "transparent",
          }}
        >
          Brand Growth
        </span>
        <br />
        Today
      </h1>

      {/* Bottom: Button and URL Pill with generous spacing */}
      <div style={{ zIndex: 2, display: "flex", flexDirection: "column", alignItems: "center", gap: 24, width: "100%", maxWidth: 900 }}>
        {/* Shimmer Button */}
        <div
          style={{
            position: "relative",
            width: "100%",
            maxWidth: 720,
            padding: "26px 40px",
            borderRadius: 24,
            background: `linear-gradient(135deg, ${BRAND.primary}, ${BRAND.primaryLight})`,
            overflow: "hidden",
            boxShadow: `0 0 55px ${BRAND.primary}80, 0 20px 50px rgba(0,0,0,0.8)`,
            display: "flex",
            justifyContent: "center",
            alignItems: "center",
          }}
        >
          <div
            style={{
              position: "absolute",
              top: 0,
              left: shimmerX,
              width: 160,
              height: "100%",
              background: "linear-gradient(90deg, transparent, rgba(255,255,255,0.4), transparent)",
              transform: "skewX(-20deg)",
            }}
          />
          <span
            style={{
              fontFamily: FONT.heading,
              fontSize: 34,
              fontWeight: 900,
              color: "#fff",
              position: "relative",
              zIndex: 1,
              letterSpacing: "1px",
            }}
          >
            Get Started Today →
          </span>
        </div>

        {/* Website URL Landing Card */}
        <div
          style={{
            width: "100%",
            maxWidth: 720,
            padding: "20px 34px",
            borderRadius: 22,
            background: `${BRAND.surface}F8`,
            border: `2px solid ${BRAND.accent}`,
            boxShadow: `0 0 45px ${BRAND.accent}30`,
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            gap: 16,
          }}
        >
          <span style={{ fontSize: 32 }}>🌐</span>
          <span
            style={{
              fontFamily: FONT.heading,
              fontSize: 32,
              fontWeight: 900,
              color: BRAND.accent,
              letterSpacing: "1.5px",
            }}
          >
            brandflux.tntinnov.com
          </span>
        </div>
      </div>
    </AbsoluteFill>
  );
};

// ── Master Vertical Composition (9:16) ──────────
const SCENE_DURATION = 150;
const FADE = 15;

const REEL_SCENES = [
  { from: 0, Component: ReelScene1 },
  { from: 150, Component: ReelScene2 },
  { from: 300, Component: ReelScene3 },
  { from: 450, Component: ReelScene4 },
  { from: 600, Component: ReelScene5 },
  { from: 750, Component: ReelScene6 },
];

export const BrandFluxReel: React.FC = () => {
  const frame = useCurrentFrame();

  // Subtle studio acoustic tech background track level under the voice
  const musicVolume = interpolate(
    frame,
    [0, 45, 830, 900],
    [0, 0.16, 0.16, 0],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
  );

  return (
    <AbsoluteFill style={{ background: BRAND.bg }}>
      <Audio src={staticFile("bg-music.wav")} volume={musicVolume} />
      <Sequence from={12}>
        <Audio src={staticFile("voiceover-full.mp3")} volume={1.0} />
      </Sequence>

      {REEL_SCENES.map(({ from, Component }, i) => {
        const fadeIn = i === 0 ? 1 : interpolate(frame, [from, from + FADE], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
        const fadeOut = i === REEL_SCENES.length - 1 ? 1 : interpolate(frame, [from + SCENE_DURATION - FADE, from + SCENE_DURATION], [1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });

        return (
          <Sequence key={i} from={from} durationInFrames={SCENE_DURATION}>
            <AbsoluteFill style={{ opacity: fadeIn * fadeOut }}>
              <Component />
            </AbsoluteFill>
          </Sequence>
        );
      })}
    </AbsoluteFill>
  );
};
