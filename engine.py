from pathlib import Path
from typing import List, Optional
import pandas as pd

AMENITY_MAP = {
    "주방": ["kitchen", "kitchenette"],
    "취사": ["kitchen", "kitchenette"],
    "요리": ["kitchen", "kitchenette"],
    "와이파이": ["wifi"],
    "wifi": ["wifi"],
    "주차": ["parking"],
    "반려동물": ["pets allowed"],
    "애완": ["pets allowed"],
    "수영장": ["pool"],
    "세탁기": ["washer"],
    "에어컨": ["air conditioning"],
    "엘리베이터": ["elevator"],
    "셀프체크인": ["self check-in"],
}

CITY_ALIASES = {
    "도쿄": "Tokyo",
    "tokyo": "Tokyo",
    "방콕": "Bangkok",
    "bangkok": "Bangkok",
    "싱가포르": "Singapore",
    "싱가폴": "Singapore",
    "singapore": "Singapore",
    "타이베이": "Taipei",
    "타이페이": "Taipei",
    "대만": "Taipei",
    "taipei": "Taipei",
    "홍콩": "Hong Kong",
    "hong kong": "Hong Kong",
    "hongkong": "Hong Kong",
}


def load_airbnb_data(csv_path: Path) -> pd.DataFrame:
    df = pd.read_csv(csv_path, low_memory=False)
    for col in ["accommodates", "bedrooms", "beds", "minimum_nights", "number_of_reviews", "price_krw", "review_scores_rating"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)
    if "host_is_superhost" in df.columns:
        df["is_superhost"] = df["host_is_superhost"].astype(str).str.lower().isin(["t", "true", "1", "yes"])
    else:
        df["is_superhost"] = False
    if "amenities" in df.columns:
        df["amenities_lower"] = df["amenities"].fillna("").astype(str).str.lower()
    else:
        df["amenities_lower"] = ""
    if "value_grade" not in df.columns:
        df["value_grade"] = "Standard"
    return df


def normalize_city(city_text: Optional[str]) -> Optional[str]:
    if not city_text:
        return None
    key = city_text.strip().lower()
    return CITY_ALIASES.get(key, city_text.strip())


def has_amenity(amenities_lower: str, keyword: str) -> bool:
    targets = AMENITY_MAP.get(keyword.lower(), [keyword.lower()])
    return any(t in amenities_lower for t in targets)


def search_listings(
    df: pd.DataFrame,
    city: Optional[str] = None,
    guests: int = 1,
    min_beds: int = 1,
    max_price_krw: Optional[int] = None,
    nights: int = 1,
    room_type: Optional[str] = None,
    required_amenities: Optional[List[str]] = None,
    best_only: bool = False,
    superhost_only: bool = False,
    limit: int = 5,
) -> pd.DataFrame:
    res = df.copy()

    norm_city = normalize_city(city)
    if norm_city:
        res = res[res["city"].str.lower() == norm_city.lower()]

    if guests > 1:
        res = res[res["accommodates"] >= guests]
    if min_beds > 1:
        res = res[res["beds"] >= min_beds]
    if "minimum_nights" in res.columns:
        res = res[res["minimum_nights"] <= max(1, nights)]
    if max_price_krw is not None and max_price_krw > 0:
        res = res[res["price_krw"] <= max_price_krw]
    if room_type:
        res = res[res["room_type"].str.lower().str.contains(room_type.lower(), na=False)]
    if best_only:
        res = res[res["value_grade"] == "Best"]
    if superhost_only:
        res = res[res["is_superhost"] == True]

    if required_amenities:
        for am in required_amenities:
            res = res[res["amenities_lower"].apply(lambda s: has_amenity(s, am))]

    if res.empty:
        return res

    nights = max(1, nights)
    res = res.copy()
    res["nights_base_krw"] = (res["price_krw"] * nights).round(0).astype(int)
    res["service_fee_krw"] = (res["nights_base_krw"] * 0.14).round(0).astype(int)
    res["total_krw"] = (res["nights_base_krw"] + res["service_fee_krw"]).astype(int)
    res["grade_rank"] = res["value_grade"].map({"Best": 0, "Good": 1, "Standard": 2}).fillna(2)

    res = res.sort_values(
        by=["grade_rank", "review_scores_rating", "number_of_reviews", "price_krw"],
        ascending=[True, False, False, True],
    )
    return res.head(limit)


def get_city_summary(df: pd.DataFrame, city: Optional[str] = None) -> dict:
    sub = df
    norm_city = normalize_city(city)
    if norm_city:
        sub = df[df["city"].str.lower() == norm_city.lower()]
    if sub.empty:
        return {"count": 0, "avg_price_krw": 0, "best_count": 0, "top_neighbourhood": "-"}
    return {
        "count": int(len(sub)),
        "avg_price_krw": int(round(sub["price_krw"].mean())),
        "best_count": int((sub["value_grade"] == "Best").sum()),
        "top_neighbourhood": str(sub["neighbourhood"].value_counts().index[0]) if "neighbourhood" in sub.columns else "-",
    }
