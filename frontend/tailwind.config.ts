import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        // Pure white + lightish yellow (soft sand) + rich olive green palette
        obsidian: {
          DEFAULT: "#4A5D3F",
          soft: "#36462E",
          elevated: "#5B704E",
          border: "#D9D3B8",
          muted: "#5B6B51",
        },
        canvas: {
          DEFAULT: "#FFFFFF",
          surface: "#FFFFFF",
          subtle: "#FAF6E6",
          border: "#E2DCC5",
        },
        ink: {
          DEFAULT: "#1D2418",
          secondary: "#525E49",
          tertiary: "#737F69",
        },
        amberx: {
          DEFAULT: "#4A5D3F", // Primary olive green accent
          soft: "#FAF3D6",    // Lightish yellow highlight
          dark: "#36462E",    // Deep olive green
        },
        military: {
          DEFAULT: "#4A5D3F",
          hover: "#36462E",
          light: "#647A56",
          tint: "#EFF3EB",
        },
        sand: {
          DEFAULT: "#FAF6E6",
          border: "#E2DCC5",
          accent: "#EBDFA9",
        },
        critical: {
          DEFAULT: "#B33A3A",
          soft: "#FCECEC",
          dark: "#8A2424",
        },
        success: {
          DEFAULT: "#3B6E4C",
          soft: "#EAF3ED",
          dark: "#254C33",
        },
      },
      fontFamily: {
        sans: ["var(--font-inter)", "Inter", "system-ui", "sans-serif"],
        display: ["var(--font-manrope)", "Manrope", "Inter", "system-ui", "sans-serif"],
        mono: ["ui-monospace", "SFMono-Regular", "Menlo", "Monaco", "Consolas", "monospace"],
      },
    },
  },
  plugins: [],
};

export default config;
