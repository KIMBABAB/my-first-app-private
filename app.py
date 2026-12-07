import datetime as dt

import streamlit as st

# 1) 화면 기본 설정 (브라우저 탭 이름, 아이콘)
st.set_page_config(page_title="나의 첫 웹앱", page_icon="🌱")

# ---- 비밀번호 잠금 ----
# 비밀번호는 코드에 쓰지 않고, Streamlit 설정의 Secrets 칸에 적어 둬요.
#   예)  app_password = "내비밀번호"
if not st.session_state.get("ok"):
    pw = st.text_input("🔒 비밀번호", type="password")
    if pw and pw == st.secrets.get("app_password", ""):
        st.session_state["ok"] = True
        st.rerun()
    elif pw:
        st.error("비밀번호가 틀렸어요.")
    st.stop()   # 비밀번호가 맞기 전에는 아래 화면을 보여 주지 않아요

st.title("🌱 나의 첫 웹앱")
st.write("내 PC가 꺼져 있어도 열리는 연습용 앱이에요.")

# 2) 탭 두 개 만들기
tab1, tab2 = st.tabs(["🧾 부가세 계산기", "📅 D-day 계산기"])

# ---- 탭 1: 부가세 계산기 ----
with tab1:
    total = st.number_input("합계 금액(부가세 포함, 원)", min_value=0, step=1000, value=110000)
    supply = round(total / 1.1)   # 공급가액
    vat = total - supply          # 부가세
    col1, col2 = st.columns(2)
    col1.metric("공급가액", f"{supply:,}원")
    col2.metric("부가세", f"{vat:,}원")

# ---- 탭 2: D-day 계산기 ----
with tab2:
    target = st.date_input("목표 날짜", value=dt.date.today() + dt.timedelta(days=30))
    days = (target - dt.date.today()).days
    if days > 0:
        st.success(f"D-{days} : {days}일 남았어요.")
    elif days == 0:
        st.success("D-day : 바로 오늘이에요!")
    else:
        st.info(f"D+{-days} : {-days}일 지났어요.")
