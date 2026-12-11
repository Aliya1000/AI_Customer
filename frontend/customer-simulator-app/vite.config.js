import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  base: '/simulator-ui/',
  build: {
    outDir: '../simulator-dist',
    emptyOutDir: true
  },
  server: {
    port: 5173,
    proxy: {
      '/api': 'http://localhost:8000',
      '/css': 'http://localhost:8000',
      '/dashboard': 'http://localhost:8000',
      '/session-config': 'http://localhost:8000',
      '/live-console': 'http://localhost:8000',
      '/add-product': 'http://localhost:8000',
      '/knowledge-base': 'http://localhost:8000',
      '/session-history': 'http://localhost:8000',
      '/coaching-report': 'http://localhost:8000'
    }
  }
});
