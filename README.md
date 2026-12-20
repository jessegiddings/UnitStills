# jessegiddings.com

One-page portfolio for stills, BTS and EPK video, and on-camera hosting in film and television.

## How it's put together

| Path | What it is |
|---|---|
| `content/site.json` | All copy, captions, production order and credits |
| `content/videos.json` | Every video on the site (Vimeo, YouTube, Instagram), for the BTS & EPK Video and Hosting sections |
| `content/auto.json` | The automotive page at `/auto`: hero, intro, shoot groups (rows of one or two frames from `photos/auto/`), alt text, booking email |
| `photos/<folder>/` | Original images, one folder per production |
| `templates/` | Page template, styles and the lightbox script |
| `build.py` | Resizes photos to web-sized WebP and writes the finished site |
| `docs/` | The built site (generated; don't edit by hand) |

## Common edits

- **Swap in full-res originals:** replace the files in `photos/<folder>/`, then rebuild.
- **Add a production:** make a new `photos/<folder>/`, add an entry to `productions` in `content/site.json`, then rebuild. The first image (or the first one listed in `order`) is the cover.
- **Add a video:** replace a `PLACEHOLDER` entry in `content/videos.json` (or add one) and drop its poster still in `photos/video/`, then rebuild. Example:

  ```json
  {
    "group": "hosting",
    "title": "Red carpet live stream",
    "show": "Snowpiercer",
    "network": "TNT",
    "role": "Host",
    "url": "https://vimeo.com/123456789",
    "poster": "video/snowpiercer-red-carpet.jpg"
  }
  ```

  `group` is `video` (BTS & EPK Video grid), `social` (Social cuts row) or `hosting`. Entries with `"placeholder": true` are never shown, and a grid with no real entries is left off the page. Videos are never downloaded or re-hosted: the page shows your poster and loads the platform's own player only when someone presses play, with a "Watch on …" link if it can't load.
- **Change copy:** edit `content/site.json`, then rebuild.

## Build

```sh
pip install Pillow
python3 build.py
```

Preview with `python3 -m http.server -d docs` and open http://localhost:8000.

## Publish

GitHub Pages: Settings → Pages → Deploy from a branch → `main` / `docs`.
Any static host (Netlify, Vercel, Cloudflare Pages) also works with `docs` as the output folder and no build command.
