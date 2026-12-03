import { useState } from 'react'

/**
 * Aram workbench shell (Phase 5 foundation). RTL Persian UI; the full
 * statement/mapping/drill-down screens are built on this scaffold in Phase 5.
 */
export default function App() {
  const [count, setCount] = useState(0)
  return (
    <main dir="rtl" lang="fa" className="app">
      <h1>آرام — میز کار صورت‌های مالی</h1>
      <p>نسخهٔ پایهٔ رابط کاربری (فاز ۵)</p>
      <button type="button" onClick={() => setCount((c) => c + 1)}>
        شمارش: {count}
      </button>
    </main>
  )
}
