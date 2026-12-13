import React from "react";
import {
  AbsoluteFill,
  interpolate,
  useCurrentFrame,
  spring,
  useVideoConfig,
  Img,
} from "remotion";
import { BRAND, FONT } from "../theme";

// Exact BrandFlux SVG Logo definition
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

export const CtaOutro: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  // --- headline animation ---
  const hScale = spring({ frame, fps, from: 0.75, to: 1, durationInFrames: 25, config: { damping: 10 } });
  const hOp = interpolate(frame, [0, 18], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });

  // --- button animation ---
  const btnY = spring({ frame: frame - 25, fps, from: 50, to: 0, durationInFrames: 22, config: { damping: 10 } });
  const btnOp = interpolate(frame, [25, 38], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });

  // --- button shimmer ---
  const shimmerX = interpolate(frame % 50, [0, 50], [-120, 500], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  // --- URL banner animation ---
  const urlOp = interpolate(frame, [40, 55], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const urlScale = spring({ frame: frame - 40, fps, from: 0.85, to: 1, durationInFrames: 20 });

  // --- Real ending logo animation ---
  const logoScale = spring({ frame: frame - 55, fps, from: 0.4, to: 1, durationInFrames: 25, config: { damping: 12 } });
  const logoOp = interpolate(frame, [55, 75], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });

  // --- floating light particles ---
  const particles = Array.from({ length: 36 }, (_, i) => {
    const startX = (i * 53) % 1920;
    const y = interpolate(frame, [0, 150], [1120 + (i % 3) * 80, -80 - (i % 4) * 60], { extrapolateRight: "clamp" });
    const x = startX + Math.sin(frame * 0.04 + i) * 35;
    const size = 2 + (i % 3);
    const pOp = interpolate(frame, [i * 2, i * 2 + 10], [0, 0.45], {
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
    }) * (y > 0 && y < 1080 ? 1 : 0);
    const color = i % 3 === 0 ? BRAND.accent : i % 3 === 1 ? BRAND.primaryLight : "#ffffff";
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
          boxShadow: `0 0 ${size * 3}px ${color}`,
        }}
      />
    );
  });

  return (
    <AbsoluteFill style={{ background: BRAND.bg }}>
      {/* Dynamic ambient studio lighting */}
      <div
        style={{
          position: "absolute",
          left: "50%",
          top: "45%",
          width: 1400,
          height: 900,
          marginLeft: -700,
          marginTop: -450,
          borderRadius: "50%",
          background: `radial-gradient(ellipse at center, ${BRAND.primary}30 0%, ${BRAND.primary}0A 45%, transparent 70%)`,
          filter: "blur(60px)",
        }}
      />
      <div
        style={{
          position: "absolute",
          left: "50%",
          top: "70%",
          width: 900,
          height: 400,
          marginLeft: -450,
          marginTop: -200,
          borderRadius: "50%",
          background: `radial-gradient(ellipse, ${BRAND.accent}20 0%, transparent 70%)`,
          filter: "blur(70px)",
        }}
      />

      {/* Cyber grid lines */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          backgroundImage: `linear-gradient(${BRAND.primaryLight}0A 1px, transparent 1px), linear-gradient(90deg, ${BRAND.primaryLight}0A 1px, transparent 1px)`,
          backgroundSize: "60px 60px",
          opacity: 0.35,
        }}
      />

      {particles}

      <div
        style={{
          position: "absolute",
          left: "50%",
          top: "46%",
          transform: "translate(-50%, -50%)",
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          gap: 28,
        }}
      >
        {/* Main CTA headline */}
        <span
          style={{
            fontFamily: FONT.heading,
            fontSize: 76,
            fontWeight: 800,
            color: BRAND.text,
            opacity: hOp,
            transform: `scale(${hScale})`,
            display: "inline-block",
            textAlign: "center",
            lineHeight: 1.15,
            letterSpacing: "-2px",
          }}
        >
          Automate Your{" "}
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
          Starting Today.
        </span>

        {/* Interactive CTA button */}
        <div
          style={{
            position: "relative",
            padding: "22px 76px",
            borderRadius: 18,
            background: `linear-gradient(135deg, ${BRAND.primary}, ${BRAND.primaryLight})`,
            overflow: "hidden",
            opacity: btnOp,
            transform: `translateY(${btnY}px)`,
            boxShadow: `0 0 60px ${BRAND.primary}60, 0 0 120px ${BRAND.primary}25`,
          }}
        >
          {/* Shimmer light sweep */}
          <div
            style={{
              position: "absolute",
              top: 0,
              left: shimmerX,
              width: 120,
              height: "100%",
              background: "linear-gradient(90deg, transparent, rgba(255,255,255,0.35), transparent)",
              transform: "skewX(-20deg)",
            }}
          />
          <span
            style={{
              fontFamily: FONT.heading,
              fontSize: 30,
              fontWeight: 800,
              color: "#ffffff",
              position: "relative",
              zIndex: 1,
              letterSpacing: "0.5px",
            }}
          >
            Get Started with Brandflux →
          </span>
        </div>

        {/* Prominent URL Card */}
        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: 12,
            padding: "14px 32px",
            borderRadius: 999,
            background: `${BRAND.surface}DD`,
            border: `1.5px solid ${BRAND.accent}60`,
            boxShadow: `0 0 30px ${BRAND.accent}20`,
            opacity: urlOp,
            transform: `scale(${urlScale})`,
          }}
        >
          <span style={{ fontSize: 20 }}>🌐</span>
          <span
            style={{
              fontFamily: FONT.heading,
              fontSize: 26,
              fontWeight: 800,
              color: BRAND.accent,
              letterSpacing: "1.5px",
            }}
          >
            brandflux.tntinnov.com
          </span>
        </div>
      </div>

      {/* Real ending BrandFlux logo (bottom anchor) */}
      <div
        style={{
          position: "absolute",
          bottom: 50,
          left: "50%",
          transform: `translateX(-50%) scale(${logoScale})`,
          display: "flex",
          alignItems: "center",
          gap: 16,
          opacity: logoOp,
        }}
      >
        <div
          style={{
            width: 56,
            height: 56,
            filter: `drop-shadow(0 0 25px ${BRAND.primary}80)`,
          }}
        >
          <Img src={LOGO_SVG} style={{ width: "100%", height: "100%" }} />
        </div>
        <div style={{ display: "flex", alignItems: "baseline" }}>
          <span
            style={{
              fontFamily: FONT.heading,
              fontSize: 34,
              fontWeight: 800,
              color: BRAND.text,
              letterSpacing: "-0.5px",
            }}
          >
            Brand
          </span>
          <span
            style={{
              fontFamily: FONT.heading,
              fontSize: 34,
              fontWeight: 800,
              color: BRAND.accent,
              letterSpacing: "-0.5px",
            }}
          >
            flux
          </span>
        </div>
      </div>
    </AbsoluteFill>
  );
};
