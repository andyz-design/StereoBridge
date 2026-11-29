import { defineConfig, loadEnv } from 'vite';
import react from '@vitejs/plugin-react';

// The build goes to ../web, which server.py serves ("/" and "/assets/…") and PyInstaller bundles.
// The same files are what the Windows desktop shell (src-tauri) loads.
export default defineConfig(({mode}) => {
  // `pnpm dev` next to a running `python server.py`: the page talks to the real service.
  // STEREOBRIDGE_DEV_SERVER=host:port points it somewhere else.
  const server = loadEnv(mode, '.', 'STEREOBRIDGE_').STEREOBRIDGE_DEV_SERVER || '127.0.0.1:8765';
  return {
    plugins: [react()],
    clearScreen: false,
    build: {
      outDir: '../web',
      emptyOutDir: true,
      // phones and tablets a few years old must still run the page (plain http on the LAN, nothing to polyfill from)
      target: ['es2020', 'chrome87', 'safari14', 'firefox78'],
      sourcemap: false,
    },
    server: {
      port: 5173,
      strictPort: true,
      proxy: {
        '/ws': {target: `ws://${server}`, ws: true},
        '/health': `http://${server}`,
      },
    },
  };
});
