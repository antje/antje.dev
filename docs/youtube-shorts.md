# Arithmetically Intense on antje.dev

## Adding episodes

Add a public, embeddable Short from [@antje-barth](https://www.youtube.com/@antje-barth/shorts) to [Arithmetically Intense in 100 Seconds](https://www.youtube.com/playlist?list=PLVpiBDI1Ti5A). The playlist selects episodes. Keep long-form videos in the other playlists.

The [scheduled workflow](../.github/workflows/sync-shorts.yml) runs on `main` every four hours at 17 minutes past the hour, UTC. It can also be run manually from GitHub Actions. It reads the [public playlist feed](https://www.youtube.com/feeds/videos.xml?playlist_id=PLVpiBDI1Ti5A) without an API key. The feed lists recent items and can lag behind YouTube Studio.

- [The sync script](../scripts/sync_shorts.py) saves the four newest distinct episodes available in the feed by publication date. One video gets a featured layout. Two to four get a row that scrolls horizontally on smaller screens.
- New cards use the first line of prose, up to three topic hashtags and an optional Gimlet Labs blog link from the description. Use `CURATED` in the script for custom copy, tags or another trusted article. The episode duration comes from the feed or public Short page when available.
- If the feed is empty, malformed or unavailable, the last successful [snapshot](../assets/shorts.json) stays in place. Removing the last episode from the playlist therefore requires a deliberate website update to remove the section.
- The workflow commits changes only to `assets/shorts.json`. [GitHub Pages skips automatic builds for pushes made by the workflow token](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site), so the workflow [requests a build](https://docs.github.com/en/rest/pages/pages#request-a-github-pages-build) after pushing. A later run retries if that sync commit is still the tip of `main` and has no successful build.

## Local checks

Run from the repository root with Python 3.9 or newer. The first command uses fixtures. The second refreshes the local JSON using YouTube.

```sh
python3 -m unittest discover -s scripts -v
python3 scripts/sync_shorts.py
python3 -m http.server 4267 --bind 127.0.0.1
```

Open [the local Shorts section](http://127.0.0.1:4267/#shorts) over HTTP so the page can fetch the JSON and send a referrer to the [YouTube player](https://developers.google.com/youtube/terms/required-minimum-functionality). The [privacy-enhanced player](https://support.google.com/youtube/answer/171780?hl=en) loads on activation. Check the real video, the article link, and both themes.

The optional browser test requires Node.js and Playwright. In another terminal, with the local server running, use the following commands. The test supplies one- and two-episode fixtures and blocks external requests.

```sh
npm install --no-save --package-lock=false playwright@1.59.1
npx playwright install chromium
node scripts/test_media.cjs
```
