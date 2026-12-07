"""
나의 공유 공간 (Streamlit + Supabase)
- 로그인: 관리자(Secrets) / 회원(가입 신청 → 관리자 승인)
- 메뉴: 공유 달력, 사진첩, Q&A, (관리자) 회원 관리
- 자료는 Supabase(무료 DB + 파일 저장소)에 저장돼서 앱이 재시작돼도 사라지지 않아요.
"""
import calendar
import datetime as dt
import hashlib
import hmac
import html
import os
import re
import uuid

import streamlit as st
from supabase import create_client

st.set_page_config(page_title="나의 공유 공간", page_icon="📅", layout="wide")

KST = dt.timezone(dt.timedelta(hours=9))
WEEK = ["월", "화", "수", "목", "금", "토", "일"]
WEEK_SUN = ["일", "월", "화", "수", "목", "금", "토"]


# ─────────────────────────────────────────────
# 1. Supabase 연결 (주소와 키는 Secrets에만 보관)
# ─────────────────────────────────────────────
def clean_url(raw: str) -> str:
    """흔한 실수를 자동으로 고쳐요: 앞뒤 빈칸, 끝의 /, 대시보드 주소를 붙여 넣은 경우"""
    u = raw.strip().strip('"').strip("'").rstrip("/")
    low = u.lower()
    m = re.search(r"supabase\.com/dashboard/project/([a-z0-9]+)", low)
    if m:                                   # 브라우저 주소창을 복사한 경우 → API 주소로 바꿈
        return f"https://{m.group(1)}.supabase.co"
    m = re.search(r"([a-z0-9]+)\.supabase\.(co|in)", low)
    if m:                                   # 뒤에 /rest/v1 등이 붙었거나 대문자가 섞인 경우
        return f"https://{m.group(1)}.supabase.{m.group(2)}"
    if u and not u.startswith("http"):
        u = "https://" + u
    return u


def secret(name):
    try:
        return str(st.secrets[name]).strip().strip('"').strip("'")
    except Exception:
        return ""


def setup_error(msg, detail=""):
    st.error("⚠️ 저장소(Supabase) 연결 설정에 문제가 있어요.")
    st.markdown(msg)
    if detail:
        with st.expander("자세한 오류 (관리자용)"):
            st.code(detail)
    st.caption("Streamlit → 내 앱 ⋮ → Settings → Secrets 에서 고친 뒤 Save 하면 1분 뒤 다시 시작돼요.")
    st.stop()


@st.cache_resource
def get_db(url, key):
    return create_client(url, key)


URL, KEY = clean_url(secret("SUPABASE_URL")), secret("SUPABASE_KEY")
if not URL or not KEY:
    setup_error("Secrets에 `SUPABASE_URL` 또는 `SUPABASE_KEY` 줄이 없어요. 이름이 대문자로 정확한지, 따옴표가 곧은 따옴표(\")인지 확인해 주세요.")
if "여기에" in URL or "xxxx" in URL:
    setup_error("`SUPABASE_URL`에 **예시 글자가 그대로** 들어 있어요. Supabase → Project Settings → Data API → **Project URL**을 복사해서 바꿔 넣어 주세요.")
if not re.fullmatch(r"https://[a-z0-9]+\.supabase\.(co|in)", URL):
    setup_error(f"`SUPABASE_URL` 모양이 이상해요. `https://영문숫자.supabase.co` 모양이어야 해요.\n\n지금 값의 앞부분: `{URL[:30]}…`")
def is_public_key(k):
    if k.startswith("sb_publishable_"):
        return True
    try:
        import base64
        return k.startswith("eyJ") and '"anon"' in base64.urlsafe_b64decode(k.split(".")[1] + "==").decode("utf-8", "ignore")
    except Exception:
        return False


if "여기에" in KEY or "xxxx" in KEY:
    setup_error("`SUPABASE_KEY`에 **예시 글자가 그대로** 들어 있어요. Supabase → Project Settings → API Keys의 **Secret 키**로 바꿔 넣어 주세요.")
