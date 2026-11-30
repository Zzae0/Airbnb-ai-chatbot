import os
import re
from typing import Dict, List, Tuple
import pandas as pd
from engine import AMENITY_MAP, CITY_ALIASES, get_city_summary, search_listings

try:
    from google import genai
    HAS_GENAI = True
except ImportError:
    HAS_GENAI = False


def parse_user_query(text: str, prev_filters: dict = None) -> Tuple[dict, bool]:
    lower = text.lower()
    filters = dict(prev_filters) if prev_filters else {
        "city": None,
        "guests": 2,
        "min_beds": 1,
        "nights": 1,
        "max_price_krw": None,
        "required_amenities": [],
        "best_only": False,
        "superhost_only": False,
    }

    is_new_search = False

    for alias, canonical in CITY_ALIASES.items():
        if alias in lower:
            filters["city"] = canonical
            is_new_search = True
            break

    m_guests = re.search(r"(\d+)\s*(?:명|인)", text)
    if m_guests:
        filters["guests"] = max(1, min(16, int(m_guests.group(1))))
        is_new_search = True

    m_nights = re.search(r"(\d+)\s*박", text)
    if m_nights:
        filters["nights"] = max(1, min(30, int(m_nights.group(1))))
        is_new_search = True

    m_beds = re.search(r"(?:침대|베드)\s*(\d+)\s*개?", text)
    if m_beds:
        filters["min_beds"] = max(1, int(m_beds.group(1)))
        is_new_search = True

    m_man = re.search(r"(\d+(?:\.\d+)?)\s*만\s*원?", text)
    m_won = re.search(r"(\d{4,7})\s*원", text)
    if m_man:
        filters["max_price_krw"] = int(float(m_man.group(1)) * 10000)
        is_new_search = True
    elif m_won:
        filters["max_price_krw"] = int(m_won.group(1))
        is_new_search = True

    found_amenities: List[str] = []
    for kw in AMENITY_MAP:
        if kw in lower and kw not in found_amenities:
            found_amenities.append(kw)
    if found_amenities:
        filters["required_amenities"] = found_amenities
        is_new_search = True

    if any(k in lower for k in ["가성비", "best", "추천", "찾아줘", "알려줘", "보여줘"]):
        if "가성비" in lower or "best" in lower:
            filters["best_only"] = True
        if any(k in lower for k in ["추천", "찾아줘", "보여줘"]) and filters["city"]:
            is_new_search = True

    if "슈퍼호스트" in lower or "superhost" in lower:
        filters["superhost_only"] = True
        is_new_search = True

    return filters, is_new_search


def format_listings_context(res_df: pd.DataFrame) -> str:
    if res_df.empty:
        return "조건에 맞는 숙소가 없습니다."
    rows = []
    for idx, (_, r) in enumerate(res_df.iterrows(), start=1):
        am_preview = str(r.get("amenities", ""))[:180]
        rows.append(
            f"{idx}. {r['name']} | 도시: {r['city']} ({r.get('neighbourhood', '-')}) | "
            f"등급: {r.get('value_grade', '-')} | 방타입: {r.get('room_type', '-')} | "
            f"최대인원: {int(r.get('accommodates', 0))}명 | 침실: {int(r.get('bedrooms', 0))}개 | "
            f"침대: {int(r.get('beds', 0))}개 | 욕실: {r.get('bathrooms_text', '-')} | "
            f"1박: {int(r['price_krw']):,}원 | 총액(수수료포함): {int(r['total_krw']):,}원 | "
            f"평점: {r.get('review_scores_rating', '-')} (리뷰 {int(r.get('number_of_reviews', 0))}개) | "
            f"슈퍼호스트: {'예' if r.get('is_superhost') else '아니오'} | 편의시설: {am_preview}"
        )
    return "\n".join(rows)


def build_fallback_reply(user_text: str, df: pd.DataFrame, res_df: pd.DataFrame, filters: dict) -> str:
    if res_df.empty:
        city_name = filters.get("city") or "선택하신 조건"
        return f"{city_name}에서 입력하신 조건을 모두 만족하는 숙소를 찾지 못했습니다. 예산이나 침대 수, 편의시설 조건을 조금 완화해서 다시 물어봐 주세요."

    city_name = filters.get("city") or res_df.iloc[0]["city"]
    summary = get_city_summary(df, city_name)
    top = res_df.iloc[0]
    lines = [
        f"{city_name} 숙소 {summary['count']:,}개(평균 {summary['avg_price_krw']:,}원/박) 중 조건에 맞는 TOP {len(res_df)}곳을 찾았습니다.",
        f"1순위 추천은 '{top['name']}'({top.get('neighbourhood', '-')}, KNIME 등급 {top.get('value_grade', '-')})이며, 1박 {int(top['price_krw']):,}원(총 {int(top['total_krw']):,}원), 침대 {int(top.get('beds', 0))}개, 평점 {top.get('review_scores_rating', '-')}점입니다.",
    ]
    if len(res_df) >= 2:
        second = res_df.iloc[1]
        lines.append(
            f"대안으로는 '{second['name']}'(1박 {int(second['price_krw']):,}원, 평점 {second.get('review_scores_rating', '-')}점)도 좋습니다. 아래 카드에서 상세 정보와 링크를 확인해 보세요."
        )
    return "\n\n".join(lines)


def generate_chat_reply(
    api_key: str,
    user_text: str,
    df: pd.DataFrame,
    res_df: pd.DataFrame,
    filters: dict,
    chat_history: List[dict],
) -> str:
    if not api_key or not HAS_GENAI:
        return build_fallback_reply(user_text, df, res_df, filters)

    context_str = format_listings_context(res_df)
    recent_turns = "\n".join(
        f"{'사용자' if m['role'] == 'user' else 'AI'}: {m['content'][:200]}"
        for m in chat_history[-4:]
    )

    prompt = f"""당신은 아시아 5개 도시(도쿄, 방콕, 싱가포르, 타이베이, 홍콩) 에어비앤비 숙소 추천 AI 챗봇입니다.
반드시 아래 [검색된 실제 숙소 데이터]만 근거로 3~5문장 이내로 친절하고 명확하게 한국어로 답변하세요.
데이터에 없는 시설이나 수치는 지어내지 말고 "제공된 데이터에 해당 정보가 없습니다"라고 답하세요.
마크다운 강조 기호(**, *, #)는 쓰지 마세요.

[적용된 검색 조건]
{filters}

[검색된 실제 숙소 데이터]
{context_str}

[최근 대화]
{recent_turns}

[사용자 질문]
{user_text}
"""
    try:
        client = genai.Client(api_key=api_key)
        try:
            cfg = genai.types.GenerateContentConfig(
                thinking_config=genai.types.ThinkingConfig(thinking_budget=0),
                max_output_tokens=350,
            )
            res = client.models.generate_content(model="gemini-3.8-flash", contents=prompt, config=cfg)
        except Exception:
            res = client.models.generate_content(model="gemini-3.8-flash", contents=prompt)
        return res.text.replace("**", "").strip()
    except Exception:
        return build_fallback_reply(user_text, df, res_df, filters)
