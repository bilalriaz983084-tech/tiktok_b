
import os
import re
import json
import time
import html
import requests
import yt_dlp

from urllib.parse import urlparse
from playwright.sync_api import sync_playwright


# ==========================================
# DOWNLOAD FOLDER
# ==========================================

BASE_DOWNLOAD_DIR = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "downloads"
)

os.makedirs(BASE_DOWNLOAD_DIR, exist_ok=True)


# ==========================================
# HEADERS
# ==========================================

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/130.0.0.0 Safari/537.36"
    ),
    "Referer": "https://www.tiktok.com/"
}


# ==========================================
# FIND IMAGE POST (OLD JSON FALLBACK)
# ==========================================

def find_image_post(data):

    if isinstance(data, dict):

        image_post = data.get("imagePost")

        if isinstance(image_post, dict):
            return image_post

        item_struct = data.get("itemStruct")

        if isinstance(item_struct, dict):
            result = find_image_post(item_struct)

            if result:
                return result

        for value in data.values():

            result = find_image_post(value)

            if result:
                return result

    elif isinstance(data, list):

        for item in data:

            result = find_image_post(item)

            if result:
                return result

    return None


# ==========================================
# GET IMAGE URLS (OLD JSON FALLBACK)
# ==========================================

def get_image_urls(image_post):

    image_urls = []

    images = image_post.get("images", [])

    if not isinstance(images, list):
        return image_urls

    for image in images:

        if not isinstance(image, dict):
            continue

        image_data = (
            image.get("imageURL")
            or image.get("displayImage")
            or image.get("originImage")
        )

        if isinstance(image_data, dict):

            urls = (
                image_data.get("urlList")
                or image_data.get("url_list")
                or image_data.get("url_list_v2")
                or []
            )

            if isinstance(urls, list):

                valid_urls = [
                    item for item in urls
                    if isinstance(item, str)
                    and item.startswith("http")
                ]

                if valid_urls:
                    image_urls.append(valid_urls[0])

        elif (
            isinstance(image_data, str)
            and image_data.startswith("http")
        ):

            image_urls.append(image_data)

    return list(dict.fromkeys(image_urls))


# ==========================================
# EXTRACT PHOTOMODE URLS FROM HTML
# ==========================================

def extract_photomode_urls(page_html):

    page_html = html.unescape(page_html)

    page_html = page_html.replace("\\u002F", "/")
    page_html = page_html.replace("\\/", "/")

    matches = re.findall(
        r'https?://[^\s"\'<>]+',
        page_html,
        flags=re.IGNORECASE
    )

    image_urls = []

    for image_url in matches:

        image_url = image_url.rstrip("),;]}")

        if (
            "tplv-photomode-image" in image_url.lower()
            and "tiktokcdn.com" in image_url.lower()
        ):

            image_urls.append(image_url)

    return list(dict.fromkeys(image_urls))


# ==========================================
# EXTRACT TIKTOK PHOTO CAROUSEL
# ==========================================

