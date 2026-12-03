# bird-world

**English** · [简体中文](README.zh-CN.md)

A Chinese field guide to common birds, plus a 24/7 window bird-song station whose AI detections are **human-reviewed before they go public**.

**Live: https://bird-world.pages.dev**

![Home — the plate wall of 78 species](docs/screenshots/home-desktop.jpg)

## Why

Running a microphone outside a window and letting AI identify birds around the clock is a solved problem in open source ([BirdNET-Go](https://github.com/tphakala/birdnet-go) + [Birdsong](https://github.com/dopeytree/birdsong)). bird-world builds on that stack and adds what Chinese-speaking users are missing:

- **Verifiable.** AI detections go into a review queue first. Rare species always need a human to confirm them, and the public page shows each species' measured accuracy at this station — a single false positive never ends up as the headline bird.
- **Chinese.** Simplified Chinese names, cross-checked against the China Bird Report checklist and BirdNET's own Chinese labels (which are Traditional Chinese and partly still English). See [the cross-check report](pipeline/reports/name_crosscheck.md).
- **Useful without a station.** The field guide works for anyone: 18th–19th-century plates, real recordings, and when each bird is most often recorded in China.
- **No AI-generated art.** Only public-domain or CC-licensed historical plates (e.g. John Gould's *The Birds of Asia*). If no plate is found, the card says so.

## What's in it

| | |
|---|---|
| Species | 78 common birds of East and South China |
| Plates | 65 species, every plate checked against the species name printed on it, with full attribution |
| Recordings | 221 clips from iNaturalist; **every clip is verified by BirdNET 3.0 to contain the target species** |
| Introductions | 3–5 sentences per species, **every sentence cites a source** a reader can open |
| Seasonality | Monthly distribution of research-grade observations in China |
| Station | Review desk, auto-release rules, and an upload channel that rejects coordinates and audio |

![Species page — plate, introduction with citations, recordings](docs/screenshots/species-desktop.jpg)

## How accurate is the AI on Chinese birds?

Measured on 88 community-verified recordings of 19 common birds in China (first answer correct, with the location filter on):

| Model | Accuracy |
|---|---|
| BirdNET 2.4 (BirdNET-Go's default) | 64% |
| BirdNET 3.0 | 82% |
| **BirdNET+ 3.0.1 (used by the station)** | **83%** |

About a third of the recordings also trigger a second species with ≥ 0.5 confidence, which is why human review is built in. Real window recordings will be harder than these close-up clips. Method, per-species results and limitations: [eval/README.md](eval/README.md).

## How the station works

```
microphone outside the window → USB sound card → Raspberry Pi 5 (indoors)
  → BirdNET-Go (BirdNET+ 3.0.1 + location filter + human-voice filter)
  → review desk (confident & locally common → auto-release; everything else → human review)
  → upload reviewed records to the website (no audio, location at city level only)
```

- Recognition runs entirely on the Raspberry Pi; it keeps working offline and catches up when the network returns.
- Clips containing human speech are discarded. The public site never publishes audio from the station.
- The station has been live since 3 December 2026: the station page shows real detections from the window microphone, each either confirmed by a human or auto-released under the rule above, plus each species' measured accuracy at this station.

![Station page](docs/screenshots/station-desktop.jpg)

## Repository layout

| Path | What |
|---|---|
| `src/`, `functions/` | Website (Vite + React + TypeScript) and Cloudflare Pages Functions (station upload/readout) |
| `pipeline/` | Data pipeline: names, plates, recordings, seasonality, introductions — see [pipeline/README.md](pipeline/README.md) |
| `station/` | BirdNET-Go setup, review desk, Raspberry Pi one-command deploy, recommended hardware — see [station/README.md](station/README.md) |
| `eval/` | Accuracy measurements |
| `docs/` | Design notes and screenshots |

## Run it locally

```bash
npm install
npm run dev      # http://localhost:5173
npm test
npm run build
```

The data pipeline (`pipeline/`) and the review desk (`station/`) are Python projects managed with [uv](https://github.com/astral-sh/uv); see their READMEs.

## Credits

- [BirdNET](https://birdnet.cornell.edu/) — K. Lisa Yang Center for Conservation Bioacoustics at the Cornell Lab of Ornithology and Chemnitz University of Technology
- [BirdNET-Go](https://github.com/tphakala/birdnet-go), [Birdsong](https://github.com/dopeytree/birdsong), [Fugleramme](https://github.com/arnegiacomo/fugleramme)
- The "飞鸟电台 @ AI Hacker House" project, which inspired this one
- Recordings by [iNaturalist](https://www.inaturalist.org/) contributors; introductions drawn from Wikipedia and eBird — every item is attributed in [NOTICE-media.md](NOTICE-media.md) or on its page

Introductions are drafted by AI from the cited sources and have not been reviewed by an ornithologist. Corrections are welcome as issues.

## License

Code is MIT-licensed. Plates, recordings and other third-party material keep their original licenses, listed per item.
