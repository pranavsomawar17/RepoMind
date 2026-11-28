/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        // Primary green — #009B4D is brand-500
        brand: {
          50: '#E7F6EE', 100: '#C6EAD7', 200: '#93D8B5', 300: '#58C48B', 400: '#1FB06A',
          500: '#009B4D', 600: '#00853F', 700: '#006B33', 800: '#0A5229', 900: '#0B3A21', 950: '#072616',
        },
        // Tangerine yellow — #FFCC00 is sun-400
        sun: {
          50: '#FFFAE0', 100: '#FFF2B0', 200: '#FFE770', 300: '#FFDB33', 400: '#FFCC00',
          500: '#E6B800', 600: '#B38F00', 700: '#7A6200',
        },
        // Ivory — #FAF5E9 is ivory-100
        ivory: { 50: '#FDFBF5', 100: '#FAF5E9', 200: '#F3EBD6', 300: '#E8DDBF', 400: '#D4C7A3' },
        ink: { DEFAULT: '#13281C', soft: '#3E5546', mute: '#6A7F70' },
        danger: { 50: '#FDEEEA', 100: '#F9D5CC', 500: '#C8442F', 600: '#A93624' },
      },
      fontFamily: {
        sans: ['Inter', 'ui-sans-serif', 'system-ui', '-apple-system', 'Segoe UI', 'Roboto', 'sans-serif'],
        mono: ['"JetBrains Mono"', 'ui-monospace', 'SFMono-Regular', 'Menlo', 'Consolas', 'monospace'],
      },
      boxShadow: { card: '0 1px 2px rgba(19,40,28,.05), 0 4px 16px -6px rgba(19,40,28,.10)' },
    },
  },
  plugins: [],
};
