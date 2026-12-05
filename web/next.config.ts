import type { NextConfig } from "next";

// Static export: every page is plain HTML + JS, hosted free on Vercel (or any static host).
const config: NextConfig = {
  output: "export",
  trailingSlash: true,
  images: { unoptimized: true },
};

export default config;
