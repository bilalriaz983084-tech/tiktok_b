import html
import json
import re
from urllib.parse import urlparse

import requests
import yt_dlp

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/130.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.tiktok.com/",
}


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
                    if isinstance(item, str) and item.startswith("http")
                ]
                if valid_urls:
                    image_urls.append(valid_urls[0])
        elif isinstance(image_data, str) and image_data.startswith("http"):
            image_urls.append(image_data)

    return list(dict.fromkeys(image_urls))


def extract_photomode_urls(page_html):
    cleaned = html.unescape(page_html)
    cleaned = cleaned.replace("\\u002F", "/").replace("\\/", "/")

    matches = re.findall(r'https?://[^\s"\'<>]+', cleaned, flags=re.IGNORECASE)
    image_urls = []

    for image_url in matches:
        image_url = image_url.rstrip("),;]}")
        lower = image_url.lower()
        if "tplv-photomode-image" in lower and "tiktokcdn.com" in lower:
            image_urls.append(image_url)

    return list(dict.fromkeys(image_urls))


def extract_tiktok_photos(url):
    parsed = urlparse(url)
    if "tiktok.com" not in parsed.netloc.lower() or not parsed.netloc:
        raise ValueError("Please provide a valid TikTok URL")

    resp = requests.get(url, headers=HEADERS, timeout=25)
    resp.raise_for_status()
    page_html = resp.text

    image_urls = extract_photomode_urls(page_html)
    title_match = re.search(r"<title[^>]*>(.*?)</title>", page_html, flags=re.IGNORECASE | re.DOTALL)
    title = html.unescape(title_match.group(1)).strip() if title_match else "TikTok Photos"

    if not image_urls:
        script_blocks = re.findall(
            r"<script[^>]*>(.*?)</script>",
            page_html,
            flags=re.IGNORECASE | re.DOTALL,
        )
        image_post = None
        for script_text in script_blocks:
            text = script_text.strip()
            if not text or not any(k in text for k in ("imagePost", "image_post", "itemStruct")):
                continue
            try:
                parsed_json = json.loads(text)
                image_post = find_image_post(parsed_json)
                if image_post:
                    break
            except json.JSONDecodeError:
                continue

        if image_post:
            image_urls = get_image_urls(image_post)
            title = image_post.get("title") or title

    if not image_urls:
        raise RuntimeError(
            "No TikTok photo carousel images found (TikTok may have returned a challenge or blocked the server IP)."
        )

    return {
        "title": title,
        "image_urls": image_urls,
    }


def extract_tiktok_info(url):
    if not re.match(r"^https?://", url):
        raise ValueError("Please provide a valid TikTok URL")

    if "/photo/" in url:
        photo_data = extract_tiktok_photos(url)
        path_parts = [p for p in urlparse(url).path.split("/") if p]
        username = path_parts[0].lstrip("@") if path_parts else None

        return {
            "success": True,
            "media_type": "photos",
            "title": photo_data["title"],
            "username": username,
            "thumbnail": photo_data["image_urls"][0] if photo_data["image_urls"] else None,
            "files": [
                {"url": img_url, "type": "photo"}
                for img_url in photo_data["image_urls"]
            ],
        }

    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "skip_download": True,
        "format": "best[ext=mp4]/best",
    }

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=False)

    if not info:
        raise RuntimeError("Could not extract TikTok information")

    entries = info.get("entries")
    files = []

    if entries:
        for entry in entries:
            if entry and entry.get("url"):
                files.append({"url": entry.get("url"), "type": "photo"})
        media_type = "photos"
    else:
        files.append({
            "url": info.get("url"),
            "type": "video",
            "ext": info.get("ext") or "mp4",
        })
        media_type = "video"

    return {
        "success": True,
        "media_type": media_type,
        "title": info.get("title"),
        "username": info.get("uploader") or info.get("uploader_id"),
        "thumbnail": info.get("thumbnail"),
        "duration": info.get("duration"),
        "files": files,
    }
