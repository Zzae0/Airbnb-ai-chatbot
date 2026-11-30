from pathlib import Path
import re
import pandas as pd
import requests
from bs4 import BeautifulSoup

TARGET_CITIES = {
    "tokyo": {"city": "Tokyo", "currency": "JPY", "fallback_krw": 9.3},
    "bangkok": {"city": "Bangkok", "currency": "THB", "fallback_krw": 41.0},
    "singapore": {"city": "Singapore", "currency": "SGD", "fallback_krw": 1050.0},
    "taipei": {"city": "Taipei", "currency": "TWD", "fallback_krw": 43.5},
    "hong-kong": {"city": "Hong Kong", "currency": "HKD", "fallback_krw": 180.0},
}

KEEP_COLS = [
    "id",
    "name",
    "neighbourhood_cleansed",
    "room_type",
    "accommodates",
    "bedrooms",
    "beds",
    "bathrooms_text",
    "price",
    "minimum_nights",
    "number_of_reviews",
    "review_scores_rating",
    "host_is_superhost",
    "amenities",
    "listing_url",
    "latitude",
    "longitude",
]

MAX_ROWS_PER_CITY = 3000
BASE_DIR = Path(__file__).resolve().parent
RAW_DIR = BASE_DIR / "data" / "raw"
OUT_CSV = BASE_DIR / "data" / "airbnb_raw.csv"
HEADERS = {"User-Agent": "AirbnbAIAdvisor-StudentProject/1.0"}


def fetch_latest_city_urls() -> dict:
    url = "https://insideairbnb.com/get-the-data/"
    print(f"[1/3] Inside Airbnb 페이지 크롤링 중: {url}")
    resp = requests.get(url, headers=HEADERS, timeout=20)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.content, "html.parser")

    found = {}
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if not href.endswith("/data/listings.csv.gz"):
            continue
        for slug in TARGET_CITIES:
            if f"/{slug}/" in href and slug not in found:
                found[slug] = href
    return found


def fetch_krw_rates() -> dict:
    rates = {meta["currency"]: meta["fallback_krw"] for meta in TARGET_CITIES.values()}
    try:
        r = requests.get("https://open.er-api.com/v6/latest/KRW", timeout=8)
        data = r.json()
        if data.get("result") == "success":
            api_rates = data.get("rates", {})
            for cur in list(rates.keys()):
                if api_rates.get(cur, 0) > 0:
                    rates[cur] = round(1.0 / api_rates[cur], 2)
            print("[환율] 실시간 원화(KRW) 환율 조회 성공:", rates)
            return rates
    except Exception:
        pass
    print("[환율] 기본 환율 적용:", rates)
    return rates


def parse_price(val) -> float:
    if pd.isna(val):
        return 0.0
    cleaned = re.sub(r"[^0-9.]", "", str(val))
    return float(cleaned) if cleaned else 0.0


def main():
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    city_urls = fetch_latest_city_urls()
    print(f"[2/3] 발견된 아시아 도시 URL ({len(city_urls)}/5개):", list(city_urls.keys()))

    krw_rates = fetch_krw_rates()
    frames = []

    for slug, file_url in city_urls.items():
        meta = TARGET_CITIES[slug]
        gz_path = RAW_DIR / f"{slug}_listings.csv.gz"
        print(f"  -> {meta['city']} 다운로드 중: {file_url}")
        with requests.get(file_url, headers=HEADERS, stream=True, timeout=60) as r:
            r.raise_for_status()
            with open(gz_path, "wb") as f:
                for chunk in r.iter_content(chunk_size=1024 * 256):
                    if chunk:
                        f.write(chunk)

        df = pd.read_csv(gz_path, compression="gzip", low_memory=False)
        cols = [c for c in KEEP_COLS if c in df.columns]
        df = df[cols].copy()
        df["city"] = meta["city"]
        df["currency"] = meta["currency"]
        df["price_local"] = df["price"].apply(parse_price)
        df["price_krw"] = (df["price_local"] * krw_rates[meta["currency"]]).round(0)

        if "neighbourhood_cleansed" in df.columns:
            df = df.rename(columns={"neighbourhood_cleansed": "neighbourhood"})

        if len(df) > MAX_ROWS_PER_CITY:
            df = df.sample(n=MAX_ROWS_PER_CITY, random_state=42)

        print(f"     수집 완료: {meta['city']} {len(df)}건")
        frames.append(df)

    if not frames:
        raise RuntimeError("수집된 도시 데이터가 없습니다.")

    merged = pd.concat(frames, ignore_index=True)
    merged.to_csv(OUT_CSV, index=False, encoding="utf-8-sig")
    print(f"[3/3] 통합 원본 CSV 저장 완료: {OUT_CSV} (총 {len(merged)}건)")


if __name__ == "__main__":
    main()
