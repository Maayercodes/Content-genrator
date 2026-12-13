import React from "react";
import {
  AbsoluteFill,
  interpolate,
  useCurrentFrame,
  spring,
  useVideoConfig,
  Img,
  staticFile,
} from "remotion";
import { BRAND, FONT } from "../theme";

// ── Scene 1 : Logo Reveal  (frames 0 → 149 = 5 s) ──────────────
// Dark void → expanding grid lines → radial glow → real SVG logo
// scales up with cinematic light rays → "Brandflux" typewriter →
// tagline slides up with accent underline.

// Inline the real BrandFlux SVG logo as a data URI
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

export const LogoReveal: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  // --- background grid reveal ---
  const gridOp = interpolate(frame, [0, 20, 100, 140], [0, 0.15, 0.15, 0.03], {
    extrapolateRight: "clamp",
  });

  // --- animated scanning lines ---
  const scanY = interpolate(frame, [0, 80], [0, 1080], { extrapolateRight: "clamp" });
  const scanOp = interpolate(frame, [0, 10, 70, 80], [0, 0.4, 0.4, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  // --- glow disc (bigger, more dramatic) ---
  const glowScale = spring({ frame, fps, from: 0, to: 1, durationInFrames: 50 });
  const glowOpacity = interpolate(frame, [0, 25, 90, 130], [0, 0.7, 0.5, 0.1], {
    extrapolateRight: "clamp",
  });

  // --- second accent glow ---
  const glow2Scale = spring({ frame: frame - 15, fps, from: 0, to: 1, durationInFrames: 40 });
  const glow2Op = interpolate(frame, [15, 35, 90, 130], [0, 0.3, 0.2, 0], {
    extrapolateRight: "clamp",
  });

  // --- real logo SVG ---
  const logoScale = spring({ frame: frame - 8, fps, from: 0.1, to: 1, durationInFrames: 35, config: { damping: 12 } });
  const logoOp = interpolate(frame, [8, 25], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const logoRotate = spring({ frame: frame - 8, fps, from: -15, to: 0, durationInFrames: 30 });

  // --- wordmark ---
  const wordDelay = 40;
  const fullWord = "Brandflux";
  const charsVisible = Math.min(
    fullWord.length,
    Math.max(0, Math.floor((frame - wordDelay) / 2.5))
  );
  const wordOp = interpolate(frame, [wordDelay, wordDelay + 10], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  // --- tagline ---
  const tagY = spring({ frame: frame - 75, fps, from: 30, to: 0, durationInFrames: 25 });
  const tagOp = interpolate(frame, [75, 95], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });

  // --- accent underline wipe ---
  const underW = spring({ frame: frame - 85, fps, from: 0, to: 100, durationInFrames: 25 });

  // --- orbital particles ---
  const particles = Array.from({ length: 50 }, (_, i) => {
    const angle = (i / 50) * Math.PI * 2;
    const baseRadius = 160 + (i % 5) * 60;
    const speed = 0.2 + (i % 7) * 0.08;
    const radius = baseRadius * glowScale;
    const x = 960 + Math.cos(angle + frame * speed * 0.015) * radius;
    const y = 540 + Math.sin(angle + frame * speed * 0.015) * radius * 0.7;
    const size = 1.5 + (i % 4);
    const pOp = interpolate(frame, [3 + i * 0.5, 15 + i * 0.5], [0, 0.6], {
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
    }) * interpolate(frame, [120, 149], [1, 0], {
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
    });
    const color = i % 4 === 0 ? BRAND.accent : i % 4 === 1 ? BRAND.primaryLight : i % 4 === 2 ? "#fff" : BRAND.primary;
    return (
      <div
        key={i}
        style={{
          position: "absolute",
          left: x,
          top: y,
          width: size,
          height: size,
          borderRadius: "50%",
          background: color,
          opacity: pOp,
          boxShadow: size > 3 ? `0 0 ${size * 2}px ${color}` : undefined,
        }}
      />
    );
  });

  // --- light rays ---
  const rays = Array.from({ length: 8 }, (_, i) => {
    const angle = (i / 8) * 360;
    const rayOp = interpolate(frame, [5, 30, 90, 120], [0, 0.12, 0.08, 0], {
      extrapolateRight: "clamp",
    });
    return (
      <div
        key={`ray-${i}`}
        style={{
          position: "absolute",
          left: "50%",
          top: "50%",
          width: 4,
          height: 600,
          marginLeft: -2,
          marginTop: -300,
          background: `linear-gradient(to bottom, transparent, ${BRAND.primaryLight}30, transparent)`,
          transform: `rotate(${angle}deg)`,
          opacity: rayOp,
        }}
      />
    );
  });

  return (
    <AbsoluteFill style={{ background: BRAND.bg }}>
      {/* Animated grid */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          backgroundImage: `linear-gradient(${BRAND.primaryLight}18 1px, transparent 1px), linear-gradient(90deg, ${BRAND.primaryLight}18 1px, transparent 1px)`,
          backgroundSize: "60px 60px",
          opacity: gridOp,
        }}
      />

      {/* Horizontal scan line */}
      <div
        style={{
          position: "absolute",
          left: 0,
          right: 0,
          top: scanY,
          height: 2,
          background: `linear-gradient(90deg, transparent, ${BRAND.accent}, transparent)`,
          opacity: scanOp,
          boxShadow: `0 0 20px ${BRAND.accent}`,
        }}
      />

      {/* Radial glow - primary */}
      <div
        style={{
          position: "absolute",
          left: "50%",
          top: "50%",
          width: 900,
          height: 900,
          marginLeft: -450,
          marginTop: -450,
          borderRadius: "50%",
          background: `radial-gradient(circle, ${BRAND.primary}60 0%, ${BRAND.primary}20 30%, transparent 70%)`,
          transform: `scale(${glowScale})`,
          opacity: glowOpacity,
        }}
      />

      {/* Radial glow - accent */}
      <div
        style={{
          position: "absolute",
          left: "50%",
          top: "50%",
          width: 500,
          height: 500,
          marginLeft: -250,
          marginTop: -250,
          borderRadius: "50%",
          background: `radial-gradient(circle, ${BRAND.accent}30 0%, transparent 70%)`,
          transform: `scale(${glow2Scale})`,
          opacity: glow2Op,
        }}
      />

      {/* Light rays */}
      {rays}

      {/* Particles */}
      {particles}

      {/* Logo + wordmark group */}
      <div
        style={{
          position: "absolute",
          left: "50%",
          top: "50%",
          transform: "translate(-50%, -55%)",
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          gap: 24,
        }}
      >
        {/* Logo + wordmark row */}
        <div style={{ display: "flex", alignItems: "center", gap: 20 }}>
          {/* Real SVG logo */}
          <div
            style={{
              width: 110,
              height: 110,
              transform: `scale(${logoScale}) rotate(${logoRotate}deg)`,
              opacity: logoOp,
              filter: `drop-shadow(0 0 30px ${BRAND.primary}80) drop-shadow(0 0 60px ${BRAND.primary}40)`,
            }}
          >
            <Img
              src={LOGO_SVG}
              style={{ width: "100%", height: "100%" }}
            />
          </div>

          {/* Typewriter wordmark */}
          <div style={{ opacity: wordOp, display: "flex" }}>
            {fullWord.split("").map((ch, ci) => (
              <span
                key={ci}
                style={{
                  fontFamily: FONT.heading,
                  fontSize: 80,
                  fontWeight: 800,
                  color: ci < 5 ? BRAND.text : BRAND.accent,
                  opacity: ci < charsVisible ? 1 : 0,
                  letterSpacing: "-1.5px",
                  textShadow: ci < charsVisible ? `0 0 20px ${ci < 5 ? BRAND.primaryLight : BRAND.accent}40` : undefined,
                }}
              >
                {ch}
              </span>
            ))}
            {/* Blinking cursor */}
            {charsVisible < fullWord.length && (
              <span
                style={{
                  fontFamily: FONT.heading,
                  fontSize: 80,
                  fontWeight: 300,
                  color: BRAND.accent,
                  opacity: Math.sin(frame * 0.3) > 0 ? 1 : 0,
                  marginLeft: 2,
                }}
              >
                |
              </span>
            )}
          </div>
        </div>

        {/* Tagline */}
        <div style={{ position: "relative" }}>
          <span
            style={{
              fontFamily: FONT.body,
              fontSize: 24,
              fontWeight: 600,
              color: BRAND.muted,
              transform: `translateY(${tagY}px)`,
              opacity: tagOp,
              letterSpacing: "4px",
              textTransform: "uppercase",
              display: "block",
            }}
          >
            AI-Powered Social Media Engine
          </span>
          {/* Accent underline */}
          <div
            style={{
              position: "absolute",
              bottom: -8,
              left: "50%",
              transform: "translateX(-50%)",
              height: 3,
              borderRadius: 2,
              background: `linear-gradient(90deg, ${BRAND.primary}, ${BRAND.accent})`,
              width: `${underW}%`,
              boxShadow: `0 0 10px ${BRAND.accent}60`,
            }}
          />
        </div>
      </div>

      {/* Corner decorative brackets */}
      {[
        { top: 60, left: 60 },
        { top: 60, right: 60 },
        { bottom: 60, left: 60 },
        { bottom: 60, right: 60 },
      ].map((pos, i) => {
        const bOp = interpolate(frame, [20 + i * 5, 40 + i * 5], [0, 0.3], {
          extrapolateLeft: "clamp",
          extrapolateRight: "clamp",
        });
        const isTop = "top" in pos;
        const isLeft = "left" in pos;
        return (
          <div
            key={`corner-${i}`}
            style={{
              position: "absolute",
              ...pos,
              width: 40,
              height: 40,
              borderColor: BRAND.primaryLight,
              borderStyle: "solid",
              borderWidth: 0,
              borderTopWidth: isTop ? 2 : 0,
              borderBottomWidth: !isTop ? 2 : 0,
              borderLeftWidth: isLeft ? 2 : 0,
              borderRightWidth: !isLeft ? 2 : 0,
              opacity: bOp,
            } as React.CSSProperties}
          />
        );
      })}
    </AbsoluteFill>
  );
};
