import csv
import html
import json
import logging
import random
import time
from datetime import datetime

from config import (
    BLOCKED_RESOURCE_TYPES,
    BROWSER_ARGS,
    CHROME_CHANNEL,
    CHROME_PROFILE_PATH,
    COMMENT_DEPTH,
    COMMENT_LIMIT,
    COMMENTS_CSV,
    COMMENTS_SCRAPED_FLUSH_EVERY,
    CONTENT_TYPE_COMMENT,
    CONTENT_TYPE_POST,
    COOLDOWN_EVERY,
    COOLDOWN_MAX,
    COOLDOWN_MIN,
    CSV_ENCODING,
    CSV_ERRORS,
    DATE_FORMAT,
    DELETED_BODY_VALUES,
    LOG_FILE_PREFIX,
    LOG_FORMAT,
    LOGS_DIR,
    MEDIA_CSV,
    MEDIA_TYPE_GALLERY,
    MEDIA_TYPE_IMAGE,
    MEDIA_TYPE_VIDEO,
    MIN_COMMENTS,
    PAGE_DELAY_MAX,
    PAGE_DELAY_MIN,
    PHASE2_DONE,
    POST_DELAY_MAX,
    POST_DELAY_MIN,
    POSTS_CSV,
    REDDIT_BASE_URL,
    TIMESTAMP_FORMAT,
)

COMMENTS_COLUMNS = [
    "id",
    "post_id",
    "parent_url",
    "type",
    "subreddit",
    "body",
    "score",
    "author",
    "author_flair",
    "parent_id",
    "depth",
    "is_top_level",
    "thread_id",
    "created_date",
    "created_utc",
    "awards_count",
    "scraped_at",
]

MEDIA_COLUMNS = ["post_id", "url", "type", "local_path"]

REDDIT_REQUEST_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json",
}


def setup_logging():
    logger = logging.getLogger("plaindraft.phase2")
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


def load_done_ids(path):
    if not path.exists():
        return set()

    with open(path, "r", encoding=CSV_ENCODING, errors=CSV_ERRORS) as infile:
        return {line.strip() for line in infile if line.strip()}


def append_done_id(post_id):
    with open(PHASE2_DONE, "a", encoding=CSV_ENCODING, errors=CSV_ERRORS) as outfile:
        outfile.write(f"{post_id}\n")


def block_resources(route):
    if route.request.resource_type in BLOCKED_RESOURCE_TYPES:
        route.abort()
    else:
        route.continue_()


def awards_count(data):
    return sum(a.get("count", 0) for a in data.get("all_awardings", []))


def created_date(created_utc):
    return datetime.utcfromtimestamp(int(created_utc)).strftime(DATE_FORMAT)


def scrape_timestamp():
    return datetime.utcnow().strftime(TIMESTAMP_FORMAT)


def make_post_text_row(post_data, post_id, subreddit, parent_url):
    body = (post_data.get("selftext") or "").strip()
    if not body or body in DELETED_BODY_VALUES:
        return None

    created_utc = int(post_data.get("created_utc", 0))
    return {
        "id": post_id,
        "post_id": post_id,
        "parent_url": parent_url,
        "type": CONTENT_TYPE_POST,
        "subreddit": subreddit,
        "body": body,
        "score": post_data.get("score", 0),
        "author": post_data.get("author", "") or "",
        "author_flair": post_data.get("author_flair_text", "") or "",
        "parent_id": "",
        "depth": 0,
        "is_top_level": True,
        "thread_id": post_id,
        "created_date": created_date(created_utc),
        "created_utc": created_utc,
        "awards_count": awards_count(post_data),
        "scraped_at": scrape_timestamp(),
    }


def flatten_comments(children, post_id, subreddit, parent_url, result, depth, top_level_id):
    for child in children:
        if child.get("kind") != "t1":
            continue

        d = child.get("data", {})
        body = (d.get("body") or "").strip()
        comment_id = d.get("id", "")

        if not body or body in DELETED_BODY_VALUES:
            pass
        else:
            created_utc = int(d.get("created_utc", 0))
            current_top = comment_id if depth == 0 else top_level_id

            result.append(
                {
                    "id": comment_id,
                    "post_id": post_id,
                    "parent_url": parent_url,
                    "type": CONTENT_TYPE_COMMENT,
                    "subreddit": subreddit,
                    "body": body,
                    "score": d.get("score", 0),
                    "author": d.get("author", "") or "",
                    "author_flair": d.get("author_flair_text", "") or "",
                    "parent_id": d.get("parent_id", ""),
                    "depth": depth,
                    "is_top_level": depth == 0,
                    "thread_id": current_top if depth == 0 else top_level_id,
                    "created_date": created_date(created_utc),
                    "created_utc": created_utc,
                    "awards_count": awards_count(d),
                    "scraped_at": scrape_timestamp(),
                }
            )

        replies = d.get("replies")
        if replies and isinstance(replies, dict):
            flatten_comments(
                replies["data"]["children"],
                post_id,
                subreddit,
                parent_url,
                result,
                depth + 1,
                comment_id if depth == 0 else top_level_id,
            )


def add_media_row(rows, seen_urls, post_id, url, media_type):
    if not url:
        return

    clean_url = html.unescape(url)
    if clean_url in seen_urls:
        return

    seen_urls.add(clean_url)
    rows.append(
        {
            "post_id": post_id,
            "url": clean_url,
            "type": media_type,
            "local_path": "",
        }
    )