def extract_tiktok_photos(url):

    parsed = urlparse(url)

    if (
        "tiktok.com" not in parsed.netloc.lower()
        or not parsed.netloc
    ):
        raise ValueError("Please provide a valid TikTok URL")

    debug_path = os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        "tiktok_debug.html"
    )

    try:

        with sync_playwright() as p:

            browser = p.chromium.launch(
                headless=True,
                args=[
                    "--disable-blink-features=AutomationControlled"
                ]
            )

            try:

                context = browser.new_context(
                    user_agent=HEADERS["User-Agent"],
                    viewport={
                        "width": 1366,
                        "height": 768
                    },
                    locale="en-US",
                    ignore_https_errors=True
                )

                try:

                    page = context.new_page()

                    page.goto(
                        url,
                        wait_until="domcontentloaded",
                        timeout=60000
                    )

                    page.wait_for_timeout(8000)

                    print("PAGE TITLE:", page.title())
                    print("FINAL URL:", page.url)

                    # Get complete rendered HTML
                    page_html = page.content()

                    print("HTML SIZE:", len(page_html))

                    # Save debug HTML
                    with open(
                        debug_path,
                        "w",
                        encoding="utf-8"
                    ) as file:

                        file.write(page_html)

                    # ==================================
                    # METHOD 1: PHOTOMODE HTML URLS
                    # ==================================

                    image_urls = extract_photomode_urls(
                        page_html
                    )

                    print(
                        "PHOTOMODE PHOTOS FOUND:",
                        len(image_urls)
                    )

                    # ==================================
                    # METHOD 2: OLD JSON FALLBACK
                    # ==================================

                    title = page.title() or "TikTok Photos"

                    if not image_urls:

                        scripts = page.locator(
                            "script"
                        ).evaluate_all(
                            "(elements) => elements.map(el => el.textContent || '')"
                        )

                        image_post = None

                        for script in scripts:

                            if not script:
                                continue

                            if not any(
                                key in script
                                for key in (
                                    "imagePost",
                                    "image_post",
                                    "itemStruct"
                                )
                            ):
                                continue

                            try:

                                data = json.loads(script)

                                image_post = find_image_post(
                                    data
                                )

                                if image_post:
                                    break

                            except json.JSONDecodeError:
                                continue

                        if image_post:

                            image_urls = get_image_urls(
                                image_post
                            )

                            title = (
                                image_post.get("title")
                                or title
                            )

                    # ==================================
                    # FINAL CHECK
                    # ==================================

                    if not image_urls:

                        raise Exception(
                            "No TikTok carousel images found. "
                            "Debug HTML saved."
                        )

                    print(
                        "TOTAL PHOTOS EXTRACTED:",
                        len(image_urls)
                    )

                    for index, image_url in enumerate(
                        image_urls,
                        start=1
                    ):

                        print(
                            f"PHOTO {index}:",
                            image_url[:180]
                        )

                    return {
                        "title": title,
                        "image_urls": image_urls
                    }

                finally:

                    try:
                        context.close()
                    except Exception:
                        pass

            finally:

                try:
                    browser.close()
                except Exception:
                    pass

    except Exception as e:

        raise Exception(
            f"TikTok photo extraction failed: {str(e)}"
        )


# ==========================================
# EXTRACT TIKTOK INFORMATION
# ==========================================

def extract_tiktok_info(url):

    if not re.match(r"^https?://", url):
        raise ValueError("Please provide a valid TikTok URL")

    if "/photo/" in url:

        photo_data = extract_tiktok_photos(url)

        return {
            "success": True,
            "media_type": "photos",
            "title": photo_data["title"],
            "username": (
                urlparse(url).path.split("/")[1].lstrip("@")
            ),
            "thumbnail": (
                photo_data["image_urls"][0]
                if photo_data["image_urls"]
                else None
            ),
            "files": [
                {
                    "url": image_url,
                    "type": "photo"
                }
                for image_url in photo_data["image_urls"]
            ]
        }

    # VIDEO EXTRACTION - PRESERVED

    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": False,
        "extract_flat": False,
        "skip_download": True,
    }

    try:

        with yt_dlp.YoutubeDL(ydl_opts) as ydl:

            info = ydl.extract_info(
                url,
                download=False
            )

        if not info:
            raise Exception(
                "Could not extract TikTok information"
            )

        entries = info.get("entries")

        files = []

        if entries:

            for entry in entries:

                if entry:

                    files.append({
                        "url": entry.get("url"),
                        "type": "photo"
                    })

            media_type = "photos"

        else:

            files.append({
                "url": info.get("url"),
                "type": "video"
            })

            media_type = "video"

        return {
            "success": True,
            "media_type": media_type,
            "title": info.get("title"),
            "username": (
                info.get("uploader")
                or info.get("uploader_id")
            ),
            "thumbnail": info.get("thumbnail"),
            "files": files
        }

    except Exception as e:

        raise Exception(
            f"TikTok extraction failed: {str(e)}"
        )


