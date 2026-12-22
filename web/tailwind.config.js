/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      fontFamily: {
        sans: ['"Plus Jakarta Sans"', 'system-ui', 'sans-serif'],
        display: ['"Outfit"', 'system-ui', 'sans-serif'],
      },
      colors: {
        cinema: {
          bg: '#060913',
          surface: '#0C1222',
          card: '#11192C',
          border: 'rgba(255,255,255,0.08)',
          emerald: '#00E676',
          cyan: '#00F0FF',
        },
      },
    },
  },
  plugins: [],
};

