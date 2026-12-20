#!/usr/bin/env python3
"""Build jessegiddings.com into docs/.

Reads content/site.json and the originals in photos/<folder>/, writes
web-sized WebP images to docs/img/ and renders docs/index.html from
templates/index.html.

Adding or swapping a production never needs a code change: drop the
files into photos/<folder>/ and list the folder in content/site.json.
Images in a folder appear in filename order unless "order" names some
to go first; the first image is the production's cover.

    pip install Pillow
    python3 build.py
"""
import html
import json
import re
import shutil
from pathlib import Path

from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent
PHOTOS = ROOT / "photos"
OUT = ROOT / "docs"
IMG_OUT = OUT / "img"
WIDTHS = (480, 960, 1600, 2400)
QUALITY = 80
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff"}

esc = html.escape


def slug(name):
    return Path(name).stem.replace(" ", "-")


def render_image(folder, file):
    """Write resized WebP copies of one original and return its metadata."""
    src = PHOTOS / folder / file
    if not src.exists():
        raise SystemExit(f"Missing image: {src}")
    dest_dir = IMG_OUT / folder
    dest_dir.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        w, h = im.size
        sources = []
        for target in WIDTHS:
            if target > w and sources:
                break
            tw = min(target, w)
            out = dest_dir / f"{slug(file)}-{tw}.webp"
            if not out.exists() or out.stat().st_mtime < src.stat().st_mtime:
                im.resize((tw, round(h * tw / w)), Image.LANCZOS).save(
                    out, "WEBP", quality=QUALITY, method=6)
            sources.append((f"img/{folder}/{out.name}", tw))
    return {"w": w, "h": h, "sources": sources}


def folder_files(folder, order=()):
    files = sorted(p.name for p in (PHOTOS / folder).iterdir()
                   if p.suffix.lower() in IMAGE_EXTS)
    first = [f for f in order if f in files]
    return first + [f for f in files if f not in first]


def img_tag(meta, alt, sizes, eager=False, cls=""):
    srcset = ", ".join(f"{src} {w}w" for src, w in meta["sources"])
    default = meta["sources"][min(1, len(meta["sources"]) - 1)][0]
    loading = 'fetchpriority="high"' if eager else 'loading="lazy" decoding="async"'
    cls = f' class="{cls}"' if cls else ""
    return (f'<img{cls} src="{default}" srcset="{srcset}" sizes="{sizes}" '
            f'width="{meta["w"]}" height="{meta["h"]}" alt="{esc(alt)}" {loading}>')


def lightbox_attrs(meta, group, alt, caption):
    """Data the lightbox reads: the largest file plus a mid size for phones."""
    big = meta["sources"][-1][0]
    mid = meta["sources"][min(2, len(meta["sources"]) - 1)][0]
    return (f'href="{big}" data-mid="{mid}" data-group="{esc(group)}" '
            f'data-alt="{esc(alt)}" data-caption="{esc(caption)}"')


def join(*parts):
    return " · ".join(p for p in parts if p)


def meta_line(*parts):
    return esc(join(*parts))


def card(folder, files, title, sub, alt, captions=None, alts=None, cover_class=""):
    """A production cover; the rest of the folder rides along for the lightbox."""
    captions, alts = captions or {}, alts or {}
    links = []
    for i, f in enumerate(files):
        meta = render_image(folder, f)
        a = alts.get(f) or alt
        cap = captions.get(f) or join(title, sub)
        attrs = lightbox_attrs(meta, folder, a, cap)
        if i == 0:
            cover = img_tag(meta, a, "(max-width: 640px) 100vw, (max-width: 1100px) 50vw, 33vw",
                            cls=cover_class)
            count = f'<span class="count">{len(files)} images</span>' if len(files) > 1 else ""
            links.append(
                f'<a class="card" {attrs}>{cover}<span class="card-info">'
                f'<span class="card-title">{esc(title)}</span>'
                f'<span class="card-sub">{esc(sub)}</span>{count}</span></a>')
        else:
            links.append(f'<a class="more" hidden {attrs}></a>')
    return f'<li>{"".join(links)}</li>'


def tile(meta, group, alt, caption=""):
    """A tile in a justified row; its flex share follows its aspect ratio."""
    ratio = meta["w"] / meta["h"]
    cap = f"<figcaption>{esc(caption)}</figcaption>" if caption else ""
    return (f'<figure class="tile" style="--r:{ratio:.4f}">'
            f'<a {lightbox_attrs(meta, group, alt, caption or alt)}>'
            f'{img_tag(meta, alt, "(max-width: 640px) 100vw, 50vw")}</a>{cap}</figure>')


