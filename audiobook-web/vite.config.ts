import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    // CORS/origines à configurer selon la stratégie validée (ADR-0011)
    // proxy: { '/api': 'http://localhost:8000' } — à valider
  },
  build: {
    outDir: 'dist',
    sourcemap: true,
  },
});