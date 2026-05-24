/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        bg: "#0b0e14",
        panel: "#11151c",
        panel2: "#161b24",
        border: "#1f2632",
        text: "#e6edf3",
        muted: "#8b97a8",
        accent: "#3aa0ff",
        bull: "#3fb950",
        bear: "#f85149",
        warn: "#d29922",
      },
      fontFamily: {
        mono: ["ui-monospace", "SFMono-Regular", "Menlo", "monospace"],
      },
    },
  },
  plugins: [],
};
