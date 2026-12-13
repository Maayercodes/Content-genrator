import React from "react";
import { Composition } from "remotion";
import { BrandFluxPromo } from "./BrandFluxPromo";
import { BrandFluxReel } from "./BrandFluxReel";
import { VIDEO } from "./theme";

export const RemotionRoot: React.FC = () => {
  return (
    <>
      {/* 16:9 Landscape for LinkedIn, YouTube, Twitter/X, Facebook */}
      <Composition
        id="BrandFluxPromo"
        component={BrandFluxPromo}
        durationInFrames={VIDEO.durationInFrames}
        fps={VIDEO.fps}
        width={VIDEO.width}
        height={VIDEO.height}
      />

      {/* 9:16 Vertical for TikTok, Instagram Reels, YouTube Shorts */}
      <Composition
        id="BrandFluxReel"
        component={BrandFluxReel}
        durationInFrames={VIDEO.durationInFrames}
        fps={VIDEO.fps}
        width={1080}
        height={1920}
      />
    </>
  );
};
