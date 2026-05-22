import csv
import json
import logging
import random
import time
from datetime import datetime
from urllib.parse import quote_plus

from config import (
    BLOCKED_RESOURCE_TYPES,
    BROWSER_ARGS,
    CHROME_CHANNEL,
    CHROME_PROFILE_PATH,
    COMBO_TIME_LIMIT,
    CSV_ENCODING,
    CSV_ERRORS,
    DATE_FORMAT,
    FEED_STALL_LIMIT,
    KEYWORDS,
    LOG_FILE_PREFIX,
    LOG_FORMAT,
    LOGS_DIR,
    MAX_PAGES_PER_COMBO,
    PAGE_DELAY_MAX,
    PAGE_DELAY_MIN,
    PHASE1_DONE,
    POSTS_CSV,
    REDDIT_BASE_URL,
    SEARCH_LIMIT,
    SELF_TEXT_PREVIEW_LENGTH,
    SORT_MODES,
    SUBREDDITS,
    TARGET_POSTS,
    TIMESTAMP_FORMAT,
)

POSTS_COLUMNS = [
    "id",
    "subreddit",
    "title",
    "selftext_preview",
    "score",
    "upvote_ratio",
    "num_comments",
    "author",
    "author_flair",
    "post_flair",
    "is_self",
    "domain",
    "url",
    "permalink",
    "thumbnail_url",
    "has_media",
    "created_date",
    "created_utc",
    "awards_count",
    "keyword",
    "sort_mode",
    "comments_scraped",
    "collected_at",
]

REDDIT_REQUEST_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json",
}


def setup_logging():
    logger = logging.getLogger("plaindraft.phase1")
    logger.setLevel(logging.INFO)
    logger.propagate = False

    if logger.handlers:
        return logger

    today = datetime.utcnow().strftime(DATE_FORMAT)
    log_path = LOGS_DIR / f"{LOG_FILE_PREFIX}_{today}.log"
    formatter = logging.Formatter(LOG_FORMAT)

    file_handler = logging.FileHandler(
        log_path, encoding=CSV_ENCODING, errors=CSV_ERRORS
    )
    file_handler.setLevel(logging.INFO)
    file_handler.setFormatter(formatter)

    stream_handler = logging.StreamHandler()
    stream_handler.setLevel(logging.INFO)
    stream_handler.setFormatter(formatter)

    logger.addHandler(file_handler)
    logger.addHandler(stream_handler)
    return logger


def append_to_csv(path, rows, columns):
    if not rows:
        return

    write_header = not path.exists() or path.stat().st_size == 0
    with open(
        path,
        "a",
        newline="",
        encoding=CSV_ENCODING,
        errors=CSV_ERRORS,
    ) as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=columns, extrasaction="ignore")
        if write_header:
            writer.writeheader()
        writer.writerows(rows)


def load_completed_combos():
    if not PHASE1_DONE.exists():
        return set()

    with open(PHASE1_DONE, "r", encoding=CSV_ENCODING, errors=CSV_ERRORS) as infile:
        return {line.strip() for line in infile if line.strip()}


def append_completed_combo(combo_key):
    with open(PHASE1_DONE, "a", encoding=CSV_ENCODING, errors=CSV_ERRORS) as outfile:
        outfile.write(f"{combo_key}\n")


def load_seen_ids():
    if not POSTS_CSV.exists():
        return set()

    seen_ids = set()
    with open(
        POSTS_CSV,
        "r",
        newline="",
        encoding=CSV_ENCODING,
        errors=CSV_ERRORS,
    ) as csvfile:
        reader = csv.DictReader(csvfile)
        for row in reader:
            post_id = row.get("id")
            if post_id:
                seen_ids.add(post_id)
    return seen_ids


def parse_post(child, keyword, sort_mode):
    d = child.get("data", {})
    post_id = d.get("id")
    if not post_id:
        return None

    created_utc = d.get("created_utc", 0)
    selftext = d.get("selftext", "") or ""

    has_media = (
        (d.get("url", "").startswith("https://i.redd.it"))
        or bool(d.get("is_gallery"))
        or d.get("media") is not None
    )

    thumbnail = d.get("thumbnail", "")
    thumbnail_url = thumbnail if thumbnail.startswith("http") else ""

    awards_count = sum(a.get("count", 0) for a in d.get("all_awardings", []))

    return {
        "id": post_id,
        "subreddit": d.get("subreddit", ""),
        "title": d.get("title", ""),
        "selftext_preview": selftext[:SELF_TEXT_PREVIEW_LENGTH]
        .replace("\n", " ")
        .strip(),
        "score": d.get("score", 0),
        "upvote_ratio": d.get("upvote_ratio", 0),
        "num_comments": d.get("num_comments", 0),
        "author": d.get("author", "") or "",
        "author_flair": d.get("author_flair_text", "") or "",
        "post_flair": d.get("link_flair_text", "") or "",
        "is_self": d.get("is_self", True),
        "domain": d.get("domain", ""),
        "url": d.get("url", ""),
        "permalink": d.get("permalink", ""),
        "thumbnail_url": thumbnail_url,
        "has_media": has_media,
        "created_date": datetime.utcfromtimestamp(created_utc).strftime(DATE_FORMAT),
        "created_utc": int(created_utc),
        "awards_count": awards_count,
        "keyword": keyword,
        "sort_mode": sort_mode,
        "comments_scraped": False,
        "collected_at": datetime.utcnow().strftime(TIMESTAMP_FORMAT),
    }


