import React from "react";
import {
  AbsoluteFill,
  Sequence,
  Audio,
  useCurrentFrame,
  interpolate,
  staticFile,
} from "remotion";
import { LogoReveal } from "./scenes/LogoReveal";
import { ProblemStatement } from "./scenes/ProblemStatement";
import { SolutionIntro } from "./scenes/SolutionIntro";
import { FeatureShowcase } from "./scenes/FeatureShowcase";
import { PlatformIcons } from "./scenes/PlatformIcons";
import { CtaOutro } from "./scenes/CtaOutro";
import { BRAND } from "./theme";

// ── Main Composition : 6 scenes × 5 s = 30 s @ 30 fps = 900 frames ──
// 1 continuous voiceover stream (no choppy cuts or gaps)
// Rich layered ambient tech background soundtrack (steady & fine balance)

const SCENE_DURATION = 150; // 5 s per scene
const FADE = 15; // smooth half-second cross-fade

interface SceneEntry {
  from: number;
  Component: React.FC;
}

const SCENES: SceneEntry[] = [
  { from: 0,   Component: LogoReveal },
  { from: 150, Component: ProblemStatement },
  { from: 300, Component: SolutionIntro },
  { from: 450, Component: FeatureShowcase },
  { from: 600, Component: PlatformIcons },
  { from: 750, Component: CtaOutro },
];

export const BrandFluxPromo: React.FC = () => {
  const frame = useCurrentFrame();

  // Background music volume — elegant, steady presence underneath the voice
  // 30s video: fade in over 1.5s, play at 16%, smoothly fade out over last 2s
  const musicVolume = interpolate(
    frame,
    [0, 45, 830, 900],
    [0, 0.16, 0.16, 0],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
  );

  return (
    <AbsoluteFill style={{ background: BRAND.bg }}>
      {/* 1. Background Music (continuous, rich synth & arpeggios) */}
      <Audio src={staticFile("bg-music.wav")} volume={musicVolume} />

      {/* 2. Single Continuous English Voiceover (starts 0.4s / 12 frames in, runs smooth with no cuts) */}
      <Sequence from={12}>
        <Audio src={staticFile("voiceover-full.mp3")} volume={1.0} />
      </Sequence>

      {/* 3. Visual Scenes */}
      {SCENES.map(({ from, Component }, i) => {
        const fadeIn =
          i === 0
            ? 1
            : interpolate(frame, [from, from + FADE], [0, 1], {
                extrapolateLeft: "clamp",
                extrapolateRight: "clamp",
              });
        const fadeOut =
          i === SCENES.length - 1
            ? 1
            : interpolate(
                frame,
                [from + SCENE_DURATION - FADE, from + SCENE_DURATION],
                [1, 0],
                { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
              );

        return (
          <Sequence
            key={i}
            from={from}
            durationInFrames={SCENE_DURATION}
            name={Component.name || `Scene${i + 1}`}
          >
            <AbsoluteFill style={{ opacity: fadeIn * fadeOut }}>
              <Component />
            </AbsoluteFill>
          </Sequence>
        );
      })}
    </AbsoluteFill>
  );
};
