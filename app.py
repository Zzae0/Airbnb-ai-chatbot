import os
from pathlib import Path
from dotenv import load_dotenv
import pandas as pd
import streamlit as st
from chatbot import generate_chat_reply, parse_user_query
from engine import get_city_summary, load_airbnb_data, search_listings

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
DATA_PATH = BASE_DIR / "data" / "airbnb_cleaned.csv"

st.set_page_config(
    page_title="Airbnb AI Advisor | 아시아 숙소 추천 챗봇",
    page_icon="🏠",
    layout="wide",
)


@st.cache_data
def get_data() -> pd.DataFrame:
    return load_airbnb_data(DATA_PATH)


def get_api_key() -> str:
    try:
        key = st.secrets.get("GEMINI_API_KEY", "")
        if key:
            return key
    except Exception:
        pass
    return os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or ""


df = get_data()
api_key = get_api_key()

if "messages" not in st.session_state:
    st.session_state.messages = [
        {
            "role": "assistant",
            "content": "안녕하세요! 도쿄·방콕·싱가포르·타이베이·홍콩 6,854개 실제 에어비앤비 데이터를 분석해 딱 맞는 숙소를 찾아드리는 AI 챗봇입니다. 원하시는 도시, 인원, 예산, 조건을 편하게 말씀해 주세요!",
            "results": None,
        }
    ]
if "last_filters" not in st.session_state:
    st.session_state.last_filters = None
if "last_results" not in st.session_state:
    st.session_state.last_results = pd.DataFrame()
if "pending_prompt" not in st.session_state:
    st.session_state.pending_prompt = None

with st.sidebar:
    st.header("🌏 아시아 5개 도시 데이터")
    st.caption(f"KNIME 정제 숙소: 총 {len(df):,}건 (Decision Tree 정확도 70.8%)")

    for city in ["Bangkok", "Taipei", "Hong Kong", "Tokyo", "Singapore"]:
        s = get_city_summary(df, city)
        st.markdown(f"**{city}** · 평균 {s['avg_price_krw']:,}원/박 (Best {s['best_count']:,}곳)")

    st.subheader("💡 예시 질문 (클릭)")
    examples = [
        "도쿄 4명 3박, 침대 2개 이상 주방 있는 20만원 이하 숙소 추천해줘",
        "방콕 2명 2박, 가성비 좋은 수영장 있는 숙소 알려줘",
        "타이베이 2명 3박, 15만원 이하 와이파이 되는 숙소 찾아줘",
        "싱가포르 3명, 슈퍼호스트 숙소 중에서 추천해줘",
    ]
    for idx, ex in enumerate(examples):
        if st.button(ex, key=f"ex_{idx}", use_container_width=True):
            st.session_state.pending_prompt = ex

    if st.button("🗑️ 대화 초기화", use_container_width=True):
        st.session_state.messages = st.session_state.messages[:1]
        st.session_state.last_filters = None
        st.session_state.last_results = pd.DataFrame()
        st.rerun()

st.title("🏠 아시아 에어비앤비 숙소 추천 AI 챗봇")

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.write(msg["content"])
        res_df = msg.get("results")
        if res_df is not None and not res_df.empty:
            cols = st.columns(min(3, len(res_df)))
            for i, (_, r) in enumerate(res_df.head(3).iterrows()):
                with cols[i]:
                    with st.container(border=True):
                        st.markdown(f"**{i+1}. {r['name'][:32]}**")
                        st.write(f"📍 {r['city']} · {r.get('neighbourhood', '-')}")
                        st.write(f"🏷️ KNIME 등급: {r.get('value_grade', '-')} | ⭐ {r.get('review_scores_rating', '-')} ({int(r.get('number_of_reviews', 0))}개)")
                        st.write(f"🛏️ 최대 {int(r.get('accommodates', 0))}명 · 침대 {int(r.get('beds', 0))}개 · {r.get('bathrooms_text', '-')}")
                        st.write(f"💰 1박 {int(r['price_krw']):,}원 · 총 {int(r['total_krw']):,}원")
                        if pd.notna(r.get("listing_url")):
                            st.link_button("에어비앤비 보기", str(r["listing_url"]), use_container_width=True)

            chart_df = res_df.head(5)[["name", "total_krw"]].copy()
            chart_df["숙소명"] = chart_df["name"].astype(str).str.slice(0, 18)
            chart_df["총액(원)"] = chart_df["total_krw"].astype(int)
            st.vega_lite_chart(
                chart_df[["숙소명", "총액(원)"]],
                {
                    "mark": {"type": "bar", "cornerRadiusEnd": 4, "color": "#ff5a5f"},
                    "encoding": {
                        "y": {"field": "숙소명", "type": "nominal", "sort": "x", "title": None},
                        "x": {"field": "총액(원)", "type": "quantitative", "title": "예상 총 숙박비 (원, 수수료 포함)"},
                    },
                    "config": {"view": {"stroke": "transparent"}},
                },
                use_container_width=True,
            )

user_input = st.chat_input("예: 도쿄 4명 3박, 침대 2개 이상 주방 있는 20만원 이하 숙소 추천해줘")
prompt_to_run = st.session_state.pending_prompt or user_input
st.session_state.pending_prompt = None

if prompt_to_run:
    st.session_state.messages.append({"role": "user", "content": prompt_to_run, "results": None})

    filters, is_new_search = parse_user_query(prompt_to_run, st.session_state.last_filters)
    if is_new_search or st.session_state.last_results.empty:
        res_df = search_listings(
            df,
            city=filters["city"],
            guests=filters["guests"],
            min_beds=filters["min_beds"],
            max_price_krw=filters["max_price_krw"],
            nights=filters["nights"],
            required_amenities=filters["required_amenities"],
            best_only=filters["best_only"],
            superhost_only=filters["superhost_only"],
            limit=5,
        )
        st.session_state.last_filters = filters
        st.session_state.last_results = res_df
    else:
        res_df = st.session_state.last_results

    with st.spinner("실제 숙소 데이터를 분석해 답변을 생성 중입니다..."):
        reply = generate_chat_reply(
            api_key,
            prompt_to_run,
            df,
            res_df,
            filters,
            st.session_state.messages,
        )

    st.session_state.messages.append({
        "role": "assistant",
        "content": reply,
        "results": res_df if (is_new_search or len(st.session_state.messages) <= 2) else None,
    })
    st.rerun()
