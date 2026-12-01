# Competitor & News Watcher

Daily digest of news and social mentions for people you track (default: Elon Musk, Jeremy Miner).

**Sources:** Fox News RSS, ABC News RSS, Google News (general + Instagram/TikTok/X mentions), and optionally X posts directly via the X API.

```bash
python3 watcher/watch.py            # writes watcher/digests/YYYY-MM-DD.md
python3 watcher/watch.py --stdout   # print instead
```

Edit `config.json` to add people, keywords, outlets or social sites.

## Notes on social media
- **X/Twitter:** set `X_BEARER_TOKEN` (requires a paid X API tier) to pull each person's latest posts directly.
- **Instagram / TikTok:** no public API for other people's accounts; mentions are found through Google News indexing. Direct monitoring would need a third-party service (e.g. Apify) with its own API key.
