import type { Config } from "tailwindcss";

const config: Config = {
  darkMode: "class",
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        // Enterprise Forest Green (#064E32) + Emerald (#138A50) + Clean Light Grey (#F7F9F7)
        obsidian: {
          DEFAULT: "#064E32",
          soft: "#053E28",
          elevated: "#138A50",
          border: "#E2E8E3",
          muted: "#68756D",
        },
        canvas: {
          DEFAULT: "#F7F9F7",
          surface: "#FFFFFF",
          subtle: "#F1F5F2",
          border: "#E2E8E3",
        },
        ink: {
          DEFAULT: "#17231D",
          secondary: "#68756D",
          tertiary: "#7F8D84",
        },
        amberx: {
          DEFAULT: "#138A50",
          soft: "#ECFDF3",
          dark: "#064E32",
        },
        military: {
          DEFAULT: "#064E32",
          hover: "#053E28",
          light: "#138A50",
          tint: "#ECFDF3",
        },
        sand: {
          DEFAULT: "#F1F5F2",
          border: "#E2E8E3",
          accent: "#D1E7DA",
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
