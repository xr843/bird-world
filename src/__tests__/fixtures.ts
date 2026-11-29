import type { Species, StationFeed } from '../data/types'
import fixture from '../data/__fixtures__/species.sample.json'

export const FIXTURE = fixture as Species[]

export function sampleFeed(now: Date): StationFeed {
  const today = new Date(now)
  today.setHours(7, 12, 0, 0)
  const earlier = new Date(now)
  earlier.setDate(earlier.getDate() - 2)
  earlier.setHours(16, 40, 0, 0)
  return {
    station: { name: '测试站', city: '上海', since: '2026-12-01', model: 'BirdNET 3.0' },
    generatedAt: now.toISOString(),
    detections: [
      { speciesId: 'pycnonotus-sinensis', sci: 'Pycnonotus sinensis', time: today.toISOString(), confidence: 0.93, review: 'auto' },
      { speciesId: 'turdus-mandarinus', sci: 'Turdus mandarinus', time: earlier.toISOString(), confidence: 0.71, review: 'confirmed' },
      { speciesId: 'not-in-guide', sci: 'Avis ignota', time: earlier.toISOString(), confidence: 0.8, review: 'confirmed' },
    ],
    speciesAccuracy: [
      { speciesId: 'pycnonotus-sinensis', confirmed: 23, rejected: 2 },
      { speciesId: 'turdus-mandarinus', confirmed: 0, rejected: 0 },
    ],
  }
}
