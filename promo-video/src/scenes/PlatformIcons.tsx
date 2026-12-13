import React from "react";
import {
  AbsoluteFill,
  interpolate,
  useCurrentFrame,
  spring,
  useVideoConfig,
} from "remotion";
import { BRAND, FONT } from "../theme";

// ── Scene 5 : Platform Icons  (600 → 749 = 5 s) ────────────────
// Uses official branded SVG badges including official Instagram gradient camera icon.

export const PlatformIcons: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const hOp = interpolate(frame, [0, 15], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const lineW = spring({ frame: frame - 20, fps, from: 0, to: 100, durationInFrames: 60 });

  return (
    <AbsoluteFill style={{ background: BRAND.bg }}>
      {/* Background glow */}
      <div
        style={{
          position: "absolute",
          left: "50%",
          top: "55%",
          width: 1200,
          height: 400,
          marginLeft: -600,
          marginTop: -200,
          borderRadius: "50%",
          background: `radial-gradient(ellipse, ${BRAND.primary}20 0%, transparent 70%)`,
          filter: "blur(50px)",
        }}
      />

      {/* Header */}
      <span
        style={{
          position: "absolute",
          top: 190,
          left: "50%",
          transform: "translateX(-50%)",
          fontFamily: FONT.heading,
          fontSize: 52,
          fontWeight: 800,
          color: BRAND.text,
          opacity: hOp,
          textAlign: "center",
          letterSpacing: "-1px",
        }}
      >
        Publish Everywhere,{" "}
        <span style={{ color: BRAND.accent }}>Instantly</span>
      </span>

      {/* Subtitle */}
      <span
        style={{
          position: "absolute",
          top: 265,
          left: "50%",
          transform: "translateX(-50%)",
          fontFamily: FONT.body,
          fontSize: 24,
          fontWeight: 600,
          color: BRAND.muted,
          opacity: hOp,
          textAlign: "center",
        }}
      >
        One click. Five platforms. Zero hassle.
      </span>

      {/* Connecting line behind icons */}
      <div
        style={{
          position: "absolute",
          top: 520,
          left: "50%",
          transform: "translateX(-50%)",
          width: 1000,
          height: 4,
          borderRadius: 2,
          overflow: "hidden",
        }}
      >
        <div
          style={{
            height: "100%",
            width: `${lineW}%`,
            background: `linear-gradient(90deg, ${BRAND.primary}, ${BRAND.accent})`,
            borderRadius: 2,
          }}
        />
      </div>

      {/* 5 Official Platform Badges */}
      <div
        style={{
          position: "absolute",
          top: 450,
          left: "50%",
          transform: "translateX(-50%)",
          display: "flex",
          gap: 70,
          alignItems: "center",
        }}
      >
        {/* 1. Facebook */}
        {(() => {
          const delay = 15;
          const scale = spring({ frame: frame - delay, fps, from: 0, to: 1, durationInFrames: 20, config: { damping: 10 } });
          const op = interpolate(frame, [delay, delay + 10], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
          return (
            <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 16, opacity: op, transform: `scale(${scale})` }}>
              <div style={{ width: 100, height: 100, borderRadius: 28, background: "#1877F2", display: "flex", alignItems: "center", justifyContent: "center", boxShadow: "0 10px 30px rgba(24,119,242,0.4)" }}>
                <svg width="48" height="48" viewBox="0 0 24 24" fill="#FFFFFF">
                  <path d="M15.1 13.2l.5-3.3h-3.1V7.8c0-.9.4-1.7 1.8-1.7H15.7V3.3s-1.3-.2-2.5-.2c-2.5 0-4.2 1.5-4.2 4.3v2.5H6.2v3.3H9v8.2a12.5 12.5 0 003.5 0v-8.2h2.6z" />
                </svg>
              </div>
              <span style={{ fontFamily: FONT.heading, fontSize: 20, fontWeight: 700, color: BRAND.text }}>Facebook</span>
            </div>
          );
        })()}

        {/* 2. Official Instagram Icon */}
        {(() => {
          const delay = 30;
          const scale = spring({ frame: frame - delay, fps, from: 0, to: 1, durationInFrames: 20, config: { damping: 10 } });
          const op = interpolate(frame, [delay, delay + 10], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
          return (
            <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 16, opacity: op, transform: `scale(${scale})` }}>
              <div style={{ width: 100, height: 100, borderRadius: 28, overflow: "hidden", display: "flex", alignItems: "center", justifyContent: "center", boxShadow: "0 10px 30px rgba(225,48,108,0.45)" }}>
                <svg width="100" height="100" viewBox="0 0 24 24" fill="none">
                  <defs>
                    <radialGradient id="igLandscapeGrad" cx="20%" cy="115%" r="140%">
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
                  <rect width="24" height="24" rx="6" fill="url(#igLandscapeGrad)" />
                  <rect x="4.5" y="4.5" width="15" height="15" rx="4.2" stroke="#FFFFFF" strokeWidth="1.8" fill="none" />
                  <circle cx="12" cy="12" r="3.6" stroke="#FFFFFF" strokeWidth="1.8" fill="none" />
                  <circle cx="16.5" cy="7.5" r="1.1" fill="#FFFFFF" />
                </svg>
              </div>
              <span style={{ fontFamily: FONT.heading, fontSize: 20, fontWeight: 700, color: BRAND.text }}>Instagram</span>
            </div>
          );
        })()}

        {/* 3. LinkedIn */}
        {(() => {
          const delay = 45;
          const scale = spring({ frame: frame - delay, fps, from: 0, to: 1, durationInFrames: 20, config: { damping: 10 } });
          const op = interpolate(frame, [delay, delay + 10], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
          return (
            <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 16, opacity: op, transform: `scale(${scale})` }}>
              <div style={{ width: 100, height: 100, borderRadius: 28, background: "#0A66C2", display: "flex", alignItems: "center", justifyContent: "center", boxShadow: "0 10px 30px rgba(10,102,194,0.4)" }}>
                <svg width="48" height="48" viewBox="0 0 24 24" fill="#FFFFFF">
                  <path d="M7.1 6.1a1.8 1.8 0 11-3.6 0 1.8 1.8 0 013.6 0zM3.8 9.5h3.1V20H3.8V9.5zm5.1 0H12v1.4h.1c.4-.8 1.5-1.6 3-1.6 3.2 0 3.8 2.1 3.8 4.9V20h-3.1v-5.1c0-1.2 0-2.8-1.7-2.8s-2 1.3-2 2.7V20H8.9V9.5z" />
                </svg>
              </div>
              <span style={{ fontFamily: FONT.heading, fontSize: 20, fontWeight: 700, color: BRAND.text }}>LinkedIn</span>
            </div>
          );
        })()}

        {/* 4. X (Twitter) */}
        {(() => {
          const delay = 60;
          const scale = spring({ frame: frame - delay, fps, from: 0, to: 1, durationInFrames: 20, config: { damping: 10 } });
          const op = interpolate(frame, [delay, delay + 10], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
          return (
            <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 16, opacity: op, transform: `scale(${scale})` }}>
              <div style={{ width: 100, height: 100, borderRadius: 28, background: "#05060A", border: `2px solid ${BRAND.border}`, display: "flex", alignItems: "center", justifyContent: "center", boxShadow: "0 10px 30px rgba(255,255,255,0.1)" }}>
                <svg width="46" height="46" viewBox="0 0 24 24" fill="#FFFFFF">
                  <path d="M18.244 2.25h3.308l-7.227 8.26 8.502 11.24H16.17l-5.214-6.817L4.99 21.75H1.68l7.73-8.835L1.254 2.25H8.08l4.713 6.231zm-1.161 17.52h1.833L7.084 4.126H5.117z" />
                </svg>
              </div>
              <span style={{ fontFamily: FONT.heading, fontSize: 20, fontWeight: 700, color: BRAND.text }}>X (Twitter)</span>
            </div>
          );
        })()}

        {/* 5. TikTok */}
        {(() => {
          const delay = 75;
          const scale = spring({ frame: frame - delay, fps, from: 0, to: 1, durationInFrames: 20, config: { damping: 10 } });
          const op = interpolate(frame, [delay, delay + 10], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
          return (
            <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 16, opacity: op, transform: `scale(${scale})` }}>
              <div style={{ width: 100, height: 100, borderRadius: 28, background: "#000000", border: "1px solid rgba(255,255,255,0.2)", display: "flex", alignItems: "center", justifyContent: "center", boxShadow: "0 10px 30px rgba(37,244,238,0.3)" }}>
                <svg width="46" height="46" viewBox="0 0 24 24" fill="none">
                  <path
                    d="M16.5 8.3a4.5 4.5 0 01-2.9-1.6v6.9a4.8 4.8 0 11-4.8-4.8c.4 0 .8 0 1.2.1v2.5a2.4 2.4 0 101.4 2.2V3.5h2.5a4.5 4.5 0 004.1 3.9v2.4a6.7 6.7 0 01-1.5-.1v-1.4z"
                    fill="#25F4EE"
                  />
                  <path
                    d="M17.5 7.8a4.5 4.5 0 01-2.9-1.6v6.9a4.8 4.8 0 11-4.8-4.8c.4 0 .8 0 1.2.1v2.5a2.4 2.4 0 101.4 2.2V3.5h2.5a4.5 4.5 0 004.1 3.9v2.4a6.7 6.7 0 01-1.5-.1v-1.4z"
                    fill="#FE2C55"
                    style={{ mixBlendMode: "screen" }}
                  />
                </svg>
              </div>
              <span style={{ fontFamily: FONT.heading, fontSize: 20, fontWeight: 700, color: BRAND.text }}>TikTok</span>
            </div>
          );
        })()}
      </div>
    </AbsoluteFill>
  );
};
