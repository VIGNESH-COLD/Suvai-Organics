/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ["./templates/**/*.html", "./app.py"],
  theme: {
    extend: {
      colors: {
        primary: "rgb(var(--color-primary-rgb) / <alpha-value>)",
        "primary-dark": "rgb(var(--color-primary-dark-rgb) / <alpha-value>)",
        secondary: "rgb(var(--color-secondary-rgb) / <alpha-value>)",
        accent: "rgb(var(--color-accent-rgb) / <alpha-value>)",
        "accent-warm": "rgb(var(--color-accent-warm-rgb) / <alpha-value>)",
        light: "rgb(var(--color-light-rgb) / <alpha-value>)",
        surface: "rgb(var(--color-surface-rgb) / <alpha-value>)",
        dark: "rgb(var(--color-dark-rgb) / <alpha-value>)",
        muted: "rgb(var(--color-muted-rgb) / <alpha-value>)",
        "admin-primary": "rgb(var(--color-admin-primary-rgb) / <alpha-value>)",
        "admin-secondary": "rgb(var(--color-admin-secondary-rgb) / <alpha-value>)",
        "admin-accent": "rgb(var(--color-admin-accent-rgb) / <alpha-value>)",
        "admin-light": "rgb(var(--color-admin-light-rgb) / <alpha-value>)",
      },
      fontFamily: {
        heading: ["Playfair Display", "Georgia", "serif"],
        body: ["Poppins", "system-ui", "-apple-system", "sans-serif"],
      },
    },
  },
  plugins: [],
};
