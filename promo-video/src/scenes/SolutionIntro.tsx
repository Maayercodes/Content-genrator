import React from "react";
import {
  AbsoluteFill,
  interpolate,
  useCurrentFrame,
  spring,
  useVideoConfig,
} from "remotion";
import { BRAND, FONT } from "../theme";

// Real BrandFlux UI Workflow steps
const WORKFLOW_STEPS = [
  { step: "01", icon: "🌐", title: "Website Scan", desc: "Auto-extracts voice & colors" },
  { step: "02", icon: "✨", title: "AI Generation", desc: "1K, 2K & 4K visuals + captions" },
  { step: "03", icon: "🛡️", title: "Team Approval", desc: "Reviewer & creator sign-off" },
  { step: "04", icon: "📅", title: "Multi-Publish", desc: "Sync to 5 social channels" },
];

export const SolutionIntro: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  // Floating background studio glow
  const glowX = 960 + Math.sin(frame * 0.03) * 60;
  const glowY = 480 + Math.cos(frame * 0.02) * 40;

  // Header animation
  const hScale = spring({ frame, fps, from: 0.8, to: 1, durationInFrames: 25, config: { damping: 10 } });
  const hOp = interpolate(frame, [0, 18], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const subOp = interpolate(frame, [15, 30], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });

  // Floating UI App Window animation
  const winY = spring({ frame: frame - 20, fps, from: 80, to: 0, durationInFrames: 25, config: { damping: 12 } });
  const winOp = interpolate(frame, [20, 35], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });

  return (
    <AbsoluteFill style={{ background: BRAND.bg }}>
      {/* Studio Lighting Gradients */}
      <div
        style={{
          position: "absolute",
          left: glowX,
          top: glowY,
          width: 1200,
          height: 600,
          marginLeft: -600,
          marginTop: -300,
          borderRadius: "50%",
          background: `radial-gradient(ellipse at center, ${BRAND.primary}35 0%, ${BRAND.primary}0D 40%, transparent 70%)`,
          filter: "blur(60px)",
        }}
      />
      <div
        style={{
          position: "absolute",
          left: "20%",
          top: "60%",
          width: 600,
          height: 500,
          borderRadius: "50%",
          background: `radial-gradient(circle, ${BRAND.accent}15 0%, transparent 70%)`,
          filter: "blur(80px)",
        }}
      />

      {/* Grid Pattern */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          backgroundImage: `linear-gradient(${BRAND.border} 1px, transparent 1px), linear-gradient(90deg, ${BRAND.border} 1px, transparent 1px)`,
          backgroundSize: "70px 70px",
          opacity: 0.35,
        }}
      />

      {/* Header Section */}
      <div
        style={{
          position: "absolute",
          top: 45,
          left: "50%",
          transform: "translateX(-50%)",
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          gap: 8,
          zIndex: 10,
        }}
      >
        <div
          style={{
            padding: "5px 16px",
            borderRadius: 999,
            background: `${BRAND.primary}20`,
            border: `1.5px solid ${BRAND.primaryLight}40`,
            opacity: subOp,
          }}
        >
          <span
            style={{
              fontFamily: FONT.heading,
              fontSize: 13,
              fontWeight: 800,
              color: BRAND.primaryLight,
              letterSpacing: 2,
              textTransform: "uppercase",
            }}
          >
            How Brandflux Works
          </span>
        </div>

        <span
          style={{
            fontFamily: FONT.heading,
            fontSize: 48,
            fontWeight: 800,
            color: BRAND.text,
            transform: `scale(${hScale})`,
            opacity: hOp,
            letterSpacing: "-1.5px",
            textAlign: "center",
            lineHeight: 1.1,
          }}
        >
          From URL to Live Content in{" "}
          <span
            style={{
              background: `linear-gradient(90deg, ${BRAND.primaryLight}, ${BRAND.accent})`,
              WebkitBackgroundClip: "text",
              WebkitTextFillColor: "transparent",
            }}
          >
            Seconds
          </span>
        </span>
      </div>

      {/* BrandFlux UI Application Mockup Window */}
      <div
        style={{
          position: "absolute",
          left: "50%",
          top: 255,
          transform: `translateX(-50%) translateY(${winY}px)`,
          width: 1400,
          height: 740,
          borderRadius: 24,
          background: `${BRAND.surface}F2`,
          border: `1.5px solid ${BRAND.border}`,
          boxShadow: `0 30px 80px rgba(0,0,0,0.7), 0 0 60px ${BRAND.primary}25`,
          opacity: winOp,
          backdropFilter: "blur(24px)",
          overflow: "hidden",
          display: "flex",
          flexDirection: "column",
        }}
      >
        {/* Mock Window Top Bar */}
        <div
          style={{
            height: 52,
            background: BRAND.surfaceAlt,
            borderBottom: `1px solid ${BRAND.border}`,
            display: "flex",
            alignItems: "center",
            padding: "0 24px",
            justifyContent: "space-between",
          }}
        >
          {/* Window dots */}
          <div style={{ display: "flex", gap: 8 }}>
            <div style={{ width: 12, height: 12, borderRadius: "50%", background: "#FF5F56" }} />
            <div style={{ width: 12, height: 12, borderRadius: "50%", background: "#FFBD2E" }} />
            <div style={{ width: 12, height: 12, borderRadius: "50%", background: "#27C93F" }} />
          </div>

          {/* Active URL bar */}
          <div
            style={{
              padding: "6px 24px",
              borderRadius: 8,
              background: `${BRAND.bg}CC`,
              border: `1px solid ${BRAND.border}`,
              display: "flex",
              alignItems: "center",
              gap: 10,
              width: 480,
              justifyContent: "center",
            }}
          >
            <span style={{ fontSize: 13, color: BRAND.accent }}>🔒</span>
            <span
              style={{
                fontFamily: FONT.body,
                fontSize: 14,
                fontWeight: 600,
                color: BRAND.muted,
              }}
            >
              brandflux.tntinnov.com/dashboard
            </span>
          </div>

          {/* User status */}
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <div style={{ width: 8, height: 8, borderRadius: "50%", background: BRAND.accent }} />
            <span style={{ fontFamily: FONT.body, fontSize: 13, fontWeight: 700, color: BRAND.text }}>
              AI Engine: Ready
            </span>
          </div>
        </div>

        {/* Mock Dashboard Body: 4 Step Cards */}
        <div
          style={{
            flex: 1,
            padding: 36,
            display: "grid",
            gridTemplateColumns: "repeat(4, 1fr)",
            gap: 24,
            alignItems: "center",
          }}
        >
          {WORKFLOW_STEPS.map((s, i) => {
            const cardDelay = 35 + i * 14;
            const cOp = interpolate(frame, [cardDelay, cardDelay + 14], [0, 1], {
              extrapolateLeft: "clamp",
              extrapolateRight: "clamp",
            });
            const cY = spring({
              frame: frame - cardDelay,
              fps,
              from: 40,
              to: 0,
              durationInFrames: 20,
              config: { damping: 12 },
            });
            const isActive = i <= Math.floor((frame - 35) / 25);

            return (
              <div
                key={i}
                style={{
                  height: 520,
                  borderRadius: 20,
                  background: isActive ? `${BRAND.surfaceAlt}` : `${BRAND.surface}AA`,
                  border: `1.5px solid ${isActive ? BRAND.primaryLight : BRAND.border}`,
                  padding: 28,
                  display: "flex",
                  flexDirection: "column",
                  justifyContent: "space-between",
                  boxShadow: isActive ? `0 0 35px ${BRAND.primary}25` : undefined,
                  opacity: cOp,
                  transform: `translateY(${cY}px)`,
                  transition: "all 0.3s ease",
                }}
              >
                {/* Step indicator */}
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <span
                    style={{
                      fontFamily: FONT.heading,
                      fontSize: 14,
                      fontWeight: 800,
                      color: isActive ? BRAND.accent : BRAND.muted,
                      letterSpacing: 2,
                    }}
                  >
                    STEP {s.step}
                  </span>
                  <div
                    style={{
                      width: 44,
                      height: 44,
                      borderRadius: 12,
                      background: isActive ? `${BRAND.primary}30` : `${BRAND.surface}`,
                      border: `1px solid ${isActive ? BRAND.primaryLight : BRAND.border}`,
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "center",
                      fontSize: 22,
                    }}
                  >
                    {s.icon}
                  </div>
                </div>

                {/* Visual Wireframe Preview inside each step */}
                <div
                  style={{
                    height: 240,
                    borderRadius: 14,
                    background: BRAND.bg,
                    border: `1px solid ${BRAND.border}`,
                    padding: 16,
                    display: "flex",
                    flexDirection: "column",
                    justifyContent: "center",
                    gap: 12,
                  }}
                >
                  {i === 0 && (
                    <>
                      <div style={{ height: 32, borderRadius: 8, background: BRAND.surfaceAlt, display: "flex", alignItems: "center", padding: "0 12px" }}>
                        <span style={{ fontSize: 11, color: BRAND.accent, fontFamily: FONT.body }}>https://yourcompany.com</span>
                      </div>
                      <div style={{ height: 18, width: "70%", borderRadius: 4, background: `${BRAND.primaryLight}30` }} />
                      <div style={{ display: "flex", gap: 8 }}>
                        <div style={{ width: 28, height: 28, borderRadius: 6, background: BRAND.primary }} />
                        <div style={{ width: 28, height: 28, borderRadius: 6, background: BRAND.accent }} />
                        <div style={{ width: 28, height: 28, borderRadius: 6, background: "#0D0F16", border: `1px solid ${BRAND.border}` }} />
                      </div>
                    </>
                  )}
                  {i === 1 && (
                    <>
                      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                        <div style={{ height: 100, borderRadius: 8, background: `${BRAND.primary}40`, border: `1px solid ${BRAND.primaryLight}60` }} />
                        <div style={{ height: 100, borderRadius: 8, background: `${BRAND.accent}20`, border: `1px solid ${BRAND.accent}40` }} />
                      </div>
                      <div style={{ height: 14, width: "90%", borderRadius: 4, background: `${BRAND.muted}30` }} />
                      <div style={{ height: 14, width: "60%", borderRadius: 4, background: `${BRAND.muted}20` }} />
                    </>
                  )}
                  {i === 2 && (
                    <>
                      <div style={{ display: "flex", alignItems: "center", gap: 10, padding: 8, borderRadius: 8, background: BRAND.surfaceAlt }}>
                        <div style={{ width: 24, height: 24, borderRadius: "50%", background: BRAND.accent, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 12, color: "#000", fontWeight: 800 }}>✓</div>
                        <span style={{ fontSize: 12, color: BRAND.text, fontWeight: 700, fontFamily: FONT.body }}>Approved by Client</span>
                      </div>
                      <div style={{ height: 12, width: "80%", borderRadius: 4, background: `${BRAND.muted}25` }} />
                      <div style={{ height: 32, borderRadius: 8, background: `${BRAND.primaryLight}25`, border: `1px solid ${BRAND.primaryLight}`, display: "flex", alignItems: "center", justifyContent: "center" }}>
                        <span style={{ fontSize: 12, color: BRAND.primaryLight, fontWeight: 800, fontFamily: FONT.heading }}>One-Click Signoff</span>
                      </div>
                    </>
                  )}
                  {i === 3 && (
                    <>
                      <div style={{ display: "flex", gap: 8, justifyContent: "center", alignItems: "center" }}>
                        {/* Facebook */}
                        <div style={{ width: 30, height: 30, borderRadius: "50%", background: "#1877F2", display: "flex", alignItems: "center", justifyContent: "center", color: "#fff", fontWeight: 800, fontSize: 14 }}>
                          f
                        </div>
                        {/* Instagram Official SVG */}
                        <div style={{ width: 30, height: 30, borderRadius: 8, overflow: "hidden", display: "flex", alignItems: "center", justifyContent: "center" }}>
                          <svg width="30" height="30" viewBox="0 0 24 24" fill="none">
                            <defs>
                              <radialGradient id="igStepGrad" cx="20%" cy="115%" r="140%">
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
                            <rect width="24" height="24" rx="6" fill="url(#igStepGrad)" />
                            <rect x="4.5" y="4.5" width="15" height="15" rx="4.2" stroke="#FFFFFF" strokeWidth="1.8" fill="none" />
                            <circle cx="12" cy="12" r="3.6" stroke="#FFFFFF" strokeWidth="1.8" fill="none" />
                            <circle cx="16.5" cy="7.5" r="1.1" fill="#FFFFFF" />
                          </svg>
                        </div>
                        {/* LinkedIn */}
                        <div style={{ width: 30, height: 30, borderRadius: "50%", background: "#0A66C2", display: "flex", alignItems: "center", justifyContent: "center", color: "#fff", fontWeight: 800, fontSize: 12 }}>
                          in
                        </div>
                        {/* X */}
                        <div style={{ width: 30, height: 30, borderRadius: "50%", background: "#000", border: "1px solid #333", display: "flex", alignItems: "center", justifyContent: "center", color: "#fff", fontWeight: 800, fontSize: 13 }}>
                          𝕏
                        </div>
                        {/* TikTok */}
                        <div style={{ width: 30, height: 30, borderRadius: "50%", background: "#010101", border: "1px solid #25F4EE", display: "flex", alignItems: "center", justifyContent: "center", color: "#25F4EE", fontWeight: 800, fontSize: 13 }}>
                          ♪
                        </div>
                      </div>
                      <div style={{ height: 34, borderRadius: 8, background: `linear-gradient(90deg, ${BRAND.primary}, ${BRAND.primaryLight})`, display: "flex", alignItems: "center", justifyContent: "center" }}>
                        <span style={{ fontSize: 12, color: "#fff", fontWeight: 800, fontFamily: FONT.heading }}>Published to All</span>
                      </div>
                    </>
                  )}
                </div>

                {/* Titles */}
                <div>
                  <span
                    style={{
                      fontFamily: FONT.heading,
                      fontSize: 22,
                      fontWeight: 800,
                      color: BRAND.text,
                      display: "block",
                      marginBottom: 6,
                    }}
                  >
                    {s.title}
                  </span>
                  <span
                    style={{
                      fontFamily: FONT.body,
                      fontSize: 14,
                      fontWeight: 500,
                      color: BRAND.muted,
                      lineHeight: 1.4,
                      display: "block",
                    }}
                  >
                    {s.desc}
                  </span>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </AbsoluteFill>
  );
};
