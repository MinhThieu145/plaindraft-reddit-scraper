# Plaindraft Reddit Scraper

## 1. Project Purpose

Plaindraft is a market research effort focused on job-search and resume pain
points, especially around ATS screening, resume tailoring, rejected
applications, and low callback rates. This scraper exists to collect Reddit
post metadata, full post text, comment conversations, and media URLs from
target communities so the Plaindraft team can analyze authentic user language,
frustrations, workflows, and product opportunities.

## 2. Repo Structure

- `AGENTS.md` - Project guide for future Codex or AI coding sessions.
- `requirements.txt` - Python dependencies needed to run the scraper.
- `config.py` - The only place configurable values are defined.
- `phase1_discovery.py` - Finds matching Reddit posts and writes post metadata.
- `phase2_extraction.py` - Fetches full post text, comment trees, and media URLs.
- `phase3_media.py` - Downloads pending media files listed in `media_urls.csv`.
- `chrome_profile_data/` - Saved authenticated Chrome profile for Reddit access.
- `data/` - CSV output folder.
- `data/posts.csv` - Phase 1 post metadata output.
- `data/comments.csv` - Phase 2 full post text and comment output.
- `data/media_urls.csv` - Phase 2 media URL inventory and Phase 3 local paths.
- `media/` - Downloaded media output folder.
- `logs/` - Per-day scraper log files.
- `progress/` - Resume checkpoints.
- `progress/phase1_done.txt` - Completed Phase 1 search combinations.
- `progress/phase2_done.txt` - Completed Phase 2 post IDs.

## 3. Data Flow

Phase 1 searches each configured subreddit, keyword, and sort mode through
Reddit JSON endpoints. It appends deduplicated post metadata to
`data/posts.csv` and records completed search combinations in
`progress/phase1_done.txt`.

Phase 2 reads `data/posts.csv`, skips posts already marked as scraped, fetches
each remaining post JSON response, appends full post text and flattened
comments to `data/comments.csv`, appends media references to
`data/media_urls.csv`, and records completed post IDs in
`progress/phase2_done.txt`.

Phase 3 reads `data/media_urls.csv`, downloads rows with an empty `local_path`
into `media/`, and writes the resulting local file path back to
`data/media_urls.csv`.

## 4. Key Design Decision

The scraper uses Reddit JSON API endpoints instead of DOM scraping. JSON was
chosen because it is more stable, faster, and less fragile than reading the
web UI. Reddit search JSON can return up to 100 posts per page, while the UI
often exposes smaller visible batches such as 25 posts. JSON parsing also
avoids selector breakage when Reddit updates its interface.

## 5. Authentication

`chrome_profile_data/` contains a saved Playwright persistent browser context
with an authenticated Reddit session. Phase 1 and Phase 2 pass this folder as
the `user_data_dir` argument to `launch_persistent_context()` so Reddit session
cookies are automatically available to Playwright's API request context.

Never delete, overwrite, regenerate, or inspect `chrome_profile_data/`.
Without that folder, authenticated Reddit JSON requests may fail or be blocked.

## 6. Network Request Constraint

Phase 1 and Phase 2 use Playwright's `context.request.get()` exclusively for
Reddit JSON endpoints. They never use the `requests` library because only
Playwright's request context carries the authenticated cookies from
`chrome_profile_data/`.

Phase 3 is the opposite: it never uses Playwright. It uses `requests` only for
downloading already-discovered media URLs.

## 7. Complete CSV Schemas

### `data/posts.csv`

- `id` - Reddit post ID.
- `subreddit` - Source subreddit.
- `title` - Post title.
- `selftext_preview` - First 300 characters of post body from search results.
- `score` - Reddit score.
- `upvote_ratio` - Upvote ratio.
- `num_comments` - Reddit-reported comment count.
- `author` - Post author username.
- `author_flair` - Author flair text.
- `post_flair` - Post flair text.
- `is_self` - Whether the post is a Reddit self post.
- `domain` - Reddit domain field.
- `url` - Post URL or outbound URL.
- `permalink` - Reddit permalink path.
- `thumbnail_url` - HTTP thumbnail URL when available.
- `has_media` - Whether the post appears to contain image, gallery, or video media.
- `created_date` - UTC creation date as `YYYY-MM-DD`.
- `created_utc` - UTC creation timestamp.
- `awards_count` - Sum of Reddit award counts.
- `keyword` - Search keyword that found the post.
- `sort_mode` - Search sort and time filter as `sort/time_filter`.
- `comments_scraped` - Whether Phase 2 has completed this post.
- `collected_at` - UTC collection timestamp as `YYYY-MM-DD HH:MM`.

### `data/comments.csv`

- `id` - Reddit post ID for `Post` rows, or Reddit comment ID for `Comment` rows.
- `post_id` - Parent post ID.
- `parent_url` - Reddit permalink path for the post.
- `type` - `Post` for full post text rows or `Comment` for comment rows.
- `subreddit` - Source subreddit.
- `body` - Full post selftext or comment body.
- `score` - Reddit score.
- `author` - Author username.
- `author_flair` - Author flair text.
- `parent_id` - Reddit parent identifier for comments, empty for post rows.
- `depth` - Comment nesting depth, with top-level comments at 0.
- `is_top_level` - Whether the row is top-level in the conversation.
- `thread_id` - Conversation grouping ID; post ID for post/top-level rows, top-level comment ID for nested replies.
- `created_date` - UTC creation date as `YYYY-MM-DD`.
- `created_utc` - UTC creation timestamp.
- `awards_count` - Sum of Reddit award counts.
- `scraped_at` - UTC scrape timestamp as `YYYY-MM-DD HH:MM`.

### `data/media_urls.csv`

- `post_id` - Reddit post ID associated with the media.
- `url` - Source media URL.
- `type` - Media type: `image`, `video`, or `gallery`.
- `local_path` - Local file path after Phase 3 downloads the media; empty before download.

## 8. Resumability Mechanism

Phase 1 reads `progress/phase1_done.txt` at startup. Each line is a completed
combination key in the format `subreddit|keyword|sort/time_filter`. Phase 1
also reads existing IDs from `data/posts.csv` for deduplication, so it does
not need a separate JSON state file.

Phase 2 reads `progress/phase2_done.txt` at startup. Each line is a completed
post ID. After each successful post, Phase 2 appends the post ID to this file
before moving on. It batch-updates `comments_scraped` in `data/posts.csv`
every 10 successful posts and once at shutdown.

## 9. Single Constraint

`config.py` is the only place values are set. Update targets, limits, delays,
paths, browser settings, and request constants there only.
