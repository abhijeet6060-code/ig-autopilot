"""IG Autopilot: trends -> Claude -> images -> Instagram."""
import argparse
import os
import time
import traceback

import schedule

import config
import content
import db
import images
import infographic
import instagram
import publisher
import reels
import trends as trends_mod
import uploader


def _publish_carousel(paths, caption, url, title, out_dir, force_draft):
    if force_draft or not config.AUTO_POST:
        db.record(url, title, caption, None, "draft")
        print(f"[main] Draft saved to {out_dir} (AUTO_POST is off).")
        return
    try:
        urls = [uploader.upload(p) for p in paths]
        pub_res = publisher.publish_carousel(urls, caption, local_image_paths=paths)
        media_id = pub_res.get("instagram") or pub_res.get("facebook") or pub_res.get("linkedin") or pub_res.get("x")
    finally:
        uploader.cleanup()
    db.record(url, title, caption, media_id, "published")
    print(f"[main] Carousel finished publishing cycle: {title}")


def run_infographic(force_draft=False, theme_idx=None):
    """Evergreen marketing/AI infographic series (no trend input needed)."""
    data = content.generate_infographic(db.recent_titles("infographic:"))
    caption = content.infographic_caption(data)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    out_dir = os.path.join(config.OUTPUT_DIR, f"info_{stamp}")
    idx = theme_idx if theme_idx is not None else db.bump("palette_infographic")
    paths = infographic.render(data, config.HANDLE, out_dir, theme_idx=idx)
    with open(os.path.join(out_dir, "caption.txt"), "w", encoding="utf-8") as f:
        f.write(f"{caption}\n\nTopic: {data['topic']}\n")
    slug = "".join(c if c.isalnum() else "-" for c in data["topic"].lower())
    _publish_carousel(paths, caption, f"infographic:{slug}:{stamp}", data["topic"], out_dir, force_draft)


def pick_style(style):
    """'auto' alternates editorial (trend) and infographic posts, one after the other."""
    if style in ("editorial", "infographic"):
        return style
    return "infographic" if db.bump("post_style") % 2 else "editorial"


def run_once(force_draft=False, post_type="carousel", force=False, theme_idx=None, style=None):
    if not force and db.published_last_24h() >= config.MAX_POSTS_PER_DAY:
        print(f"[main] Daily post cap ({config.MAX_POSTS_PER_DAY}) reached, skipping. (Use --force to override)")
        return

    if post_type != "reel":
        style = pick_style(style or config.get("POST_STYLE", "auto"))
        print(f"[main] Carousel style: {style}")
        if style == "infographic":
            run_infographic(force_draft, theme_idx)
            return

    niches = [n.strip() for n in config.get("NICHES", "AI,business").split(",")]
    found = [t for t in trends_mod.collect(niches) if not db.seen(t.url)][:8]
    if not found:
        # Fallback to any recent trends if all are seen
        found = trends_mod.collect(niches)[:8]
    if not found:
        print("[main] No fresh trends found.")
        return
    print(f"[main] {len(found)} candidate trends, top: {found[0].title}")

    if post_type == "reel":
        reel_data = content.generate_reel_script(found)
        chosen = found[reel_data.get("chosen_index", 0)]
        caption = content.full_caption(reel_data, chosen.source)
        stamp = time.strftime("%Y%m%d_%H%M%S")
        out_dir = os.path.join(config.OUTPUT_DIR, f"reel_{stamp}")
        video_path = reels.render_reel(reel_data, config.HANDLE, out_dir)
        with open(os.path.join(out_dir, "caption.txt"), "w", encoding="utf-8") as f:
            f.write(f"{caption}\n\nStory: {chosen.title}\n{chosen.url}\n")

        if force_draft or not config.AUTO_POST:
            db.record(chosen.url, chosen.title, caption, None, "draft")
            print(f"[main] Reel draft saved to {out_dir} (AUTO_POST is off).")
            return

        try:
            video_url = uploader.upload(video_path)
            pub_res = publisher.publish_reel(video_url, caption, local_video_path=video_path)
            media_id = pub_res.get("instagram") or pub_res.get("facebook") or pub_res.get("linkedin")
        finally:
            uploader.cleanup()
        db.record(chosen.url, chosen.title, caption, media_id, "published")
        print(f"[main] Reel finished publishing cycle: {chosen.title}")
        return

    data = content.generate(found)
    if data.get("skip"):
        print("[main] LLM found nothing worth posting. Skipping.")
        return

    chosen = found[data["chosen_index"]]
    caption = content.full_caption(data, chosen.source)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    out_dir = os.path.join(config.OUTPUT_DIR, stamp)
    idx = theme_idx if theme_idx is not None else db.bump("palette_editorial")
    paths = images.render(data, chosen.source, config.HANDLE, out_dir, theme_idx=idx)
    with open(os.path.join(out_dir, "caption.txt"), "w", encoding="utf-8") as f:
        f.write(f"{caption}\n\nStory: {chosen.title}\n{chosen.url}\n")
    _publish_carousel(paths, caption, chosen.url, chosen.title, out_dir, force_draft)


def safe_run(force_draft=False, post_type="carousel", force=False, theme_idx=None, style=None):
    try:
        run_once(force_draft, post_type=post_type, force=force, theme_idx=theme_idx, style=style)
    except Exception:
        traceback.print_exc()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true", help="run a single cycle and exit")
    ap.add_argument("--dry-run", action="store_true", help="never post, only save a draft")
    ap.add_argument("--daemon", action="store_true", help="run on POST_TIMES forever")
    ap.add_argument("--reel", action="store_true", help="generate/publish a 9:16 vertical Reel instead of carousel")
    ap.add_argument("--force", action="store_true", help="force run even if daily post cap is reached")
    ap.add_argument("--theme", type=int, choices=[0, 1, 2, 3, 4, 5], default=None,
                    help="force palette (editorial: 0=Yellow 1=Azure 2=Coral 3=Grey 4=Lime 5=Lavender; "
                         "infographic: 0=Blue 1=Violet 2=Emerald 3=Coral); default rotates every post")
    ap.add_argument("--style", choices=["auto", "editorial", "infographic"], default=None,
                    help="carousel style (default: POST_STYLE env, else auto = alternate every post)")
    ap.add_argument("--type", choices=["carousel", "reel", "auto"], default=None,
                    help="override post type (default: carousel or config POST_TYPE)")
    args = ap.parse_args()

    chosen_type = "reel" if args.reel else (args.type or config.get("POST_TYPE", "carousel"))

    if args.daemon:
        times = config.POST_TIMES
        for idx, t in enumerate(times):
            schedule.every().day.at(t).do(safe_run, args.dry_run, chosen_type, args.force, args.theme, args.style)
        print(f"[main] Scheduled daily at {', '.join(times)} (server local time). Type={chosen_type}, AUTO_POST={config.AUTO_POST}")
        while True:
            schedule.run_pending()
            time.sleep(30)
    else:
        run_once(args.dry_run, post_type=chosen_type, force=args.force, theme_idx=args.theme, style=args.style)
