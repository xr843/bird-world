// defineConfig 从 vitest/config 引：同一份配置里要写 test 块
import { defineConfig } from 'vitest/config'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  // 4173 / 5178 被其他项目占用
  server: { port: 5188, host: true },
  preview: { port: 5189 },
  test: {
    // 只收 src/ 下的测试（并行 agent 的 worktree 会带整份 src 副本，默认 glob 会串扰）
    include: ['src/**/*.{test,spec}.{ts,tsx}'],
    setupFiles: ['./src/test-setup.ts'],
  },
})
