import logging
import time

from config import (
    CSV_ENCODING,
    CSV_ERRORS,
    DATE_FORMAT,
    LOG_FILE_PREFIX,
    LOG_FORMAT,
    LOGS_DIR,
    MEDIA_CSV,
    MEDIA_DIR,
    MEDIA_MAX_ATTEMPTS,
    MEDIA_RETRY_PAUSE,
    MEDIA_SAVE_EVERY,
    MEDIA_USER_AGENT,
    REQUEST_TIMEOUT,
)


def setup_logging():
    from datetime import datetime

    logger = logging.getLogger("plaindraft.phase3")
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


def download_with_retry(
    url,
    dest_path,
    max_attempts=MEDIA_MAX_ATTEMPTS,
    pause=MEDIA_RETRY_PAUSE,
    logger=None,
):
    import requests

    headers = {"User-Agent": MEDIA_USER_AGENT}
    for attempt in range(max_attempts):
        try:
            response = requests.get(
                url,
                headers=headers,
                timeout=REQUEST_TIMEOUT,
                stream=True,
            )
            if response.status_code == 200:
                with open(dest_path, "wb") as outfile:
                    outfile.write(response.content)
                return True

            if logger:
                logger.warning("HTTP %s for %s", response.status_code, url)
            return False
        except Exception as exc:
            if logger:
                logger.warning("Download error for %s: %s", url, str(exc))
            if attempt < max_attempts - 1:
                time.sleep(pause)
    return False


def next_media_destination(post_id, post_counters):
    n = post_counters.get(post_id, 0)
    while True:
        filename = f"{post_id}_image_{n}.png"
        dest = MEDIA_DIR / filename
        if not dest.exists():
            post_counters[post_id] = n
            return dest, n
        n += 1


def save_media_csv(df):
    df.to_csv(
        MEDIA_CSV,
        index=False,
        encoding=CSV_ENCODING,
        errors=CSV_ERRORS,
    )


def run_phase3():
    import pandas as pd

    logger = setup_logging()
    logger.info("Phase 3 run start")

    if not MEDIA_CSV.exists():
        logger.warning("No media CSV found at %s", MEDIA_CSV)
        return

    df = pd.read_csv(MEDIA_CSV)
    pending_mask = df["local_path"].isna() | (df["local_path"] == "")
    pending = df[pending_mask]
    logger.info("Phase 3 media rows remaining to download: %s", len(pending))

    post_counters = {}
    download_count = 0

    for idx, row in pending.iterrows():
        post_id = str(row["post_id"])
        url = str(row["url"])

        dest, n = next_media_destination(post_id, post_counters)
        success = download_with_retry(url, dest, logger=logger)

        if success:
            df.at[idx, "local_path"] = str(dest)
            post_counters[post_id] = n + 1
            download_count += 1
            logger.info("Downloaded media for post %s to %s", post_id, dest)

        if download_count and download_count % MEDIA_SAVE_EVERY == 0:
            save_media_csv(df)
            logger.info("Checkpointed media CSV after %s downloads", download_count)

    save_media_csv(df)
    logger.info("Phase 3 completed %s downloads this run", download_count)


if __name__ == "__main__":
    run_phase3()
