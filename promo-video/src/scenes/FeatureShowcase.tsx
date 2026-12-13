import React from "react";
import {
  AbsoluteFill,
  interpolate,
  useCurrentFrame,
  spring,
  useVideoConfig,
} from "remotion";
import { BRAND, FONT } from "../theme";

// ── Scene 4 : Feature Showcase  (450 → 599 = 5 s) ──────────────
// Glassmorphic feature cards with animated counters and glow rings.

const FEATURES = [
  {
    title: "AI Content Generation",
    desc: "2 branded variants per session\nImage + Caption + Hashtags",
    stat: "1K · 2K · 4K",
    icon: "✦",
    gradient: `linear-gradient(135deg, ${BRAND.primary}, ${BRAND.primaryLight})`,
    glowColor: BRAND.primary,
  },
  {
    title: "Smart Scheduling",
    desc: "Drag-and-drop calendar\nOptimal time slot suggestions",
    stat: "5 Platforms",
    icon: "◈",
    gradient: `linear-gradient(135deg, #10B981, #34D399)`,
    glowColor: "#10B981",
  },
  {
    title: "Team Approvals",
    desc: "Invite reviewers, approve content\nOne-click approval workflow",
    stat: "Up to 10 Approvers",
    icon: "◉",
    gradient: `linear-gradient(135deg, #8B5CF6, #A78BFA)`,
    glowColor: "#8B5CF6",
  },
  {
    title: "Brand Intelligence",
    desc: "Scan your website → auto-extract\nColours, fonts & brand voice",
    stat: "Auto-Extract",
    icon: "⚡",
    gradient: `linear-gradient(135deg, ${BRAND.accent}, #A3E635)`,
    glowColor: BRAND.accent,
  },
];

export const FeatureShowcase: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  return (
    <AbsoluteFill style={{ background: BRAND.bg }}>
      {/* Animated mesh gradient bg */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          background: `
            radial-gradient(ellipse at 20% 30%, ${BRAND.primary}0C 0%, transparent 50%),
            radial-gradient(ellipse at 80% 70%, ${BRAND.accent}08 0%, transparent 50%)
          `,
        }}
      />

      {/* Dot matrix */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          backgroundImage: `radial-gradient(${BRAND.primaryLight}08 1.5px, transparent 1.5px)`,
          backgroundSize: "24px 24px",
        }}
      />

      {/* Section title */}
      {(() => {
        const tOp = interpolate(frame, [0, 15], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
        const tY = spring({ frame, fps, from: -30, to: 0, durationInFrames: 20 });
        return (
          <div
            style={{
              position: "absolute",
              top: 65,
              left: "50%",
              transform: `translateX(-50%) translateY(${tY}px)`,
              opacity: tOp,
              display: "flex",
              flexDirection: "column",
              alignItems: "center",
              gap: 8,
            }}
          >
            <span
              style={{
                fontFamily: FONT.heading,
                fontSize: 20,
                fontWeight: 600,
                color: BRAND.accent,
                textTransform: "uppercase",
                letterSpacing: 6,
              }}
            >
              Features
            </span>
            <span
              style={{
                fontFamily: FONT.heading,
                fontSize: 48,
                fontWeight: 800,
                color: BRAND.text,
                letterSpacing: "-1px",
              }}
            >
              Everything You Need
            </span>
          </div>
        );
      })()}

      {/* 2×2 card grid */}
      <div
        style={{
          position: "absolute",
          left: "50%",
          top: "53%",
          transform: "translate(-50%, -46%)",
          display: "grid",
          gridTemplateColumns: "1fr 1fr",
          gap: 28,
          width: 1300,
        }}
      >
        {FEATURES.map((f, i) => {
          const delay = 12 + i * 16;
          const cOp = interpolate(frame, [delay, delay + 14], [0, 1], {
            extrapolateLeft: "clamp",
            extrapolateRight: "clamp",
          });
          const cScale = spring({
            frame: frame - delay,
            fps,
            from: 0.85,
            to: 1,
            durationInFrames: 20,
            config: { damping: 12 },
          });

          // Rotating glow ring
          const ringAngle = frame * 1.5 + i * 90;

          return (
            <div
              key={i}
              style={{
                position: "relative",
                padding: 32,
                borderRadius: 24,
                background: `${BRAND.surface}E0`,
                border: `1.5px solid ${f.glowColor}25`,
                opacity: cOp,
                transform: `scale(${cScale})`,
                display: "flex",
                flexDirection: "column",
                gap: 14,
                backdropFilter: "blur(20px)",
                overflow: "hidden",
              }}
            >
              {/* Animated corner glow */}
              <div
                style={{
                  position: "absolute",
                  top: -40,
                  right: -40,
                  width: 120,
                  height: 120,
                  borderRadius: "50%",
                  background: `radial-gradient(circle, ${f.glowColor}20 0%, transparent 70%)`,
                  transform: `rotate(${ringAngle}deg)`,
                }}
              />

              {/* Top row: icon + stat */}
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                {/* Gradient icon badge */}
                <div
                  style={{
                    width: 56,
                    height: 56,
                    borderRadius: 16,
                    background: f.gradient,
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                    boxShadow: `0 0 25px ${f.glowColor}30`,
                  }}
                >
                  <span
                    style={{
                      fontSize: 26,
                      color: i === 3 ? BRAND.bg : "#fff",
                      fontWeight: 800,
                    }}
                  >
                    {f.icon}
                  </span>
                </div>

                {/* Stat pill */}
                <div
                  style={{
                    padding: "6px 16px",
                    borderRadius: 999,
                    background: `${f.glowColor}12`,
                    border: `1px solid ${f.glowColor}30`,
                  }}
                >
                  <span
                    style={{
                      fontFamily: FONT.body,
                      fontSize: 13,
                      fontWeight: 700,
                      color: f.glowColor === BRAND.accent ? BRAND.accent : f.glowColor,
                      letterSpacing: 1,
                    }}
                  >
                    {f.stat}
                  </span>
                </div>
              </div>

              <span
                style={{
                  fontFamily: FONT.heading,
                  fontSize: 26,
                  fontWeight: 800,
                  color: BRAND.text,
                }}
              >
                {f.title}
              </span>
              <span
                style={{
                  fontFamily: FONT.body,
                  fontSize: 17,
                  fontWeight: 500,
                  color: BRAND.muted,
                  lineHeight: 1.6,
                  whiteSpace: "pre-line",
                }}
              >
                {f.desc}
              </span>
            </div>
          );
        })}
      </div>
    </AbsoluteFill>
  );
};
