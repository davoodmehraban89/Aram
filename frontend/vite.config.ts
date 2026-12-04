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
        // Non-runtime assets: CSS and pure type declarations have no executable
        // logic to cover; counting them as 0% distorts the gate (vitest 5 / v8).
        'src/**/*.css',
        'src/api/types.ts',
      ],
      reporter: ['text', 'html'],
      // Regression-prevention gate (mirrors the Backend CI coverage gate).
      // Re-based for the vitest 2→5 / @vitest/coverage-v8 2→5 upgrade: the v8
      // provider in vitest 5 counts branch/function points natively (including
      // branches inside uncovered functions), so the SAME code measures
      // statements 34.03 / branches 28.35 / functions 27.00 / lines 34.18
      // (vs the vitest-2 remapped 33.97 / 72.97 / 42.85 / 33.97). This is a
      // measurement-method change, not a coverage regression. Thresholds sit
      // just under the new measured baseline; raising them toward the C9 80/90
      // target is the separate F1 test-growing task — never auto-updated.
      thresholds: {
        lines: 30,
        statements: 30,
        branches: 25,
        functions: 25,
        autoUpdate: false,
      },
    },
  },
})
