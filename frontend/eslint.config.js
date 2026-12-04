import js from '@eslint/js'
import globals from 'globals'
import reactHooks from 'eslint-plugin-react-hooks'
import tseslint from 'typescript-eslint'

export default tseslint.config(
  { ignores: ['dist', 'node_modules', 'playwright-report', 'test-results', 'coverage'] },
  {
    extends: [js.configs.recommended, ...tseslint.configs.recommended],
    files: ['**/*.{ts,tsx}'],
    languageOptions: {
      ecmaVersion: 2022,
      globals: { ...globals.browser, ...globals.node },
    },
    plugins: { 'react-hooks': reactHooks },
    rules: {
      // eslint-plugin-react-hooks 7's `recommended` now bundles the React
      // Compiler rules (set-state-in-effect, purity, immutability, refs, …).
      // The repo's lint gate has always been the two classic correctness rules
      // (the v5 `recommended` set). Preserve that exact gate across the 5→7
      // bump; adopting the compiler suite is a separate, deliberate code-quality
      // task (it flags valid async data-loading effects), not part of this
      // dependency upgrade. exhaustive-deps stays a warning as before.
      'react-hooks/rules-of-hooks': 'error',
      'react-hooks/exhaustive-deps': 'warn',
    },
  },
)