if is_public_key(KEY):
    setup_error("`SUPABASE_KEY`에 **공개용(publishable/anon) 키**가 들어갔어요. **Secret 키**(`sb_secret_…`) 또는 Legacy 탭의 **service_role** 키(`eyJ…`)로 바꿔 주세요.")

try:
    db = get_db(URL, KEY)
    db.table("users").select("id").limit(1).execute()      # 실제로 한 번 접속해 보기
except Exception as e:
    text = str(e)
    if "42501" in text or "permission denied" in text:
        hint = ("연결과 키는 정상이에요. 다만 **앱에 표 사용 권한이 없어요.** Supabase SQL Editor에서 "
                "`supabase_setup.sql` 맨 아래의 `grant …` 5줄을 Run 해 주세요.")
    elif "Invalid API key" or "401" in text or "JWT" in text or "Invalid" in text:
        hint = ("`SUPABASE_KEY`가 맞지 않아요. 키를 다시 복사해 붙여 넣어 주세요.\n\n"
                "새 형식 키(`sb_secret_…`)에서 계속 이 오류가 나면, Supabase → Project Settings → API Keys → "
                "**Legacy API keys** 탭의 **service_role** 키(`eyJ…`)로 바꿔 보세요.")
    elif "relation" in text or "does not exist" in text or "PGRST205" in text:
        hint = "연결은 됐는데 **표(users 등)가 없어요.** Supabase SQL Editor에서 `supabase_setup.sql` 내용을 다시 Run 해 주세요."
    elif "Name or service not known" in text or "resolve" in text or "ConnectError" in text:
        hint = "`SUPABASE_URL` 주소로 접속이 안 돼요. Project Settings → Data API → **Project URL**을 다시 복사해 주세요."
    else:
        hint = "URL과 키를 다시 한 번 확인해 주세요."
    get_db.clear()
    setup_error(hint, f"{type(e).__name__}: {text[:500]}")


def rows(table, order="created_at", desc=True, **eq):
    q = db.table(table).select("*")
    for k, v in eq.items():
        q = q.eq(k, v)
    return q.order(order, desc=desc).execute().data or []


# ─────────────────────────────────────────────
# 2. 비밀번호 암호화 (원래 비밀번호는 저장하지 않아요)
# ─────────────────────────────────────────────
def hash_pw(pw: str) -> str:
    salt = os.urandom(16)
    h = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt, 200_000)
    return salt.hex() + ":" + h.hex()


def check_pw(pw: str, stored: str) -> bool:
    try:
        salt_hex, h_hex = stored.split(":")
        h = hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt_hex), 200_000)
        return hmac.compare_digest(h.hex(), h_hex)
    except Exception:
        return False


