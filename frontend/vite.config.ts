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
      // F1 test-growing pass (2026-12-04): added unit suites for every previously
      // uncovered component (AdminPanel, LedgerUpload, LoginPanel, MappingPanel,
      // NotesManager, StatementView, ApprovalPanel approve flow, CompanySetup
      // errors) plus full api-client/session coverage. Measured baseline under
      // the vitest-5 v8 method is now statements 97.88 / branches 87.62 /
      // functions 95.62 / lines 98.58 (81 tests). Thresholds are raised to sit
      // just under that baseline so any regression fails CI; they are never
      // auto-updated. (The vitest-2→5 re-base history is recorded in ADR-036.)
      thresholds: {
        lines: 95,
        statements: 95,
        branches: 85,
        functions: 90,
        autoUpdate: false,
      },
    },
  },
})