# Videos. Nothing from the platform loads until a visitor presses play;
# site.js then swaps in the official player inside the lightbox.

PLATFORM_NAMES = {"instagram": "Instagram", "youtube": "YouTube", "vimeo": "Vimeo",
                  "drive": "Google Drive", "facebook": "Facebook", "x": "X"}
FORMATS = {"9:16": "9 / 16", "4:5": "4 / 5", "1:1": "1 / 1", "16:9": "16 / 9"}


def clip_source(url, platform=None):
    """Return (platform, canonical URL, embed id, default format) for a video URL."""
    url = url.strip()
    host = re.sub(r"^www\.|^m\.|^player\.", "", re.match(r"https?://([^/]+)", url).group(1).lower())
    platform = platform or {
        "instagram.com": "instagram", "youtube.com": "youtube", "youtu.be": "youtube",
        "vimeo.com": "vimeo", "drive.google.com": "drive", "facebook.com": "facebook", "fb.watch": "facebook",
        "x.com": "x", "twitter.com": "x",
    }.get(host)
    if platform == "instagram":
        # Profile-style links (/user/reel/CODE/) and tracking params confuse embed.js.
        m = re.search(r"/(p|reel|reels|tv)/([\w-]+)", url)
        if not m:
            raise SystemExit(f"Can't read Instagram post code from {url}")
        kind = "reel" if m.group(1) in ("reel", "reels") else m.group(1)
        return platform, f"https://www.instagram.com/{kind}/{m.group(2)}/", m.group(2), \
            "9:16" if kind in ("reel", "tv") else "4:5"
    if platform == "youtube":
        m = re.search(r"(?:youtu\.be/|v=|/shorts/|/embed/|/live/)([\w-]{11})", url)
        if not m:
            raise SystemExit(f"Can't read YouTube video id from {url}")
        return platform, url, m.group(1), "9:16" if "/shorts/" in url else "16:9"
    if platform == "vimeo":
        # vimeo.com/ID, vimeo.com/ID/HASH (unlisted) or player.vimeo.com/video/ID?h=HASH
        m = re.search(r"vimeo\.com/(?:video/)?(\d+)(?:/([0-9a-f]+))?", url)
        if not m:
            raise SystemExit(f"Can't read Vimeo video id from {url}")
        h = m.group(2) or (re.search(r"[?&]h=([0-9a-f]+)", url) or [None, None])[1]
        return platform, url, m.group(1) + (f"?h={h}" if h else ""), "16:9"
    if platform == "drive":
        # A file shared as "anyone with the link"; Drive's own preview player plays it.
        m = re.search(r"/file/d/([\w-]+)", url) or re.search(r"[?&]id=([\w-]+)", url)
        if not m:
            raise SystemExit(f"Can't read Google Drive file id from {url}")
        return platform, f"https://drive.google.com/file/d/{m.group(1)}/view", m.group(1), "16:9"
    if platform in ("facebook", "x"):
        return platform, url.split("?")[0] if platform == "x" else url, "", \
            "9:16" if "/reel" in url else "16:9"
    raise SystemExit(f"Unsupported video platform for {url}")


def load_videos():
    """Real (non-placeholder) entries from content/videos.json, grouped and newest first."""
    data = json.loads((ROOT / "content" / "videos.json").read_text())
    groups = {}
    for v in data.get("videos", []):
        if v.get("placeholder"):
            continue
        platform, url, embed_id, fmt = clip_source(v["url"], v.get("platform"))
        groups.setdefault(v["group"], []).append(
            {**v, "platform": platform, "url": url, "embed_id": embed_id,
             "format": v.get("format") or fmt})
    for videos in groups.values():
        videos.sort(key=lambda v: v.get("posted", ""), reverse=True)
    return groups


