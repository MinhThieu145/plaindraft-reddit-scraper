from pathlib import Path

# Chrome session - already authenticated, never overwrite
CHROME_PROFILE_PATH = Path("chrome_profile_data")

# Scrape targets
SUBREDDITS = [
    "cscareerquestions",
    "jobs",
    "datascience",
    "OPTVisaUSA",
    "f1visa",
    "internships",
    "resumes",
]

KEYWORDS = [
    "ATS resume",
    "resume rejected",
    "resume scan",
    "Jobscan",
    "resume tailored",
    "no callbacks",
]

SORT_MODES = [
    ("top", "year"),
    ("top", "all"),
    ("new", "month"),
]

# Scope control - set to 100 for test run, 1000+ for production
TARGET_POSTS = 100
MIN_COMMENTS = 5  # Phase 2 skips posts with fewer comments than this

# Delays (seconds) - all sleeps use random.uniform(MIN, MAX)
PAGE_DELAY_MIN = 2.0
PAGE_DELAY_MAX = 4.0
POST_DELAY_MIN = 1.0
POST_DELAY_MAX = 3.0
COOLDOWN_EVERY = 50  # longer break every N posts in Phase 2
COOLDOWN_MIN = 8.0
COOLDOWN_MAX = 15.0
REQUEST_TIMEOUT = 10  # seconds, used in Phase 3 only

# Phase 1 stop conditions
MAX_PAGES_PER_COMBO = 10  # 10 pages x 100 posts = 1000 max per combo
FEED_STALL_LIMIT = 3  # stop if after cursor is null N times in a row
COMBO_TIME_LIMIT = 600  # seconds - max time per combo before moving on

# Output paths
DATA_DIR = Path("data")
MEDIA_DIR = Path("media")
LOGS_DIR = Path("logs")
PROGRESS_DIR = Path("progress")

POSTS_CSV = DATA_DIR / "posts.csv"
COMMENTS_CSV = DATA_DIR / "comments.csv"
MEDIA_CSV = DATA_DIR / "media_urls.csv"
PHASE1_DONE = PROGRESS_DIR / "phase1_done.txt"
PHASE2_DONE = PROGRESS_DIR / "phase2_done.txt"

# Shared formatting and runtime settings
CSV_ENCODING = "utf-8"
CSV_ERRORS = "replace"
DATE_FORMAT = "%Y-%m-%d"
TIMESTAMP_FORMAT = "%Y-%m-%d %H:%M"
LOG_FILE_PREFIX = "scrape"
LOG_FORMAT = "%(asctime)s %(levelname)s %(message)s"

# Reddit and browser request settings
REDDIT_BASE_URL = "https://www.reddit.com"
SEARCH_LIMIT = 100
COMMENT_LIMIT = 500
COMMENT_DEPTH = 10
CHROME_CHANNEL = "chrome"
HEADLESS = True
BROWSER_ARGS = ["--disable-blink-features=AutomationControlled"]
BLOCKED_RESOURCE_TYPES = ["image", "stylesheet", "font", "media", "other"]

# Extraction constants
SELF_TEXT_PREVIEW_LENGTH = 300
COMMENTS_SCRAPED_FLUSH_EVERY = 10
CONTENT_TYPE_POST = "Post"
CONTENT_TYPE_COMMENT = "Comment"
DELETED_BODY_VALUES = ["[deleted]", "[removed]"]

# Media constants
MEDIA_TYPE_IMAGE = "image"
MEDIA_TYPE_VIDEO = "video"
MEDIA_TYPE_GALLERY = "gallery"
MEDIA_USER_AGENT = "Mozilla/5.0 (compatible; plaindraft-research/1.0)"
MEDIA_MAX_ATTEMPTS = 2
MEDIA_RETRY_PAUSE = 3.0
MEDIA_SAVE_EVERY = 50

for _dir in [DATA_DIR, MEDIA_DIR, LOGS_DIR, PROGRESS_DIR]:
    _dir.mkdir(parents=True, exist_ok=True)