# ==========================================
# DOWNLOAD TIKTOK PHOTOS
# ==========================================

def download_tiktok_photos(url):

    photo_data = extract_tiktok_photos(url)

    post_id = (
        urlparse(url).path.rstrip("/").split("/")[-1]
    )

    downloaded_files = []

    session = requests.Session()
    session.headers.update(HEADERS)

    # Use the actual post URL as image referrer
    session.headers.update({
        "Referer": url
    })

    try:

        for index, image_url in enumerate(
            photo_data["image_urls"],
            start=1
        ):

            print(
                f"Downloading photo {index}:",
                image_url[:150]
            )

            response = session.get(
                image_url,
                timeout=60
            )

            response.raise_for_status()

            content_type = response.headers.get(
                "Content-Type",
                ""
            ).lower()

            if not content_type.startswith("image/"):

                raise Exception(
                    f"Photo {index} did not return an image. "
                    f"Content-Type: {content_type}"
                )

            if "png" in content_type:
                extension = ".png"

            elif "webp" in content_type:
                extension = ".webp"

            elif "avif" in content_type:
                extension = ".avif"

            else:
                extension = ".jpg"

            filename = (
                f"{post_id}_{index:02d}{extension}"
            )

            file_path = os.path.join(
                BASE_DOWNLOAD_DIR,
                filename
            )

            with open(file_path, "wb") as file:
                file.write(response.content)

            downloaded_files.append(file_path)

            print("SAVED:", file_path)

    finally:
        session.close()

    return {
        "success": True,
        "media_type": "photos",
        "title": photo_data["title"],
        "download_folder": BASE_DOWNLOAD_DIR,
        "total_files": len(downloaded_files),
        "downloaded_files": downloaded_files
    }


# ==========================================
# DOWNLOAD TIKTOK VIDEO - PRESERVED
# ==========================================

def download_tiktok_video(url):

    start_time = time.time()

    ydl_opts = {
        "outtmpl": os.path.join(
            BASE_DOWNLOAD_DIR,
            "%(id)s.%(ext)s"
        ),
        "format": "best[ext=mp4]/best",
        "merge_output_format": "mp4",
        "quiet": False,
        "noplaylist": False,
        "ignoreerrors": False,
        "windowsfilenames": True,
        "overwrites": True,
    }

    try:

        with yt_dlp.YoutubeDL(ydl_opts) as ydl:

            info = ydl.extract_info(
                url,
                download=True
            )

        if not info:
            raise Exception(
                "No video information returned"
            )

        downloaded_files = []

        for root, _, filenames in os.walk(
            BASE_DOWNLOAD_DIR
        ):

            for filename in filenames:

                if filename.endswith(
                    (".part", ".ytdl")
                ):
                    continue

                file_path = os.path.join(
                    root,
                    filename
                )

                try:

                    if (
                        os.path.getmtime(file_path)
                        >= start_time - 2
                        and os.path.getsize(file_path) > 0
                    ):

                        downloaded_files.append(file_path)

                except OSError:
                    continue

        if not downloaded_files:

            raise Exception(
                "No downloaded video file found"
            )

        return {
            "success": True,
            "media_type": "video",
            "title": info.get("title"),
            "download_folder": BASE_DOWNLOAD_DIR,
            "total_files": len(downloaded_files),
            "downloaded_files": downloaded_files
        }

    except Exception as e:

        raise Exception(
            f"TikTok video download failed: {str(e)}"
        )


# ==========================================
# MAIN DOWNLOAD FUNCTION
# ==========================================

def download_tiktok_media(url):

    if "/photo/" in url:
        return download_tiktok_photos(url)

    return download_tiktok_video(url)