def block_resources(route):
    if route.request.resource_type in BLOCKED_RESOURCE_TYPES:
        route.abort()
    else:
        route.continue_()


def build_search_url(subreddit, keyword, sort, time_filter, after):
    url = (
        f"{REDDIT_BASE_URL}/r/{subreddit}/search.json"
        f"?q={quote_plus(keyword)}"
        f"&restrict_sr=1&sort={sort}&t={time_filter}&limit={SEARCH_LIMIT}"
    )
    if after:
        url += f"&after={after}"
    return url


def run_phase1():
    from playwright.sync_api import sync_playwright

    logger = setup_logging()
    completed = load_completed_combos()
    seen_ids = load_seen_ids()

    logger.info("Phase 1 run start")
    logger.info("Loaded %s completed combos", len(completed))
    logger.info("Loaded %s existing post IDs", len(seen_ids))

    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            user_data_dir=str(CHROME_PROFILE_PATH),
            channel=CHROME_CHANNEL,
            headless=False,
            args=BROWSER_ARGS,
        )

        try:
            page = context.new_page()
            page.route("**/*", block_resources)

            for subreddit in SUBREDDITS:
                if len(seen_ids) >= TARGET_POSTS:
                    logger.info("Target reached before next subreddit")
                    break

                for keyword in KEYWORDS:
                    if len(seen_ids) >= TARGET_POSTS:
                        logger.info("Target reached before next keyword")
                        break

                    for sort, time_filter in SORT_MODES:
                        if len(seen_ids) >= TARGET_POSTS:
                            logger.info("Target reached before next sort mode")
                            break

                        sort_mode = f"{sort}/{time_filter}"
                        combo_key = f"{subreddit}|{keyword}|{sort_mode}"
                        if combo_key in completed:
                            logger.info("Skipping completed combo: %s", combo_key)
                            continue

                        logger.info("Starting combo: %s", combo_key)
                        after = ""
                        stall_count = 0
                        page_count = 0
                        combo_start = time.time()
                        combo_completed = True
                        target_reached = False

                        while True:
                            if len(seen_ids) >= TARGET_POSTS:
                                target_reached = True
                                logger.info("Target reached during combo: %s", combo_key)
                                break

                            if page_count >= MAX_PAGES_PER_COMBO:
                                logger.info("Page cap reached for combo: %s", combo_key)
                                break

                            if time.time() - combo_start > COMBO_TIME_LIMIT:
                                logger.warning("Time limit reached for combo: %s", combo_key)
                                break

                            url = build_search_url(
                                subreddit, keyword, sort, time_filter, after
                            )

                            try:
                                time.sleep(random.uniform(PAGE_DELAY_MIN, PAGE_DELAY_MAX))
                                response = context.request.get(
                                    url, headers=REDDIT_REQUEST_HEADERS
                                )
                                if response.status != 200:
                                    combo_completed = False
                                    logger.warning(
                                        "Non-200 status %s for URL: %s",
                                        response.status,
                                        url,
                                    )
                                    break

                                raw = response.text()
                                if not raw or not raw.strip():
                                    combo_completed = False
                                    logger.warning("Empty response body for URL: %s", url)
                                    break

                                data = json.loads(raw)
                                children = data["data"]["children"]
                            except Exception:
                                combo_completed = False
                                logger.exception("Error while fetching combo: %s", combo_key)
                                break

                            if not children:
                                logger.info("No children returned for combo: %s", combo_key)
                                break

                            page_rows = []
                            for child in children:
                                row = parse_post(child, keyword, sort_mode)
                                if row and row["id"] not in seen_ids:
                                    seen_ids.add(row["id"])
                                    page_rows.append(row)

                            append_to_csv(POSTS_CSV, page_rows, POSTS_COLUMNS)
                            logger.info(
                                "Combo %s page %s saved %s new posts",
                                combo_key,
                                page_count + 1,
                                len(page_rows),
                            )

                            after = data["data"].get("after") or ""
                            page_count += 1

                            if not after:
                                stall_count += 1
                                if stall_count >= FEED_STALL_LIMIT:
                                    logger.info(
                                        "Feed stall limit reached for combo: %s",
                                        combo_key,
                                    )
                                    break
                            else:
                                stall_count = 0

                            delay = random.uniform(PAGE_DELAY_MIN, PAGE_DELAY_MAX)
                            time.sleep(delay)

                        if combo_completed and not target_reached:
                            append_completed_combo(combo_key)
                            completed.add(combo_key)
                            logger.info("Completed combo: %s", combo_key)
                        elif target_reached:
                            logger.info("Paused combo after target reached: %s", combo_key)

            logger.info("Phase 1 final total post IDs: %s", len(seen_ids))
        finally:
            context.close()


if __name__ == "__main__":
    run_phase1()
    # run_phase2()  # uncomment after Phase 1 is complete
