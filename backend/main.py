from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, HttpUrl

from tiktok import extract_tiktok_info

app = FastAPI(
    title="SocialBest TikTok API",
    description="Extract TikTok video and photo carousel media metadata and URLs",
    version="1.1.0",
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
        "message": "SocialBest TikTok API is running",
    }


@app.get("/health")
def health():
    return {"status": "online"}


@app.post("/extract")
@app.post("/api/extract")
def extract(payload: TikTokRequest):
    try:
        return extract_tiktok_info(str(payload.url))
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
