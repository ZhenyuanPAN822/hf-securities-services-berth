import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  root: 'frontend',
  base: './',   // relative URLs, so the same build works at a domain root or under a path such as /berth/
  plugins: [react()],
  server: { proxy: { '/api': { target: 'http://127.0.0.1:8771', changeOrigin: false } } },
  preview: { proxy: { '/api': { target: 'http://127.0.0.1:8771', changeOrigin: false } } },
  build: { outDir: '../dist', emptyOutDir: true, chunkSizeWarningLimit: 2500 },
});