# ─────────────────────────────────────────────
# 3. 로그인 화면
# ─────────────────────────────────────────────
def login_page():
    st.title("🔒 나의 공유 공간")
    st.caption("관리자가 승인한 사람만 들어올 수 있어요.")

    fails = st.session_state.get("fails", 0)
    locked_until = st.session_state.get("locked_until")
    if locked_until and dt.datetime.now() < locked_until:
        st.error("비밀번호를 5번 틀려서 1분 동안 잠겼어요. 잠시 뒤 다시 해 주세요.")
        return

    tab_login, tab_join = st.tabs(["로그인", "가입 신청"])

    with tab_login:
        with st.form("login"):
            uid = st.text_input("아이디")
            pw = st.text_input("비밀번호", type="password")
            ok = st.form_submit_button("로그인", type="primary")
        if ok:
            user = None
            if uid == st.secrets["ADMIN_ID"] and hmac.compare_digest(pw, st.secrets["ADMIN_PASSWORD"]):
                user = {"username": uid, "name": "관리자", "admin": True}
            else:
                found = rows("users", username=uid)
                if found and check_pw(pw, found[0]["pw_hash"]):
                    if found[0]["status"] == "approved":
                        user = {"username": uid, "name": found[0]["name"], "admin": False}
                    elif found[0]["status"] == "pending":
                        st.warning("아직 관리자 승인 전이에요. 승인되면 로그인할 수 있어요.")
                        return
                    else:
                        st.error("사용이 중지된 계정이에요. 관리자에게 문의해 주세요.")
                        return
            if user:
                st.session_state.update(user=user, fails=0)
                st.rerun()
            else:
                fails += 1
                st.session_state["fails"] = fails
                if fails >= 5:
                    st.session_state["locked_until"] = dt.datetime.now() + dt.timedelta(seconds=60)
                    st.session_state["fails"] = 0
                st.error(f"아이디 또는 비밀번호가 틀렸어요. ({fails}/5)")

    with tab_join:
        with st.form("join", clear_on_submit=True):
            nuid = st.text_input("사용할 아이디 (영문·숫자)")
            nname = st.text_input("이름 (다른 사람에게 보이는 이름)")
            npw = st.text_input("비밀번호 (8자 이상)", type="password")
            npw2 = st.text_input("비밀번호 확인", type="password")
            sent = st.form_submit_button("가입 신청", type="primary")
        if sent:
            if not (nuid.isalnum() and nuid.isascii()):
                st.error("아이디는 영문과 숫자만 쓸 수 있어요.")
            elif nuid == st.secrets["ADMIN_ID"] or rows("users", username=nuid):
                st.error("이미 있는 아이디예요.")
            elif not nname.strip():
                st.error("이름을 적어 주세요.")
            elif len(npw) < 8 or npw != npw2:
                st.error("비밀번호는 8자 이상, 두 칸이 같아야 해요.")
            else:
                db.table("users").insert({"username": nuid, "name": nname.strip(),
                                          "pw_hash": hash_pw(npw), "status": "pending"}).execute()
                st.success("가입 신청을 보냈어요. 관리자가 승인하면 로그인할 수 있어요.")


# ─────────────────────────────────────────────
# 4. 공유 달력
# ─────────────────────────────────────────────
CAL_CSS = """
<style>
.mcal{width:100%;border-collapse:separate;border-spacing:3px;table-layout:fixed}
.mcal th{font-size:13px;padding:4px 0;color:#555}
.mcal th.sun,.mcal td.sun .dn{color:#e0245e}.mcal th.sat,.mcal td.sat .dn{color:#1d6fd8}
.mcal td{vertical-align:top;height:92px;background:#f4f7fb;border-radius:8px;padding:4px 5px;overflow:hidden}
.mcal td.out{opacity:.35}
.mcal td.today{outline:2px solid #1d6fd8}
.mcal .dn{font-size:13px;font-weight:700}
.mcal .ev{display:block;font-size:11.5px;line-height:1.35;margin-top:2px;padding:1px 4px;border-radius:4px;
  background:#dbe8ff;color:#123;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.mcal .more{font-size:11px;color:#666}
@media (max-width:640px){.mcal td{height:64px;padding:2px 3px}.mcal .ev{font-size:10px;padding:0 2px}.mcal .dn{font-size:12px}}
@media (prefers-color-scheme:dark){.mcal td{background:#1c2733}.mcal th{color:#aaa}.mcal .ev{background:#24456e;color:#fff}}
</style>
"""


def month_html(m, by_day, today):
    """한 달을 7칸 표로 그려요 (휴대폰에서도 7칸 그대로 보여요)"""
    head = "".join(f'<th class="{"sun" if w == "일" else "sat" if w == "토" else ""}">{w}</th>' for w in WEEK_SUN)
    body = ""
    for week in calendar.Calendar(firstweekday=6).monthdatescalendar(m.year, m.month):
        body += "<tr>"
        for d in week:
            cls = []
            if d.month != m.month: cls.append("out")
            if d == today: cls.append("today")
            if d.weekday() == 6: cls.append("sun")
            if d.weekday() == 5: cls.append("sat")
            evs = by_day.get(d.isoformat(), []) if d.month == m.month else []
            chips = "".join(
                f'<span class="ev" title="{html.escape(e["title"])}">'
                f'{html.escape((e.get("ev_time") or "") + " " + e["title"]).strip()}</span>' for e in evs[:3])
            more = f'<span class="more">+{len(evs) - 3}</span>' if len(evs) > 3 else ""
            body += f'<td class="{" ".join(cls)}"><span class="dn">{d.day}</span>{chips}{more}</td>'
        body += "</tr>"
    return CAL_CSS + f'<table class="mcal"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>'


