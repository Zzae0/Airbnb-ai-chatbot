# Airbnb AI Advisor — 아시아 5개 도시 숙소 추천 AI 챗봇
대학교 중간대체 프로젝트입니다.
[Inside Airbnb](https://insideairbnb.com/get-the-data/)에서 아시아 5개 인기 여행지(도쿄·방콕·싱가포르·타이베이·홍콩) 최신 데이터를 웹 크롤링으로 수집하고, PC KNIME으로 정제·시각화·AutoML 예측 모델링을 거친 뒤 **Streamlit + Gemini API(`gemini-3.8-flash`)** 대화형 챗봇으로 맞춤 숙소를 추천합니다.

## 핵심 기능
1. **실시간 데이터 크롤링 (`collect_airbnb.py`)**: `Requests` + `BeautifulSoup`으로 Inside Airbnb 최신 `listings.csv.gz` 링크 자동 수집 및 실시간 환율 API(`open.er-api.com`) 기반 원화(`price_krw`) 환산 (총 15,000건)
2. **KNIME 데이터 정제 및 AutoML**: 이상치·결측치 처리(6,854건), 도시별 평균가/가격 대비 평점 시각화, `Rule Engine` + `Decision Tree` 가성비 등급(`Best` / `Standard`) 예측 모델 구축(정확도 **70.8%**)
3. **대화형 AI 숙소 추천 챗봇 (`chatbot.py`, `app.py`)**: 자연어 조건 파싱(도시·인원·숙박일·침대 수·예산·편의시설) + 추천 숙소 TOP 3 카드 + 수수료(14%) 포함 총액 차트 + 후속 질의응답

## 프로젝트 구조
```text
airbnb_chatbot/
├── collect_airbnb.py        # Inside Airbnb 웹 크롤러 + 실시간 환율 연동
├── engine.py                # KNIME 정제 CSV 로더, 조건 필터링 및 총액 계산 엔진
├── test_engine.py           # 엔진 단위 테스트 (8건 통과)
├── chatbot.py               # 자연어 조건 파서 및 Gemini API 응답 생성
├── app.py                   # Streamlit 대화형 챗봇 UI
├── requirements.txt
└── data/
    ├── airbnb_raw.csv       # 크롤링 원본 통합 데이터 (15,000건)
    └── airbnb_cleaned.csv   # KNIME 정제 및 등급 부여 최종 데이터 (6,854건)
```

## 실행 및 테스트
1. `.streamlit/secrets.toml`에 `GEMINI_API_KEY = "YOUR_API_KEY"` 설정 (미설정 시 데이터 기반 폴백 동작)
2. 단위 테스트 및 웹 앱 실행:
   - `source venv/bin/activate`
   - `python3 -m unittest test_engine.py -v`
   - `streamlit run app.py`
