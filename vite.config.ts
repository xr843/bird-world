// defineConfig 从 vitest/config 引：同一份配置里要写 test 块
import { defineConfig } from 'vitest/config'
import react from '@vitejs/plugin-react'
import { readFileSync } from 'node:fs'
import type { Plugin } from 'vite'

/**
 * 本地开发 / 预览时模拟线上的 GET /station/feed.json：线上由 Pages Function 返回 KV 数据，
 * KV 为空时回落 public/station/demo-feed.json。vite 没有 Functions，这里直接给演示数据，
 * 免得本地电台页永远是空状态。
 */
function demoFeed(): Plugin {
  // 注意必须是块体、不返回值：configureServer 返回函数会被 vite 当成「后置钩子」再调用一次
  const serve = (server: { middlewares: { use: (fn: (req: { url?: string }, res: import('node:http').ServerResponse, next: () => void) => void) => unknown } }): void => {
    server.middlewares.use((req, res, next) => {
      if (req.url?.split('?')[0] !== '/station/feed.json') return next()
      try {
        const body = readFileSync(new URL('./public/station/demo-feed.json', import.meta.url))
        res.setHeader('content-type', 'application/json; charset=utf-8')
        res.end(body)
      } catch {
        next()
      }
    })
  }
  return { name: 'bw-demo-feed', configureServer: serve, configurePreviewServer: serve }
}

export default defineConfig({
  plugins: [react(), demoFeed()],
  // 4173 / 5178 被其他项目占用
  server: { port: 5188, host: true },
  preview: { port: 5189 },
  test: {
    // 只收 src/ 下的测试（并行 agent 的 worktree 会带整份 src 副本，默认 glob 会串扰）
    include: ['src/**/*.{test,spec}.{ts,tsx}'],
    setupFiles: ['./src/test-setup.ts'],
  },
})