def calendar_page(me):
    st.header("📅 공유 달력")
    today = dt.datetime.now(KST).date()
    if "cal_month" not in st.session_state:
        st.session_state.cal_month = today.replace(day=1)
    m = st.session_state.cal_month

    c1, c2, c3 = st.columns([1, 2, 1])
    if c1.button("◀", use_container_width=True, help="이전 달"):
        st.session_state.cal_month = (m - dt.timedelta(days=1)).replace(day=1); st.rerun()
    c2.markdown(f"<h3 style='text-align:center;margin:0'>{m.year}년 {m.month}월</h3>", unsafe_allow_html=True)
    if c3.button("▶", use_container_width=True, help="다음 달"):
        st.session_state.cal_month = (m + dt.timedelta(days=32)).replace(day=1); st.rerun()
    if m != today.replace(day=1) and st.button("오늘로 돌아가기"):
        st.session_state.cal_month = today.replace(day=1); st.rerun()

    last = calendar.monthrange(m.year, m.month)[1]
    evs = (db.table("events").select("*")
           .gte("ev_date", m.isoformat()).lte("ev_date", m.replace(day=last).isoformat())
           .order("ev_time").execute().data or [])
    by_day = {}
    for e in evs:
        by_day.setdefault(e["ev_date"], []).append(e)

    st.markdown(month_html(m, by_day, today), unsafe_allow_html=True)
    st.caption(f"이번 달 일정 {len(evs)}개 · 파란 테두리가 오늘이에요.")

    st.divider()
    left, right = st.columns(2)
    with left:
        default_day = today if m == today.replace(day=1) else m
        pick = st.date_input("📌 날짜별 일정 자세히 보기", value=default_day)
        day_evs = rows("events", order="ev_time", desc=False, ev_date=pick.isoformat())
        if not day_evs:
            st.info("이 날은 일정이 없어요.")
        for e in day_evs:
            with st.container(border=True):
                st.markdown(f"**{e.get('ev_time') or '종일'} · {e['title']}**")
                if e.get("memo"):
                    st.write(e["memo"])
                st.caption(f"{e['author']} 작성")
                if me["admin"] or e.get("author_id") == me["username"]:
                    if st.button("삭제", key=f"evdel{e['id']}"):
                        db.table("events").delete().eq("id", e["id"]).execute(); st.rerun()
    with right:
        with st.form("ev_add", clear_on_submit=True):
            st.markdown("**✏️ 새 일정 쓰기**")
            title = st.text_input("제목")
            d = st.date_input("날짜", value=today)
            all_day = st.checkbox("종일", value=True)
            t = st.time_input("시간 (종일 체크를 끄면 적용)", value=dt.time(9, 0))
            memo = st.text_area("메모")
            if st.form_submit_button("저장", type="primary"):
                if title.strip():
                    db.table("events").insert({
                        "ev_date": d.isoformat(), "ev_time": None if all_day else t.strftime("%H:%M"),
                        "title": title.strip(), "memo": memo.strip(),
                        "author": me["name"], "author_id": me["username"]}).execute()
                    st.session_state.cal_month = d.replace(day=1)
                    st.success("저장했어요."); st.rerun()
                else:
                    st.error("제목을 적어 주세요.")


