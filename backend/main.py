
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, HttpUrl

from tiktok import (
    extract_tiktok_info,
    download_tiktok_media
)

app = FastAPI(
    title="TikTok Downloader API",
    description="Extract and download TikTok videos and photos",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class TikTokRequest(BaseModel):
    url: HttpUrl


@app.get("/")
def home():
    return {
        "success": True,
        "message": "TikTok Downloader Backend is running"
    }


@app.get("/health")
def health():
    return {"status": "online"}


@app.post("/extract")
def extract(request: TikTokRequest):
    try:
        result = extract_tiktok_info(str(request.url))
        return result

    except Exception as e:
        raise HTTPException(
            status_code=400,
            detail=str(e)
        )


@app.post("/download")
def download(request: TikTokRequest):
    try:
        result = download_tiktok_media(str(request.url))
        return result

    except Exception as e:
        raise HTTPException(
            status_code=400,
            detail=str(e)
        )
