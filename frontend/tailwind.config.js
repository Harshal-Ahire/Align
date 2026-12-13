// Design tokens come straight from the approved Align UI.
import forms from "@tailwindcss/forms";

export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  darkMode: "class",
  theme: {
    extend: {
      colors: {
        primary: "#4F46E5", "on-primary": "#FFFFFF", "primary-soft": "#EEF2FF", "on-primary-soft": "#3730A3",
        surface: "#FFFFFF", "on-surface": "#202124", "surface-muted": "#F9FAFF", "on-surface-muted": "#5C606A",
        "surface-subtle": "#F4F7FF", "on-surface-subtle": "#5C606A", "text-muted": "#6B6F79",
        border: "#E9EBF2", "border-strong": "#D5D9E5",
        verified: "#EFFAF3", "on-verified": "#18794E", warning: "#FFFBEB", "on-warning": "#B45309",
        "warning-row": "#FEFCE8", "evidence-mark": "#FEF3C7", rejected: "#FEF2F2", "on-rejected": "#C92A2A",
        pending: "#F4F7FF", "on-pending": "#5C606A",
      },
      borderRadius: { sm: "6px", DEFAULT: "8px", md: "10px", lg: "12px", full: "9999px" },
      spacing: { "gutter-xs": "4px", "gutter-sm": "8px", "gutter-md": "16px", "gutter-lg": "24px", "gutter-xl": "32px", "section-gap": "72px", "card-pad": "28px" },
      fontFamily: {
        display: ['"Inter"', "sans-serif"], headline: ['"Inter"', "sans-serif"], title: ['"Inter"', "sans-serif"],
        body: ['"Inter"', "sans-serif"], label: ['"Inter"', "sans-serif"], mono: ['"Source Code Pro"', "monospace"],
      },
      fontSize: {
        "headline-lg": ["34px", { lineHeight: "40px", letterSpacing: "-0.03em", fontWeight: "300" }],
        "headline-md": ["26px", { lineHeight: "34px", letterSpacing: "-0.025em", fontWeight: "300" }],
        "title-lg": ["18px", { lineHeight: "26px", letterSpacing: "-0.015em", fontWeight: "400" }],
        "title-md": ["16px", { lineHeight: "24px", letterSpacing: "-0.01em", fontWeight: "400" }],
        "body-md": ["14px", { lineHeight: "22px", letterSpacing: "0em", fontWeight: "400" }],
        "body-sm": ["13px", { lineHeight: "20px", letterSpacing: "0em", fontWeight: "400" }],
        "label-lg": ["14px", { lineHeight: "20px", letterSpacing: "0em", fontWeight: "500" }],
        "label-md": ["12px", { lineHeight: "16px", letterSpacing: "0em", fontWeight: "500" }],
        "mono-eyebrow": ["11px", { lineHeight: "16px", letterSpacing: "0.08em", fontWeight: "500" }],
        "mono-sm": ["12px", { lineHeight: "18px", letterSpacing: "0em", fontWeight: "400" }],
      },
      transitionDuration: { "state-change": "150ms", "surface-enter": "240ms" },
      transitionTimingFunction: { "state-change": "ease-out", "surface-enter": "cubic-bezier(0.2, 0, 0, 1)" },
    },
  },
  plugins: [forms],
};