# ─────────────────────────────────────────────
# 4-2. 공지사항 (쓰기는 관리자만, 읽기는 모두)
# ─────────────────────────────────────────────
def notice_page(me):
    st.header("📢 공지사항")
    if me["admin"]:
        with st.expander("✏️ 공지 쓰기 (관리자)"):
            with st.form("notice_add", clear_on_submit=True):
                title = st.text_input("제목")
                body = st.text_area("내용", height=160)
                pinned = st.checkbox("📌 맨 위에 고정")
                if st.form_submit_button("올리기", type="primary"):
                    if title.strip():
                        db.table("notices").insert({"title": title.strip(), "body": body.strip(),
                                                    "pinned": pinned, "author": me["name"],
                                                    "author_id": me["username"]}).execute()
                        st.success("공지를 올렸어요."); st.rerun()
                    else:
                        st.error("제목을 적어 주세요.")

    items = rows("notices")
    items.sort(key=lambda n: not n.get("pinned"))  # 고정 공지를 먼저 (나머지는 최신순 유지)
    if not items:
        st.info("아직 공지가 없어요.")
    for i, n in enumerate(items):
        label = ("📌 " if n.get("pinned") else "") + n["title"]
        date = str(n.get("created_at", ""))[:10]
        with st.expander(f"{label}  ·  {date}", expanded=(i == 0)):
            st.write(n.get("body") or "")
            st.caption(f"{n['author']} 작성")
            if me["admin"]:
                b1, b2, _ = st.columns([1, 1, 4])
                if b1.button("고정 해제" if n.get("pinned") else "📌 고정", key=f"pin{n['id']}"):
                    db.table("notices").update({"pinned": not n.get("pinned")}).eq("id", n["id"]).execute(); st.rerun()
                if b2.button("삭제", key=f"ndel{n['id']}"):
                    db.table("notices").delete().eq("id", n["id"]).execute(); st.rerun()


# ─────────────────────────────────────────────
# 5. 사진첩 (파일은 Supabase Storage의 비공개 'photos' 통에 저장)
# ─────────────────────────────────────────────
@st.cache_data(ttl=600, show_spinner=False)
def photo_bytes(path):
    return db.storage.from_("photos").download(path)


def photos_page(me):
    st.header("🖼 사진첩")
    with st.form("up", clear_on_submit=True):
        files = st.file_uploader("사진 고르기 (여러 장 가능)", type=["jpg", "jpeg", "png", "gif", "webp"],
                                 accept_multiple_files=True)
        cap = st.text_input("설명 (선택)")
        if st.form_submit_button("올리기", type="primary") and files:
            for f in files:
                ext = f.name.rsplit(".", 1)[-1].lower()
                path = f"{uuid.uuid4().hex}.{ext}"
                db.storage.from_("photos").upload(path=path, file=f.getvalue(),
                                                  file_options={"content-type": f.type or "image/jpeg"})
                db.table("photos").insert({"path": path, "caption": cap.strip(), "author": me["name"], "author_id": me["username"]}).execute()
            st.success(f"{len(files)}장을 올렸어요."); st.rerun()

    pics = rows("photos")
    if not pics:
        st.info("아직 올린 사진이 없어요.")
    cols = st.columns(3)
    for i, p in enumerate(pics):
        with cols[i % 3].container(border=True):
            try:
                st.image(photo_bytes(p["path"]), use_container_width=True)
            except Exception:
                st.warning("사진을 불러오지 못했어요.")
            st.caption(f"{p.get('caption') or ''}  ·  {p['author']}")
            if me["admin"] or p.get("author_id") == me["username"]:
                if st.button("삭제", key=f"pdel{p['id']}"):
                    db.storage.from_("photos").remove([p["path"]])
                    db.table("photos").delete().eq("id", p["id"]).execute(); st.rerun()