def video_tile(v, group):
    name = PLATFORM_NAMES[v["platform"]]
    poster_path = PHOTOS / v.get("poster", "")
    if v.get("poster") and poster_path.is_file():
        meta = render_image(poster_path.parent.relative_to(PHOTOS).as_posix(), poster_path.name)
        thumb = img_tag(meta, "", "(max-width: 640px) 100vw, (max-width: 1100px) 50vw, 33vw")
    else:
        if v.get("poster"):
            print(f"  note: no poster yet at photos/{v['poster']}; showing a placeholder")
        thumb = (f'<span class="clip-ph" aria-hidden="true"><span>{esc(v.get("show") or v["title"])}</span>'
                 f'<span>{esc(v.get("network", ""))}</span></span>')
    caption = join(v["title"], v.get("network"))
    credit = v.get("credit") or join(v.get("role"), v.get("show"), v.get("network"))
    return (
        f'<li class="clip" style="--ar: {FORMATS.get(v["format"], "16 / 9")}">'
        f'<button type="button" class="clip-play" aria-label="{esc("Play " + caption)}" '
        f'data-group="{esc(group)}" data-platform="{v["platform"]}" data-platform-name="{name}" '
        f'data-url="{esc(v["url"])}" data-embed-id="{esc(v["embed_id"])}" '
        f'data-format="{esc(v["format"])}" data-caption="{esc(caption)}" data-credit="{esc(credit)}">'
        f'{thumb}<span class="play" aria-hidden="true"></span>'
        f'<span class="clip-platform" aria-hidden="true">{name}</span></button>'
        f'<p class="clip-credit">{esc(credit)}</p></li>')


def video_grid(videos, group, title=""):
    """A grid of video tiles, or nothing at all when there are no real videos."""
    if not videos:
        return ""
    heading = f'<h3 class="label">{esc(title)}</h3>' if title else ""
    tiles = "".join(video_tile(v, group) for v in videos)
    return f'<div class="video-block">{heading}<ul class="clip-grid video-grid">{tiles}</ul></div>'


