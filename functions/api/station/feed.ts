import { handlePost, type EdgeContext } from '../../../src/edge/stationFeed'

/** POST /api/station/feed —— 监测站推送最新数据。实现与校验见 src/edge/stationFeed.ts */
export const onRequestPost = (ctx: EdgeContext): Promise<Response> => handlePost(ctx)

/** 其他方法一律 405，免得 GET 落到 SPA 首页上被误当成「端点存在且返回了 HTML」 */
export const onRequestGet = (): Response => new Response(null, { status: 405, headers: { allow: 'POST' } })