def extract_media_rows(post_data, post_id):
    rows = []
    seen_urls = set()

    url = post_data.get("url", "")
    if "i.redd.it" in url or "preview.redd.it" in url:
        add_media_row(rows, seen_urls, post_id, url, MEDIA_TYPE_IMAGE)

    for image in post_data.get("preview", {}).get("images", []):
        source_url = image.get("source", {}).get("url", "")
        add_media_row(rows, seen_urls, post_id, source_url, MEDIA_TYPE_IMAGE)

    video_url = (
        post_data.get("media", {})
        .get("reddit_video", {})
        .get("fallback_url", "")
    )
    add_media_row(rows, seen_urls, post_id, video_url, MEDIA_TYPE_VIDEO)

    for item in post_data.get("media_metadata", {}).values():
        gallery_url = item.get("s", {}).get("u", "")
        add_media_row(rows, seen_urls, post_id, gallery_url, MEDIA_TYPE_GALLERY)

    return rows


def update_comments_scraped(pd, processed_ids, logger):
    if not processed_ids:
        return

    posts_df = pd.read_csv(POSTS_CSV)
    posts_df.loc[posts_df["id"].isin(processed_ids), "comments_scraped"] = True
    posts_df.to_csv(
        POSTS_CSV,
        index=False,
        encoding=CSV_ENCODING,
        errors=CSV_ERRORS,
    )
    logger.info("Updated comments_scraped for %s posts", len(processed_ids))


def filter_pending_posts(pd, logger):
    if not POSTS_CSV.exists():
        logger.warning("No posts CSV found at %s", POSTS_CSV)
        return None

    df = pd.read_csv(POSTS_CSV)
    comments_scraped = df["comments_scraped"].astype(str).str.lower() == "true"
    df = df[~comments_scraped]
    df = df[df["num_comments"] >= MIN_COMMENTS]

    done_ids = load_done_ids(PHASE2_DONE)
    df = df[~df["id"].isin(done_ids)]

    logger.info("Phase 2 posts remaining to process: %s", len(df))
    return df


def run_phase2():
    import pandas as pd
    from playwright.sync_api import sync_playwright

    try:
        from tqdm import tqdm
    except ImportError:
        tqdm = None

    logger = setup_logging()
    logger.info("Phase 2 run start")

    df = filter_pending_posts(pd, logger)
    if df is None or df.empty:
        logger.info("No Phase 2 posts to process")
        return

    processed_since_flush = set()
    successful_count = 0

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

            iterator = df.iterrows()
            if tqdm is not None:
                iterator = tqdm(iterator, total=len(df), desc="Phase 2 posts")

            for _, row in iterator:
                post_id = str(row["id"])
                permalink = str(row["permalink"])
                subreddit = str(row["subreddit"])

                try:
                    url = (
                        f"{REDDIT_BASE_URL}{permalink}.json"
                        f"?limit={COMMENT_LIMIT}&depth={COMMENT_DEPTH}"
                    )
                    time.sleep(random.uniform(PAGE_DELAY_MIN, PAGE_DELAY_MAX))
                    response = context.request.get(url, headers=REDDIT_REQUEST_HEADERS)
                    if response.status != 200:
                        logger.warning(
                            "Non-200 status %s for URL: %s",
                            response.status,
                            url,
                        )
                        continue

                    raw = response.text()
                    if not raw or not raw.strip():
                        logger.warning("Empty response body for URL: %s", url)
                        continue

                    data = json.loads(raw)

                    post_children = data[0]["data"]["children"]
                    if not post_children:
                        raise ValueError(f"No post listing returned for {post_id}")

                    post_data = post_children[0]["data"]
                    comments_children = data[1]["data"]["children"]

                    comment_rows = []
                    post_text_row = make_post_text_row(
                        post_data, post_id, subreddit, permalink
                    )
                    if post_text_row:
                        comment_rows.append(post_text_row)

                    flatten_comments(
                        comments_children,
                        post_id,
                        subreddit,
                        permalink,
                        comment_rows,
                        0,
                        post_id,
                    )

                    media_rows = extract_media_rows(post_data, post_id)

                    append_to_csv(COMMENTS_CSV, comment_rows, COMMENTS_COLUMNS)
                    append_to_csv(MEDIA_CSV, media_rows, MEDIA_COLUMNS)
                    append_done_id(post_id)

                    processed_since_flush.add(post_id)
                    successful_count += 1

                    logger.info(
                        "Processed post %s with %s text/comment rows and %s media rows",
                        post_id,
                        len(comment_rows),
                        len(media_rows),
                    )

                    if successful_count % COMMENTS_SCRAPED_FLUSH_EVERY == 0:
                        update_comments_scraped(pd, processed_since_flush, logger)
                        processed_since_flush.clear()

                    if successful_count % COOLDOWN_EVERY == 0:
                        cooldown = random.uniform(COOLDOWN_MIN, COOLDOWN_MAX)
                        logger.info("Cooldown for %.2f seconds", cooldown)
                        time.sleep(cooldown)

                except Exception:
                    logger.exception("Error while processing post: %s", post_id)

                delay = random.uniform(POST_DELAY_MIN, POST_DELAY_MAX)
                time.sleep(delay)

            update_comments_scraped(pd, processed_since_flush, logger)
            logger.info("Phase 2 completed %s posts this run", successful_count)
        finally:
            context.close()


if __name__ == "__main__":
    # run_phase1()  # comment out after Phase 1 is done
    run_phase2()
    # run_phase3()  # uncomment after Phase 2 is done
