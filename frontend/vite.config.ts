import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

export default defineConfig({
  plugins: [react()],
  server: {
    host: '127.0.0.1',
    port: 5173,
    // Allow the Arena live-preview proxy host (and any host in dev).
    allowedHosts: true,
    proxy: {
      // Browser-facing code uses relative /api URLs; the dev server forwards
      // them to the FastAPI backend (never localhost from the browser).
      '/api': { target: 'http://127.0.0.1:8000', changeOrigin: true },
    },
  },
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: ['./src/setupTests.ts'],
    css: false,
    include: ['src/**/*.{test,spec}.{ts,tsx}'],
    exclude: ['node_modules', 'dist', 'e2e/**'],
    coverage: {
      provider: 'v8',
      // Unit-test coverage of the application source only; e2e/ is Playwright
      // territory and playwright.config.ts is tooling, neither is executed by
      // the vitest suite. Test files are not measured as coverage targets.
      include: ['src/**'],
      exclude: [
        'src/main.tsx',
        'src/setupTests.ts',
        'src/vite-env.d.ts',
        'src/**/*.d.ts',
        'src/**/*.test.ts',
        'src/**/*.test.tsx',
      ],
      reporter: ['text', 'html'],
      // Initial regression-prevention gate (mirrors the Backend CI coverage
      // gate pattern). Measured baseline at introduction (2026-12-04, 15
      // vitest tests): statements 33.97 / branches 72.97 / functions 42.85 /
      // lines 33.97. Thresholds sit just under the baseline so any regression
      // fails CI; raising them toward the C9 80/90 target is a separate,
      // test-growing task — thresholds are never auto-updated.
      thresholds: {
        lines: 30,
        statements: 30,
        branches: 70,
        functions: 40,
        autoUpdate: false,
      },
    },
  },
})
