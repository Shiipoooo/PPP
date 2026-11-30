import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';
import { VitePWA } from 'vite-plugin-pwa';

export function normalizeBasePath(raw?: string): string {
  if (!raw) {
    return '/';
  }
  const trimmed = raw.trim().replace(/^\/+|\/+$/g, '');
  if (!trimmed) {
    return '/';
  }
  return `/${trimmed}/`;
}

const base = normalizeBasePath(process.env.BASE_PATH);

export default defineConfig({
  base,
  plugins: [
    react(),
    tailwindcss(),
    VitePWA({
      registerType: 'prompt',
      includeAssets: [
        'icons/apple-touch-icon.png',
        'icons/192x192.png',
        'icons/512x512.png',
      ],
      manifest: {
        name: 'Ausmalbuch-Stift-Matcher',
        short_name: 'Stift-Matcher',
        description:
          'Passende Stifte im CIELAB-Farbraum für Hachette Coloriages Mystères finden',
        lang: 'de',
        display: 'standalone',
        orientation: 'portrait',
        theme_color: '#fafafa',
        background_color: '#fafafa',
        start_url: base,
        scope: base,
        icons: [
          {
            src: `${base}icons/192x192.png`,
            sizes: '192x192',
            type: 'image/png',
            purpose: 'any',
          },
          {
            src: `${base}icons/512x512.png`,
            sizes: '512x512',
            type: 'image/png',
            purpose: 'any',
          },
          {
            src: `${base}icons/512x512.png`,
            sizes: '512x512',
            type: 'image/png',
            purpose: 'maskable',
          },
        ],
      },
      workbox: {
        globPatterns: [
          '**/*.{js,css,html,ico,png,svg,webmanifest}',
          'data/**/*.json',
        ],
        cleanupOutdatedCaches: true,
      },
    }),
  ],
});