# ─────────────────────────────────────────────
# 6. Q&A 게시판
# ─────────────────────────────────────────────
def qna_page(me):
    st.header("💬 Q&A 게시판")
    with st.expander("✏️ 질문 올리기"):
        with st.form("ask", clear_on_submit=True):
            title = st.text_input("제목")
            body = st.text_area("내용")
            if st.form_submit_button("올리기", type="primary") and title.strip():
                db.table("questions").insert({"title": title.strip(), "body": body.strip(),
                                              "author": me["name"], "author_id": me["username"]}).execute()
                st.rerun()

    for q in rows("questions"):
        tag = "✅ 해결됨" if q["solved"] else "⏳ 답변 대기"
        with st.expander(f"{tag}  |  {q['title']}  —  {q['author']}"):
            st.write(q.get("body") or "")
            mine = me["admin"] or q.get("author_id") == me["username"]
            if mine:
                b1, b2, _ = st.columns([1, 1, 4])
                if b1.button("해결 취소" if q["solved"] else "해결로 표시", key=f"sol{q['id']}"):
                    db.table("questions").update({"solved": not q["solved"]}).eq("id", q["id"]).execute(); st.rerun()
                if b2.button("질문 삭제", key=f"qdel{q['id']}"):
                    db.table("questions").delete().eq("id", q["id"]).execute(); st.rerun()
            st.markdown("---")
            for a in rows("answers", desc=False, question_id=q["id"]):
                st.markdown(f"💬 {a['body']}")
                st.caption(a["author"])
            with st.form(f"ans{q['id']}", clear_on_submit=True):
                txt = st.text_area("답변 쓰기", key=f"ta{q['id']}")
                if st.form_submit_button("답변 올리기") and txt.strip():
                    db.table("answers").insert({"question_id": q["id"], "body": txt.strip(),
                                                "author": me["name"], "author_id": me["username"]}).execute()
                    st.rerun()


# ─────────────────────────────────────────────
# 7. 회원 관리 (관리자만)
# ─────────────────────────────────────────────
def members_page():
    st.header("👥 회원 관리")
    users = rows("users")
    label = {"pending": "⏳ 승인 대기", "approved": "✅ 사용 중", "disabled": "⛔ 사용 중지"}
    if not users:
        st.info("아직 가입 신청이 없어요.")
    for u in users:
        with st.container(border=True):
            a, b = st.columns([3, 2])
            a.markdown(f"**{u['name']}** ({u['username']})  ·  {label.get(u['status'], u['status'])}")
            with b:
                c1, c2 = st.columns(2)
                if u["status"] != "approved" and c1.button("승인", key=f"ok{u['id']}", type="primary"):
                    db.table("users").update({"status": "approved"}).eq("id", u["id"]).execute(); st.rerun()
                if u["status"] == "approved" and c1.button("사용 중지", key=f"off{u['id']}"):
                    db.table("users").update({"status": "disabled"}).eq("id", u["id"]).execute(); st.rerun()
                if c2.button("삭제", key=f"del{u['id']}"):
                    db.table("users").delete().eq("id", u["id"]).execute(); st.rerun()


# ─────────────────────────────────────────────
# 8. 화면 시작
# ─────────────────────────────────────────────
me = st.session_state.get("user")
if not me:
    login_page()
    st.stop()

# 접속 중에 사용 중지·삭제되면 바로 로그아웃
if not me["admin"]:
    cur = rows("users", username=me["username"])
    if not cur or cur[0]["status"] != "approved":
        st.session_state.clear(); st.rerun()

with st.sidebar:
    st.markdown(f"### 👋 {me['name']}님")
    menu_list = ["📢 공지사항", "📅 공유 달력", "🖼 사진첩", "💬 Q&A"] + (["👥 회원 관리"] if me["admin"] else [])
    menu = st.radio("메뉴", menu_list, label_visibility="collapsed")
    if st.button("로그아웃"):
        st.session_state.clear(); st.rerun()

if menu.startswith("📢"):
    notice_page(me)
elif menu.startswith("📅"):
    calendar_page(me)
elif menu.startswith("🖼"):
    photos_page(me)
elif menu.startswith("💬"):
    qna_page(me)
else:
    members_page()
