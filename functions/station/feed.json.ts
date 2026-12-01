import { handleGet, type EdgeContext } from '../../src/edge/stationFeed'

/** GET /station/feed.json —— KV 里的最新数据，空则回落静态演示数据。实现见 src/edge/stationFeed.ts */
export const onRequestGet = (ctx: EdgeContext): Promise<Response> => handleGet(ctx)