def build():
    site = json.loads((ROOT / "content" / "site.json").read_text())
    if IMG_OUT.exists():
        # Drop resized copies whose originals were removed.
        keep = {(p.parent.name, slug(p.name)) for p in PHOTOS.glob("*/*")}
        for f in IMG_OUT.glob("*/*.webp"):
            if (f.parent.name, f.stem.rsplit("-", 1)[0]) not in keep:
                f.unlink()

    hero = site["hero"]
    hero_meta = render_image(hero["folder"], hero["file"])
    hero_img = img_tag(hero_meta, hero["caption"], "100vw", eager=True)
    if hero.get("focus"):  # which part of the frame stays in view when the hero is cropped
        hero_img = hero_img.replace("<img ", f'<img style="--focus: {esc(hero["focus"])}" ', 1)

    # Link-preview image: a JPEG at the size social sites expect (some skip WebP).
    OUT.mkdir(exist_ok=True)
    with Image.open(PHOTOS / hero["folder"] / hero["file"]) as im:
        fx, fy = (float(v.strip("%")) / 100 for v in hero.get("focus", "50% 50%").split())
        ImageOps.fit(ImageOps.exif_transpose(im).convert("RGB"), (1200, 630), Image.LANCZOS,
                     centering=(fx, fy)).save(OUT / "og.jpg", quality=85)

    strip = "".join(f"<li>{esc(n)}</li>" for n in site["credits_strip"])

    cards = []
    for p in site["productions"]:
        files = folder_files(p["folder"], p.get("order", [])) if p.get("folder") else []
        if not files:  # e.g. a credit with no stills yet
            continue
        title = p["title"] + (f" ({p['detail']})" if p.get("detail") else "")
        sub = join(p.get("network"), p.get("location"))
        cards.append(card(p["folder"], files, p["title"], sub, join(title, p.get("network")),
                          p.get("captions"), cover_class="top0" if p.get("cover_top") else ""))
    pk = site["portraits"]
    cards.append(card(pk["folder"], folder_files(pk["folder"], pk.get("order", [])),
                      pk["title"], "Portrait sessions and key art", pk["title"],
                      pk.get("captions"), cover_class="top"))

    mw = site.get("more_work")
    more = ""
    if mw:
        small = []
        for p in mw["productions"]:
            files = folder_files(p["folder"], p.get("order", []))[:p.get("limit")]
            sub = p.get("network", "")
            small.append(card(p["folder"], files, p["title"], sub,
                              join(p["title"], p.get("network"))))
        more = (f'<div class="more-work"><h3 class="label">{esc(mw["title"])}</h3>'
                f'<p class="note">{esc(mw["note"])}</p>'
                f'<ul class="cards small">{"".join(small)}</ul></div>')

    cp = site.get("campaign")
    campaign = ""
    if cp and cp.get("images"):
        tiles = "".join(tile(render_image(cp["folder"], i["file"]), "campaign",
                             i.get("alt") or i.get("caption", ""), i.get("caption", ""))
                        for i in cp["images"])
        intro = f'<p class="note">{esc(cp["intro"])}</p>' if cp.get("intro") else ""
        campaign = (f'<div class="campaign"><h3 class="label">{esc(cp["title"])}</h3>{intro}'
                    f'<div class="rows">{tiles}</div></div>')

    services = "".join(
        f'<li class="service"><h3>{esc(i["title"])}</h3><p>{esc(i["text"])}</p>'
        f'<a href="{esc(i["link"])}">{esc(i["link_text"])}</a></li>'
        for i in site["services"]["items"])

    videos = load_videos()
    bts = site["bts"]
    hosting = site["hosting"]
    hosting_list = "".join(f"<li>{esc(i)}</li>" for i in hosting["list"])
    bts_tiles = "".join(tile(render_image(i["folder"], i["file"]), "bts", i["caption"], i["caption"])
                        for i in bts["images"])

    nt = site["network_tests"]
    nt_tiles = "".join(tile(render_image(i["folder"], i["file"]), "tests",
                            i.get("caption", "Network test"), i.get("caption", ""))
                       for i in nt["images"])
    nt_gallery = f'<div class="rows">{nt_tiles}</div>' if nt_tiles else ""

    a = site["assignment"]
    items = a["images"] or [{"file": f} for f in folder_files(a["folder"])]
    assignment = '<div class="rows">' + "".join(
        tile(render_image(a["folder"], i["file"]), "assignment",
             i.get("alt") or i.get("caption") or "On assignment", i.get("caption", ""))
        for i in items) + "</div>"

    credits = []
    for group in site["credits"]:
        rows = "".join(f'<li>{esc(show)}</li>' for show in group["shows"])
        credits.append(f'<section><h3 class="label">{esc(group["network"])}</h3><ul>{rows}</ul></section>')

    tpl = (ROOT / "templates" / "index.html").read_text()
    values = {
        "NAME": esc(site["name"]),
        "PAGE_TITLE": esc(site["page_title"]),
        "TAGLINE": esc(site["tagline"]),
        "HERO_SUB": esc(site["hero_sub"]),
        "DESCRIPTION": esc(site["description"]),
        "SITE_URL": esc(site["site_url"]),
        "SERVICES_TITLE": esc(site["services"]["title"]),
        "SERVICES": services,
        "HERO_IMG": hero_img,
        "HERO_CAPTION": esc(hero["caption"]),
        "OG_IMAGE": f'{site["site_url"]}/og.jpg',
        "CREDITS_STRIP": strip,
        "WORK_INTRO": esc(site["work_intro"]),
        "CARDS": "".join(cards),
        "CAMPAIGN": campaign,
        "MORE_WORK": more,
        "BTS_TITLE": esc(bts["title"]),
        "BTS_INTRO": esc(bts["intro"]),
        "VIDEO_GRID": video_grid(videos.get("video"), "video"),
        "SOCIAL_GRID": video_grid(videos.get("social"), "social", bts["social_title"]),
        "BTS_STILLS_TITLE": esc(bts["stills_title"]),
        "BTS_TILES": bts_tiles,
        "HOSTING_TITLE": esc(hosting["title"]),
        "HOSTING_INTRO": esc(hosting["intro"]),
        "HOSTING_GRID": video_grid(videos.get("hosting"), "hosting"),
        "HOSTING_LIST_TITLE": esc(hosting["list_title"]),
        "HOSTING_LIST": hosting_list,
        "NT_TEXT": esc(nt["text"]),
        "NT_GALLERY": nt_gallery,
        "ASSIGNMENT_INTRO": esc(a["intro"]),
        "ASSIGNMENT": assignment,
        "CREDITS": "".join(credits),
        "ABOUT": esc(site["about"]),
        "CONTACT_HEADING": esc(site["contact"]["heading"]),
        "CONTACT_NOTE": esc(site["contact"]["note"]),
        "EMAIL": esc(site["email"]),
        "INSTAGRAM": esc(site["instagram"]),
        "JSON_LD": json_ld(site),
    }
    for key, val in values.items():
        tpl = tpl.replace("{{" + key + "}}", val)
    OUT.mkdir(exist_ok=True)
    (OUT / "index.html").write_text(tpl)
    for asset in ("styles.css", "site.js"):
        shutil.copy(ROOT / "templates" / asset, OUT / asset)
    (OUT / ".nojekyll").touch()
    url = site["site_url"]
    (OUT / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {url}/sitemap.xml\n")
    (OUT / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f'  <url><loc>{url}/</loc></url>\n'
        f'  <url><loc>{url}/auto</loc></url>\n</urlset>\n')
    build_auto(site)
    print(f"Built {OUT / 'index.html'}")


def json_ld(site):
    """Structured data so search engines know who the page is about."""
    url = site["site_url"]
    data = {
        "@context": "https://schema.org",
        "@type": "Person",
        "name": site["name"],
        "url": url + "/",
        "email": "mailto:" + site["email"],
        "jobTitle": ["Unit Stills Photographer", "BTS and EPK Video Producer", "On-Camera Host"],
        "description": site["description"],
        "knowsAbout": ["Unit stills photography", "Behind-the-scenes photography",
                       "EPK video production", "Key art", "On-camera hosting",
                       "Film and television"],
        "image": url + "/og.jpg",
        "sameAs": ["https://www.instagram.com/" + site["instagram"].lstrip("@") + "/"],
    }
    text = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    return f'<script type="application/ld+json">{text}</script>'


def rooted(markup):
    """Point image paths at the site root, for pages that live below it."""
    return re.sub(r'(?<=["\s,])img/', "/img/", markup)


def build_auto(site):
    """The automotive page at /auto, from content/auto.json and photos/auto/."""
    a = json.loads((ROOT / "content" / "auto.json").read_text())
    folder, url = a["folder"], site["site_url"] + a["path"]
    out = OUT / a["path"].strip("/")
    out.mkdir(parents=True, exist_ok=True)

    hero = a["hero"]
    hm = render_image(folder, hero["file"])
    # On a portrait phone the landscape hero is cropped to fill the screen, so it
    # is drawn much wider than the viewport; ask for a file that stays sharp.
    hero_sizes = "(orientation: portrait) 160vh, 100vw"
    hero_img = img_tag(hm, hero["alt"], hero_sizes, eager=True).replace(
        "<img ", f'<img style="--focus: {esc(hero["focus"])}" ', 1)
    preload = (f'<link rel="preload" as="image" href="/{hm["sources"][1][0]}" '
               f'imagesrcset="{", ".join(f"/{s} {w}w" for s, w in hm["sources"])}" imagesizes="{hero_sizes}">')
    with Image.open(PHOTOS / folder / hero["file"]) as im:
        fx, fy = (float(v.strip("%")) / 100 for v in hero["focus"].split())
        ImageOps.fit(ImageOps.exif_transpose(im).convert("RGB"), (1200, 630), Image.LANCZOS,
                     centering=(fx, fy)).save(out / "og.jpg", quality=85)

    intro = "".join(f"<p>{esc(t)}</p>" for t in a["intro"])
    if a.get("credential"):
        intro += f'<p class="auto-cred">{esc(a["credential"])}</p>'
    intro += f'<p class="auto-host">{esc(a["host_line"])}</p>'

    groups = []
    for g in a["groups"]:
        rows = []
        for row in g["rows"]:
            figs = []
            for f in row:
                meta = render_image(folder, f)
                alt = a["alts"][f]
                sizes = "100vw" if len(row) == 1 else "(max-width: 640px) 100vw, 50vw"
                figs.append(
                    f'<figure class="auto-shot" style="--r:{meta["w"] / meta["h"]:.4f}">'
                    f'<a {lightbox_attrs(meta, "auto", alt, join(g["title"], alt))}>'
                    f'{img_tag(meta, alt, sizes)}</a></figure>')
            rows.append(f'<div class="auto-row{" two" if len(row) > 1 else ""}">{"".join(figs)}</div>')
        groups.append(f'<section class="auto-group"><div class="auto-group-head"><h2>{esc(g["title"])}</h2>'
                      f'<p>{esc(g["caption"])}</p></div>{"".join(rows)}</section>')

    mailto = f'mailto:{a["email"]}?subject={a["subject"].replace(" ", "%20")}'
    values = {
        "TITLE": esc(a["title"]), "DESCRIPTION": esc(a["description"]), "URL": esc(url),
        "OG_IMAGE": f"{url}/og.jpg", "NAME": esc(site["name"]), "HERO_PRELOAD": preload,
        "HERO_IMG": rooted(hero_img), "INTRO": intro, "GROUPS": rooted("".join(groups)),
        "MAILTO": esc(mailto), "INSTAGRAM": esc(a["instagram"]),
    }
    tpl = (ROOT / "templates" / "auto.html").read_text()
    for key, val in values.items():
        tpl = tpl.replace("{{" + key + "}}", val)
    (out / "index.html").write_text(tpl)


if __name__ == "__main__":
    build()
