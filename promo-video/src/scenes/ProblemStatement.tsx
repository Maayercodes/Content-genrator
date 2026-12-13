import React from "react";
import {
  AbsoluteFill,
  interpolate,
  useCurrentFrame,
  spring,
  useVideoConfig,
} from "remotion";
import { BRAND, FONT } from "../theme";

// ── Scene 2 : Problem Statement  (150 → 299 = 5 s) ─────────────
// Cinematic pain points with pulsing icons, glitch effects,
// and dramatic strikethrough wipe.

const PROBLEMS = [
  { text: "Posting on 5 platforms manually", icon: "⏰" },
  { text: "Inconsistent brand voice & visuals", icon: "🎭" },
  { text: "Hours wasted on content creation", icon: "😤" },
  { text: "No approval workflow for teams", icon: "🚫" },
];

export const ProblemStatement: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  // header
  const headOp = interpolate(frame, [0, 20], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const headY = spring({ frame, fps, from: -50, to: 0, durationInFrames: 25 });

  // pulsing red vignette
  const vignetteOp = 0.15 + 0.05 * Math.sin(frame * 0.08);

  // strikethrough wipe at the end
  const wipeProgress = interpolate(frame, [110, 140], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  // screen shake near wipe
  const shakeX = frame > 108 && frame < 115 ? Math.sin(frame * 2.5) * 4 : 0;
  const shakeY = frame > 108 && frame < 115 ? Math.cos(frame * 3.2) * 3 : 0;

  return (
    <AbsoluteFill style={{ background: BRAND.bg }}>
      {/* Animated grid with perspective */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          backgroundImage: `linear-gradient(${BRAND.danger}10 1px, transparent 1px), linear-gradient(90deg, ${BRAND.danger}10 1px, transparent 1px)`,
          backgroundSize: "80px 80px",
          opacity: 0.4,
          perspective: "800px",
          transform: "rotateX(10deg)",
        }}
      />

      {/* Red vignette */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          background: `radial-gradient(ellipse at 50% 50%, transparent 40%, ${BRAND.danger}15 100%)`,
          opacity: vignetteOp,
        }}
      />

      <div
        style={{
          position: "absolute",
          left: "50%",
          top: "50%",
          transform: `translate(calc(-50% + ${shakeX}px), calc(-50% + ${shakeY}px))`,
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          gap: 40,
        }}
      >
        {/* Header */}
        <span
          style={{
            fontFamily: FONT.heading,
            fontSize: 32,
            fontWeight: 700,
            color: BRAND.danger,
            textTransform: "uppercase",
            letterSpacing: 6,
            opacity: headOp,
            transform: `translateY(${headY}px)`,
            textShadow: `0 0 20px ${BRAND.danger}40`,
          }}
        >
          Sound Familiar?
        </span>

        {/* Pain points */}
        {PROBLEMS.map(({ text, icon }, i) => {
          const delay = 18 + i * 20;
          const lineOp = interpolate(frame, [delay, delay + 12], [0, 1], {
            extrapolateLeft: "clamp",
            extrapolateRight: "clamp",
          });
          const lineX = spring({
            frame: frame - delay,
            fps,
            from: i % 2 === 0 ? -150 : 150,
            to: 0,
            durationInFrames: 20,
            config: { damping: 12 },
          });

          // Glitch flicker on appear
          const flickerOp = frame >= delay && frame < delay + 4
            ? (Math.random() > 0.3 ? 1 : 0.4)
            : 1;

          return (
            <div
              key={i}
              style={{
                position: "relative",
                display: "flex",
                alignItems: "center",
                gap: 24,
                opacity: lineOp * flickerOp,
                transform: `translateX(${lineX}px)`,
              }}
            >
              {/* Icon with pulsing ring */}
              <div
                style={{
                  position: "relative",
                  width: 52,
                  height: 52,
                  borderRadius: 14,
                  background: BRAND.danger + "18",
                  border: `2px solid ${BRAND.danger}60`,
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  fontSize: 24,
                }}
              >
                {icon}
                {/* Pulse ring */}
                <div
                  style={{
                    position: "absolute",
                    inset: -6,
                    borderRadius: 18,
                    border: `1.5px solid ${BRAND.danger}`,
                    opacity: 0.15 + 0.1 * Math.sin(frame * 0.15 + i),
                  }}
                />
              </div>

              <span
                style={{
                  fontFamily: FONT.heading,
                  fontSize: 38,
                  fontWeight: 700,
                  color: BRAND.text,
                  textShadow: `0 2px 10px ${BRAND.bg}`,
                }}
              >
                {text}
              </span>

              {/* Animated strikethrough wipe */}
              <div
                style={{
                  position: "absolute",
                  left: 0,
                  top: "50%",
                  height: 4,
                  borderRadius: 2,
                  background: `linear-gradient(90deg, ${BRAND.accent}, ${BRAND.accent}00)`,
                  width: `${wipeProgress * 110}%`,
                  transform: "translateY(-50%)",
                  boxShadow: wipeProgress > 0 ? `0 0 15px ${BRAND.accent}80` : undefined,
                }}
              />
            </div>
          );
        })}
      </div>
    </AbsoluteFill>
  );
};
