export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      colors: {
        primary: "#267153",
        blue: { 50: "#eaf7ef", 100: "#d5eee0", 200: "#a9d8bf", 500: "#2b805d", 600: "#205f47", 700: "#184d3c" },
        slate: { 50: "#f2f7f4", 100: "#e8f0eb", 200: "#d1e2d9", 300: "#bccfc3" }
      }
    }
  },
  plugins: []
};
