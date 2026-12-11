"""
YUNANTAE (Streamlit + Supabase)
- 로그인: 관리자(Secrets) / 회원(가입 신청 → 관리자 승인)
- 메뉴: 홈, 공지사항, 공유 달력(날짜 칸을 누르면 그날 일정 창), 사진첩(앨범·댓글), Q&A, (관리자) 회원 관리
- 😆 이모티콘 반응: 공지·일정·사진에 웃겨요/좋아요/최고예요/놀라워요/슬퍼요/눈물나요 (reactions 표)
- 💬 일정 댓글: 홈 '다가오는 일정'이나 달력에서 일정을 누르면 댓글·반응을 남길 수 있어요 (event_comments 표)
- 🔔 알림: 누가 글·댓글을 쓰면 다른 회원 화면에 알림(팝업 + 종 모양 숫자)이 떠요 (notifications 표)
- 자동 로그인: '로그인 상태 유지'를 켜면 30일 동안 다시 로그인하지 않아도 돼요 (브라우저 쿠키 + login_tokens 표)
- 자료는 Supabase(무료 DB + 파일 저장소)에 저장돼서 앱이 재시작돼도 사라지지 않아요.
"""
import base64
import calendar
import datetime as dt
import hashlib
import hmac
import html
import os
import re
import secrets
import uuid

import streamlit as st
from supabase import create_client

st.set_page_config(page_title="YUNANTAE", page_icon="🎄", layout="wide", initial_sidebar_state="collapsed")

KST = dt.timezone(dt.timedelta(hours=9))
WEEK = ["월", "화", "수", "목", "금", "토", "일"]
WEEK_SUN = ["일", "월", "화", "수", "목", "금", "토"]


APP_NAME = "YUNANTAE"
# (예전 밝은 색 목록 LETTER_COLORS는 더 이상 쓰지 않아 지웠어요 — 모든 곳에서 아래 색을 써요)
LETTER_COLORS_ON_WHITE = ["#e63956", "#f08700", "#e0a800", "#05a87e", "#0f7aa3", "#6a4cf0", "#d9365e", "#16a89c"]  # Y U N A N T A E 글자 색


TITLE_FONT = "Arial,'Helvetica Neue','Segoe UI',sans-serif"   # 달력 이미지와 같은 글꼴


def rainbow(text=APP_NAME, size=46, shadow=True, center=False):
    """글자마다 다른 색으로 칠한 제목 HTML (달력 이미지와 같은 색·글꼴)
    ※ Streamlit은 글자 하나하나의 style에 '!important'가 있으면 style을 통째로 지워 버려서
      (그래서 예전엔 한 가지 색으로만 보였음) 색은 <style> 안의 class로 칠해요."""
    css = "".join(f".ytl .ytl{i}{{color:{c} !important}}" for i, c in enumerate(LETTER_COLORS_ON_WHITE))
    # 어두운 로그인 화면에서는 글자 뒤에 하얀 빛을 살짝 둘러 잘 보이게 해요
    glow = ".ytl.glow span{text-shadow:0 0 2px #fff,0 0 10px rgba(255,255,255,.85),0 0 22px rgba(255,255,255,.45)}"
    spans = "".join(f'<span class="ytl{i % len(LETTER_COLORS_ON_WHITE)}">{html.escape(ch)}</span>'
                    for i, ch in enumerate(text))
    al = "text-align:center;" if center else ""
    return (f"<style>{css}{glow}</style>"
            f'<div class="ytl{" glow" if shadow else ""}" style="{al}font-size:{size}px;font-weight:800;'
            f'letter-spacing:.06em;line-height:1.1;font-family:{TITLE_FONT}">{spans}</div>')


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
    """연결은 서버에서 한 번만 만들고, 그때 실제로 한 번 접속해 봐요 (매 화면마다 다시 확인하지 않아요)"""
    c = create_client(url, key)
    c.table("users").select("id").limit(1).execute()
    return c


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
        return k.startswith("eyJ") and '"anon"' in base64.urlsafe_b64decode(k.split(".")[1] + "==").decode("utf-8", "ignore")
    except Exception:
        return False


if "여기에" in KEY or "xxxx" in KEY:
    setup_error("`SUPABASE_KEY`에 **예시 글자가 그대로** 들어 있어요. Supabase → Project Settings → API Keys의 **Secret 키**로 바꿔 넣어 주세요.")
if is_public_key(KEY):
    setup_error("`SUPABASE_KEY`에 **공개용(publishable/anon) 키**가 들어갔어요. **Secret 키**(`sb_secret_…`) 또는 Legacy 탭의 **service_role** 키(`eyJ…`)로 바꿔 주세요.")

try:
    db = get_db(URL, KEY)
except Exception as e:
    text = str(e)
    if "42501" in text or "permission denied" in text:
        hint = ("연결과 키는 정상이에요. 다만 **앱에 표 사용 권한이 없어요.** Supabase SQL Editor에서 "
                "`supabase_setup.sql` 맨 아래의 `grant …` 5줄을 Run 해 주세요.")
    elif "Invalid API key" in text or "401" in text or "JWT" in text or "Invalid" in text:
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
# 2-1. 자동 로그인 (로그인 상태 유지)
#   - 로그인할 때 긴 무작위 열쇠(토큰)를 만들어 브라우저 쿠키에 넣어 둬요.
#   - DB(login_tokens)에는 열쇠 '원본'이 아니라 암호화한 값만 저장해요.
#   - 다음에 접속하면 쿠키의 열쇠를 DB와 맞춰 보고 맞으면 바로 들어가요.
#   - 로그아웃 / 사용 중지 / 삭제 / 관리자 비밀번호 변경 시 열쇠가 무효가 돼요.
# ─────────────────────────────────────────────
COOKIE_NAME = "yt_auth"
TOKEN_DAYS = 30


def _now_utc():
    return dt.datetime.now(dt.timezone.utc)


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _admin_tag() -> str:
    """관리자 비밀번호가 바뀌면 값이 달라져서, 예전 자동 로그인이 풀려요"""
    return hashlib.sha256(("yunantae:" + secret("ADMIN_PASSWORD")).encode()).hexdigest()[:16]


def issue_token(user):
    """새 열쇠를 만들어 DB에 저장하고 원본을 돌려줘요 (실패하면 None → 자동 로그인만 안 될 뿐 로그인은 됨)"""
    token = secrets.token_urlsafe(32)
    now = _now_utc()
    try:
        db.table("login_tokens").delete().lt("expires_at", now.isoformat()).execute()   # 만료된 열쇠 청소
        db.table("login_tokens").insert({
            "token_hash": _token_hash(token), "username": user["username"], "is_admin": user["admin"],
            "admin_tag": _admin_tag() if user["admin"] else None,
            "expires_at": (now + dt.timedelta(days=TOKEN_DAYS)).isoformat()}).execute()
        return token
    except Exception:
        return None


def user_from_token(token):
    """쿠키의 열쇠로 사용자를 찾아요. 맞지 않거나 만료됐으면 None"""
    try:
        found = (db.table("login_tokens").select("*").eq("token_hash", _token_hash(token))
                 .gt("expires_at", _now_utc().isoformat()).limit(1).execute().data or [])
    except Exception:
        return None
    if not found:
        return None
    t = found[0]
    if t["is_admin"]:
        if t["username"] == secret("ADMIN_ID") and t.get("admin_tag") == _admin_tag():
            return {"username": t["username"], "name": "관리자", "admin": True}
        return None
    u = rows("users", username=t["username"])
    if u and u[0]["status"] == "approved":
        return {"username": u[0]["username"], "name": u[0]["name"], "admin": False}
    return None


def drop_token(token):
    try:
        db.table("login_tokens").delete().eq("token_hash", _token_hash(token)).execute()
    except Exception:
        pass


def drop_user_tokens(username):
    """회원의 모든 기기 자동 로그인 해제 (사용 중지·삭제할 때)"""
    try:
        db.table("login_tokens").delete().eq("username", username).eq("is_admin", False).execute()
    except Exception:
        pass


def read_cookie():
    """서버가 쿠키를 직접 받는 경우(내 PC 실행 등). Streamlit Cloud에서는 쿠키가 전달되지 않아 None이에요."""
    try:
        return st.context.cookies.get(COOKIE_NAME)
    except Exception:
        return None


def _run_js(js, height=None):
    """작은 창(iframe)에서 브라우저 스크립트를 실행해요. height를 안 주면 보이지 않게 해요."""
    st.iframe(js, height=height or 1, width="stretch" if height else 1)   # 보이지 않는 창은 폭도 1px


def write_cookie(value, days):
    """브라우저에 쿠키를 저장(days>0) 또는 삭제(days=0)해요. 화면에는 아무것도 안 보여요."""
    _run_js(f"""<script>
var c = "{COOKIE_NAME}={value}; path=/; max-age={int(days * 86400)}; SameSite=Lax";
try {{ var w = window.parent; w.document.cookie = c + (w.location.protocol === "https:" ? "; Secure" : ""); }}
catch (e) {{ document.cookie = c; }}
</script>""")


def cookie_bridge():
    """Streamlit Cloud용: 브라우저가 쿠키의 열쇠를 읽어 주소(?yt=…)로 앱에 한 번 넘겨줘요.
    앱은 받자마자 주소에서 지우고(뒤로 가기 기록에도 안 남게 replace 사용) DB와 맞춰 봐요."""
    _run_js(f"""<script>
try {{
  // 작은 창은 바깥 화면을 직접 이동시킬 수 없어서, 바깥 화면 안에 스크립트를 넣어 스스로 이동하게 해요
  var w = window.parent, s = w.document.createElement("script");
  s.textContent = 'try{{var m=document.cookie.match(/(?:^|; ){COOKIE_NAME}=([^;]+)/),u=new URL(location.href);' +
    'if(m&&!u.searchParams.has("yt")){{u.searchParams.set("yt",m[1]);location.replace(u.toString());}}}}catch(e){{}}';
  w.document.body.appendChild(s);
}} catch (e) {{}}
</script>""")


def logout():
    tok = st.session_state.get("token")
    if tok:
        drop_token(tok)
    st.session_state.clear()
    st.session_state.update(no_auto=True, clear_cookie=True)   # 쿠키 지우기 + 같은 창에서 바로 재로그인 방지
    st.rerun()


# ─────────────────────────────────────────────
# 2-2. 권한
#   MEMBER_FULL_RIGHTS = True  → 승인된 회원 모두 관리자처럼 남의 사진·댓글·일정·질문·공지까지 쓰기·삭제 가능
#   MEMBER_FULL_RIGHTS = False → 예전처럼 '자기 글만' 삭제 (공지는 관리자만)
#   👥 회원 관리(가입 승인·중지·삭제)는 어느 쪽이든 관리자만 해요.
# ─────────────────────────────────────────────
MEMBER_FULL_RIGHTS = True


def can_edit(me, row=None):
    if me["admin"] or MEMBER_FULL_RIGHTS:
        return True
    return bool(row) and row.get("author_id") == me["username"]


# ─────────────────────────────────────────────
# 2-3. 🔔 알림
#   - 누가 공지·일정·사진·댓글·질문·답변을 쓰면 notifications 표에 한 줄 남겨요.
#   - 로그인해 있는 다른 사람 화면은 30초마다 새 알림을 확인해서 팝업(토스트)으로 보여 줘요.
#   - 상단 🔔 버튼에 '안 읽은 알림' 숫자가 뜨고, 🔔을 열면 모두 읽음(숫자 사라짐) → 하나를 누르면 그 메뉴로 이동 + 창 닫힘.
#   - 어디까지 읽었는지는 사람마다 notif_seen 표에 저장해요 (다른 기기에서도 이어져요).
#   - 표가 없으면 알림만 조용히 꺼지고 나머지 기능은 그대로 돼요.
# ─────────────────────────────────────────────
NOTIF_CHECK_SEC = 30      # 몇 초마다 새 알림을 확인할지
NOTIF_KEEP_DAYS = 30      # 오래된 알림은 자동 정리


def notify(me, menu, msg):
    """알림 한 줄 남기기 (실패해도 글쓰기는 그대로 돼요)"""
    try:
        db.table("notifications").insert({"menu": menu, "message": msg[:120], "author": me["name"],
                                          "author_id": me["username"]}).execute()
        _ticker_items.clear()            # 📣 띠도 바로 새 소식으로
        if secrets.randbelow(20) == 0:   # 가끔 한 번씩 오래된 알림 청소
            old = (_now_utc() - dt.timedelta(days=NOTIF_KEEP_DAYS)).isoformat()
            db.table("notifications").delete().lt("created_at", old).execute()
    except Exception:
        pass


def _short(text, n=30):
    text = " ".join((text or "").split())
    return text[:n] + ("…" if len(text) > n else "")


def _seen_id(username):
    r = db.table("notif_seen").select("last_id").eq("username", username).limit(1).execute().data or []
    return r[0]["last_id"] if r else 0


def _mark_seen(username, last_id):
    db.table("notif_seen").upsert({"username": username, "last_id": last_id,
                                   "updated_at": _now_utc().isoformat()}).execute()


def _tab_title(n):
    """브라우저 탭 제목에 안 읽은 개수 표시: (3) YUNANTAE — 숫자가 바뀔 때만 보내요"""
    if st.session_state.get("_tab_n") == n:
        return
    st.session_state["_tab_n"] = n
    title = f"({n}) {APP_NAME}" if n else APP_NAME
    _run_js(f"""<script>try{{window.parent.document.title={title!r};}}catch(e){{}}</script>""")


def _bell_opened(username):
    """🔔을 열면 = 알림 확인 → 바로 모두 읽음 (빨간 점은 이번에 열린 목록에서만 보여요)"""
    if st.session_state.get("notif_pop"):
        st.session_state["notif_dots"] = st.session_state.get("notif_seen_now", 0)
        try:
            _mark_seen(username, st.session_state.get("notif_top", 0))
        except Exception:
            pass


@st.fragment(run_every=NOTIF_CHECK_SEC)
def notif_bell(me):
    """상단 🔔 — 이 부분만 30초마다 다시 그려져서 다른 화면(쓰던 글 등)은 방해하지 않아요
    - 🔔을 열면 모두 읽음 처리 → 숫자가 바로 사라져요
    - 목록에서 하나를 누르면 그 메뉴로 이동하면서 목록 창도 닫혀요"""
    try:
        items = (db.table("notifications").select("*").neq("author_id", me["username"])
                 .order("id", desc=True).limit(15).execute().data or [])
        seen = _seen_id(me["username"])
    except Exception:
        return                              # 표가 아직 없으면 종을 숨겨요
    unread = [n for n in items if n["id"] > seen]
    top_id = items[0]["id"] if items else 0
    st.session_state.update(notif_top=top_id, notif_seen_now=seen)

    # 새로 들어온 알림 → 팝업
    last_toast = st.session_state.get("notif_toast_id")
    if last_toast is None:                  # 이번 접속 첫 확인: 한꺼번에 띄우지 않고 개수만 알려요
        if unread:
            st.toast(f"🔔 안 읽은 알림이 {len(unread)}개 있어요", icon="🔔")
    else:
        for n in reversed([n for n in items if n["id"] > last_toast][:3]):
            st.toast(f"**{n['author']}** · {n['message']}", icon="🔔", duration="long")
    st.session_state["notif_toast_id"] = top_id
    _tab_title(len(unread))

    if st.session_state.pop("notif_close", False):
        st.session_state["notif_pop"] = False          # 알림을 눌러 이동했으면 목록 창을 닫아요
    dots = st.session_state.get("notif_dots", seen)
    # ⚠ 버튼 글자가 바뀌면 Streamlit이 다른 창으로 여겨 닫아 버려요 → 열려 있는 동안은 연 순간의 숫자 그대로
    k = sum(n["id"] > dots for n in items) if st.session_state.get("notif_pop") else len(unread)
    pop = st.popover(f"🔔 {k}" if k else "🔔", width="content", help="새 글·댓글 알림",
                     key="notif_pop", on_change=_bell_opened, args=(me["username"],))
    if not pop.open:                        # 닫혀 있을 때는 목록을 만들지 않아요 (가볍게)
        return
    with pop:
        if not items:
            st.caption("아직 알림이 없어요.")
        for n in items:
            when = dt.datetime.fromisoformat(n["created_at"].replace("Z", "+00:00")).astimezone(KST)
            dot = "🔴 " if n["id"] > dots else ""
            if st.button(f"{dot}{n['author']} · {n['message']}  ({when:%m/%d %H:%M})",
                         key=f"nt{n['id']}", type="tertiary"):
                st.session_state.update(goto_menu=n.get("menu"), notif_close=True)
                st.rerun(scope="app")


# ─────────────────────────────────────────────
# 2-4. 📣 최근 업데이트 흐르는 띠 (화면 맨 위)
#   - notifications 표에서 메뉴별 가장 최근 소식 1개씩 → "📢 공지사항: … · 📅 일정: … · 🖼 사진첩: …"
#   - 글자가 오른쪽→왼쪽으로 계속 흘러가요. 마우스를 올리면(휴대폰은 누르고 있으면) 잠깐 멈춰요.
#   - 하루 안에 올라온 소식은 빨간 NEW 표시. 1분마다 새로 확인해요.
# ─────────────────────────────────────────────
TICKER_CHECK_SEC = 60
TICKER_DAYS = NOTIF_KEEP_DAYS          # 이 기간 안의 소식만 보여 줘요
TICKER_ORDER = [("📢 공지사항", "📢 공지사항"), ("📅 달력", "📅 일정"),
                ("🖼 사진첩", "🖼 사진첩"), ("💬 Q&A", "💬 Q&A")]
TICKER_CSS = """
<style>
.yt-ticker{display:flex;align-items:center;gap:8px;background:rgba(255,255,255,.93);
  border:1px solid #f1c9cf;border-radius:10px;padding:5px 10px;overflow:hidden;
  box-shadow:0 1px 4px rgba(0,0,0,.12);margin-bottom:2px}
.yt-ticker .yt-tk-head{flex:0 0 auto;background:#c8102e;color:#fff;font-weight:700;
  font-size:12px;border-radius:6px;padding:2px 8px;white-space:nowrap}
.yt-ticker .yt-tk-win{flex:1 1 auto;overflow:hidden;white-space:nowrap;
  mask-image:linear-gradient(90deg,transparent,#000 4%,#000 96%,transparent);
  -webkit-mask-image:linear-gradient(90deg,transparent,#000 4%,#000 96%,transparent)}
.yt-ticker .yt-tk-track{display:inline-block;white-space:nowrap;
  animation:yt-tk-move var(--yt-tk-dur,30s) linear infinite}
.yt-ticker:hover .yt-tk-track,.yt-ticker:active .yt-tk-track{animation-play-state:paused}
.yt-ticker .yt-tk-item{display:inline-block;margin-right:42px;font-size:14px;color:#222}
.yt-ticker .yt-tk-item b{color:#0f5132}
.yt-ticker .yt-tk-meta{color:#888;font-size:12px}
.yt-ticker .yt-tk-new{background:#e63956;color:#fff;font-size:10px;font-weight:700;
  border-radius:4px;padding:0 4px;margin-left:4px;vertical-align:1px}
@media (max-width:640px){.yt-ticker .yt-tk-txt{display:none}.yt-ticker .yt-tk-item{font-size:13px}}
@keyframes yt-tk-move{from{transform:translateX(0)}to{transform:translateX(-50%)}}
@media (prefers-reduced-motion:reduce){.yt-ticker .yt-tk-track{animation-duration:120s}}
</style>"""


@st.cache_data(ttl=TICKER_CHECK_SEC, show_spinner=False)   # 모든 사람이 같은 띠 → 1분 동안 함께 써요
def _ticker_items():
    """메뉴별 가장 최근 소식 1개씩 (최근 순서)"""
    since = (_now_utc() - dt.timedelta(days=TICKER_DAYS)).isoformat()
    data = (db.table("notifications").select("*").gte("created_at", since)
            .order("id", desc=True).limit(200).execute().data or [])
    latest = {}
    for n in data:
        latest.setdefault(n.get("menu"), n)
    out = []
    for menu, label in TICKER_ORDER:
        n = latest.get(menu)
        if n:
            when = dt.datetime.fromisoformat(n["created_at"].replace("Z", "+00:00")).astimezone(KST)
            out.append((when, label, n))
    return sorted(out, key=lambda x: x[0], reverse=True)


@st.fragment(run_every=TICKER_CHECK_SEC)
def update_ticker():
    """화면 맨 위 흐르는 '최근 업데이트' 띠 (표가 없거나 소식이 없으면 조용히 숨김)"""
    try:
        items = _ticker_items()
    except Exception:
        return
    if not items:
        return
    now = dt.datetime.now(KST)
    parts = []
    for when, label, n in items:
        msg = html.escape(n.get("message") or "")
        if msg.startswith("새 공지: "):                 # "공지사항: 새 공지: …" → "공지사항: …"
            msg = msg[len("새 공지: "):]
        new = "<span class='yt-tk-new'>NEW</span>" if now - when < dt.timedelta(days=1) else ""
        parts.append(f"<span class='yt-tk-item'><b>{label}</b>: {msg}{new} "
                     f"<span class='yt-tk-meta'>· {html.escape(n.get('author') or '')} {when:%m/%d %H:%M}</span></span>")
    one = "".join(parts)
    dur = max(18, min(90, len(re.sub("<[^>]+>", "", one)) // 3))   # 글이 길수록 천천히
    st.markdown(TICKER_CSS + f"<div class='yt-ticker'><span class='yt-tk-head'>📣<span class='yt-tk-txt'> 최근 업데이트</span></span>"
                f"<div class='yt-tk-win'><div class='yt-tk-track' style='--yt-tk-dur:{dur}s'>{one}{one}</div></div></div>",
                unsafe_allow_html=True)

# ─────────────────────────────────────────────
# 2-5. 😆 이모티콘 반응 (공지 · 일정 · 사진)
#   - 글 아래 이모티콘 버튼을 누르면 반응이 남고, 한 번 더 누르면 취소돼요 (사람마다 이모티콘별 1번).
#   - 내가 누른 이모티콘은 분홍색으로 보이고, 버튼에 마우스를 올리면 누가 눌렀는지 보여요.
#   - reactions 표에 저장해요. 표가 없으면 반응 버튼만 조용히 숨겨지고 나머지는 그대로예요.
#   - 반응 버튼 부분만 다시 그려서(@st.fragment) 사진첩처럼 무거운 화면도 빠르게 바뀌어요.
# ─────────────────────────────────────────────
REACTIONS = [("😆", "웃겨요"), ("😍", "좋아요"), ("👍", "최고예요"), ("😮", "놀라워요"), ("😢", "슬퍼요"), ("😭", "눈물나요")]
RX_CSS = """<style>
div[class*="st-key-rx_"]{gap:4px !important;flex-wrap:wrap !important}
div[class*="st-key-rx_"] button{min-height:30px !important;height:30px;padding:0 9px !important;border-radius:999px !important;
  font-size:14px !important;line-height:1 !important}
div[class*="st-key-rx_"] button p{font-size:14px !important}
div[class*="st-key-rx_"] button[data-testid="stBaseButton-secondary"]{background:#fff;border:1px solid #dde3ea;color:#33414f}
div[class*="st-key-rx_"] button[data-testid="stBaseButton-primary"]{background:#ffe3e8 !important;border:1px solid #e63956 !important;
  color:#c8102e !important;font-weight:700}
</style>"""


def load_reactions(target, ids):
    """여러 글의 반응을 한 번에 불러와요 → {글 번호: [반응, …]} / 표가 없으면 None"""
    ids = [i for i in ids if i is not None]
    if not ids:
        return {}
    try:
        data = (db.table("reactions").select("*").eq("target", target).in_("target_id", ids)
                .order("created_at").execute().data or [])
    except Exception:
        return None
    out = {}
    for r in data:
        out.setdefault(r["target_id"], []).append(r)
    return out


def drop_reactions(target, ids):
    """글·사진을 지울 때 그 반응도 같이 지워요"""
    ids = [i for i in ids if i is not None]
    if ids:
        try:
            db.table("reactions").delete().eq("target", target).in_("target_id", ids).execute()
        except Exception:
            pass


@st.fragment
def reaction_bar(me, target, tid, rs, where=""):
    """이모티콘 반응 버튼 한 줄. rs = 이 글의 반응 목록 (load_reactions 결과에서 꺼낸 것)
    where = 같은 글이 한 화면에 두 번 나올 때(달력 창 + 아래 목록) 버튼 이름이 겹치지 않게 붙이는 표시"""
    if rs is None:          # reactions 표가 없으면 아무것도 안 그려요
        return
    ck = f"rx_cache_{target}_{tid}"
    rs = st.session_state.get(ck, rs)      # 방금 누른 뒤 다시 그릴 때는 새로 불러온 목록을 써요
    with st.container(horizontal=True, gap="small", key=f"rx_{target}_{tid}_{where}"):
        for emo, label in REACTIONS:
            who = [r for r in rs if r["emoji"] == emo]
            mine = any(r["username"] == me["username"] for r in who)
            names = ", ".join(dict.fromkeys(r["name"] for r in who))
            tip = f"{label} · {names}" if names else f"{label} — 눌러서 반응 남기기"
            if st.button(f"{emo} {len(who)}" if who else emo, key=f"rxb_{target}_{tid}_{where}_{emo}",
                         type="primary" if mine else "secondary", help=tip, width="content"):
                try:
                    if mine:
                        (db.table("reactions").delete().eq("target", target).eq("target_id", tid)
                         .eq("emoji", emo).eq("username", me["username"]).execute())
                    else:
                        db.table("reactions").insert({"target": target, "target_id": tid, "emoji": emo,
                                                      "username": me["username"], "name": me["name"]}).execute()
                except Exception:
                    pass        # 두 번 빨리 눌러 겹친 경우 등은 조용히 넘어가요
                st.session_state[ck] = (load_reactions(target, [tid]) or {}).get(tid, [])
                st.rerun(scope="fragment")


# ─────────────────────────────────────────────
# 2-6. 💬 일정 댓글 (2026-12-08 추가)
#   - 홈 '다가오는 일정'의 일정을 누르면 창이 열리고, 거기서 😆 반응과 💬 댓글을 남길 수 있어요.
#   - 📅 달력의 일정 카드에도 같은 댓글이 보여요.
#   - event_comments 표에 저장해요 (일정을 지우면 댓글도 함께 지워짐). 표가 없으면 댓글만 숨겨요.
# ─────────────────────────────────────────────
def load_event_comments(ids):
    """여러 일정의 댓글을 한 번에 → {일정 번호: [댓글, …]} / 표가 없으면 None"""
    ids = [i for i in ids if i is not None]
    if not ids:
        return {}
    try:
        data = (db.table("event_comments").select("*").in_("event_id", ids)
                .order("created_at").execute().data or [])
    except Exception:
        return None
    out = {}
    for c in data:
        out.setdefault(c["event_id"], []).append(c)
    return out


@st.fragment
def event_comments(me, ev, where, boxed=True):
    """일정 한 개의 댓글 목록 + 쓰기. 이 부분만 다시 그려서(@st.fragment) 창이 닫히지 않아요.
    boxed=True면 '💬 댓글' 접기 상자 안에, False면(홈 일정 창) 바로 펼쳐서 보여 줘요."""
    cs = load_event_comments([ev["id"]])
    if cs is None:              # event_comments 표가 없으면 댓글만 숨겨요
        return
    cs = cs.get(ev["id"], [])
    box = st.expander("💬 댓글 보기 · 쓰기") if boxed else st.container()
    with box:
        if not boxed:
            st.markdown(f"**💬 댓글 {len(cs)}개**")
        if not cs:
            st.caption("첫 댓글을 남겨 보세요.")
        for c in cs:
            when = dt.datetime.fromisoformat(str(c.get("created_at")).replace("Z", "+00:00")).astimezone(KST) \
                if c.get("created_at") else None
            with st.container(key=f"evc_{where}_{c['id']}"):
                st.markdown(f"**{html.escape(c['author'])}** · <span style='color:#8a98a8;font-size:12px'>"
                            f"{when:%m/%d %H:%M}</span>" if when else f"**{html.escape(c['author'])}**",
                            unsafe_allow_html=True)
                st.write(c["body"])
                if can_edit(me, c):
                    if st.button("댓글 삭제", key=f"ecdel{where}{c['id']}", type="tertiary"):
                        db.table("event_comments").delete().eq("id", c["id"]).execute()
                        st.rerun(scope="fragment")
        with st.form(f"ec{where}{ev['id']}", clear_on_submit=True, border=False):
            c1, c2 = st.columns([5, 1], vertical_alignment="bottom")
            txt = c1.text_input("댓글", placeholder="댓글을 적어 보세요", label_visibility="collapsed")
            if c2.form_submit_button("등록", width="stretch") and txt.strip():
                db.table("event_comments").insert({"event_id": ev["id"], "body": txt.strip()[:500],
                                                   "author": me["name"], "author_id": me["username"]}).execute()
                notify(me, "📅 달력", f"일정 '{_short(ev['title'], 15)}'에 댓글: {_short(txt)}")
                st.rerun(scope="fragment")


# ─────────────────────────────────────────────
# 3-0. 배경 (크리스마스 집 사진 bg.webp + 내리는 눈) · 사진 위 글자 디자인
#   - 배경 사진을 바꾸려면 GitHub에 같은 이름(bg.webp)으로 올리면 돼요.
#   - 하얀 바탕이 필요한 상자는 key가 card_ 로 시작하는 테두리 상자(st-key-card_…)예요.
# ─────────────────────────────────────────────
BG_IMAGE = "bg.webp"
LOGIN_ALPHA = 0.45        # 로그인 상자 진하기
SHADOW = "text-shadow:0 1px 2px rgba(0,0,0,.95),0 0 8px rgba(0,0,0,.75) !important"
WHITE_BOX = ('div[class*="st-key-card_"],div[class*="st-key-nrow"],[data-testid="stExpander"],'
             '[data-testid="stForm"],[data-testid="stAlert"]')


@st.cache_data(show_spinner=False)
def bg_image_url():
    """배경 사진을 화면에 바로 넣을 수 있는 data 주소로 (없으면 빈 값)"""
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), BG_IMAGE), "rb") as f:
            return "data:image/webp;base64," + base64.b64encode(f.read()).decode()
    except OSError:
        return ""


@st.cache_data(show_spinner=False)
def christmas_css(mode="login"):
    """mode='login': 가운데 작은 유리 카드 / mode='app': 사진 위에 바로 글자(흰 글씨 + 그림자), 카드·표만 하얗게"""
    photo = bg_image_url()
    bg = (f'[data-testid="stApp"]{{background:url("{photo}") 30% 60% / cover no-repeat fixed,#1a1410}}' if photo
          else '[data-testid="stApp"]{background:#0d2d55}')
    # 내리는 눈: 배경 위치를 바꾸는 대신 판을 통째로 미끄러뜨려(transform) 휴대폰에서도 가볍게 움직여요
    bg += """
[data-testid="stHeader"]{background:transparent}
[data-testid="stApp"]::before,[data-testid="stApp"]::after{content:"";position:fixed;left:0;right:0;bottom:0;
  pointer-events:none;z-index:0;will-change:transform}
[data-testid="stApp"]::before{top:-300px;background-size:400px 300px;opacity:.85;animation:snowA 14s linear infinite;
  background-image:radial-gradient(3px 3px at 20px 30px,#fff,transparent),radial-gradient(2px 2px at 80px 120px,#fff,transparent),
  radial-gradient(3px 3px at 150px 60px,#fff,transparent),radial-gradient(2px 2px at 220px 180px,#fff,transparent),
  radial-gradient(4px 4px at 300px 90px,#fff,transparent),radial-gradient(2px 2px at 360px 220px,#fff,transparent)}
[data-testid="stApp"]::after{top:-400px;background-size:500px 400px;opacity:.6;animation:snowB 22s linear infinite;
  background-image:radial-gradient(5px 5px at 50px 50px,#fff,transparent),radial-gradient(3px 3px at 190px 150px,#fff,transparent),
  radial-gradient(4px 4px at 320px 260px,#fff,transparent)}
@keyframes snowA{to{transform:translate3d(0,300px,0)}}
@keyframes snowB{to{transform:translate3d(0,400px,0)}}
@media (prefers-reduced-motion:reduce){[data-testid="stApp"]::before,[data-testid="stApp"]::after{animation:none}}
"""
    if mode == "login":
        card = f"""
.block-container{{position:relative;z-index:1;max-width:520px;margin-top:4vh;padding:28px 28px 20px;
  background:rgba(8,26,52,{LOGIN_ALPHA});backdrop-filter:blur(2px);-webkit-backdrop-filter:blur(2px);
  border:1px solid rgba(255,255,255,.22);border-radius:22px;box-shadow:0 20px 60px rgba(0,0,0,.35)}}
.block-container,.block-container p,.block-container label,.block-container h1,.block-container span{{color:#fff !important}}
.block-container label,.block-container [data-testid="stCaptionContainer"]{{text-shadow:0 1px 3px rgba(0,0,0,.6)}}
.block-container [data-baseweb="tab"] p{{color:#e8f0ff !important}}
.block-container input{{color:#111 !important}}
"""
    else:
        card = f"""
.block-container{{position:relative;z-index:1;max-width:1200px;margin:2vh auto 4vh;padding:1.2rem 26px 28px;color-scheme:light}}
@media (max-width:640px){{.block-container{{margin:0;padding:1.2rem 10px 20px}}}}
.block-container,.block-container p,.block-container label,.block-container span,.block-container li{{color:#14212e}}
.block-container input,.block-container textarea,.block-container [data-baseweb="select"]>div,
.block-container [data-baseweb="input"],.block-container [data-baseweb="textarea"],.block-container [data-baseweb="base-input"]{{
  background:#fff !important;color:#14212e !important}}
.block-container [data-testid="stExpander"] details{{background:rgba(255,255,255,.93) !important;border-color:#d5dde6 !important}}
.block-container [data-testid="stVerticalBlockBorderWrapper"]{{background:rgba(255,255,255,.92) !important;border-color:#d5dde6 !important}}
.block-container [data-testid="stExpander"] summary{{background:#f4f7fb;color:#14212e}}
.block-container [data-testid="stForm"]{{background:rgba(255,255,255,.93) !important;border-color:#d5dde6}}
.block-container [data-testid="stDataFrame"]{{background:rgba(255,255,255,.92) !important}}
.block-container button[kind="secondary"],.block-container [data-testid="stBaseButton-secondary"],
.block-container [data-testid="stBaseButton-secondaryFormSubmit"]{{background:#fff;color:#14212e;border-color:#c5d0dc}}
.block-container [data-testid="stFileUploaderDropzone"]{{background:#f4f7fb;color:#14212e}}
.block-container code{{background:#eef2f7;color:#14212e}}
.block-container hr{{border-color:rgba(255,255,255,.5)}}
/* 사진 위에 바로 놓인 글자는 흰 글씨 + 그림자 */
.block-container :is(h1,h2,h3,h4),.block-container :is(h1,h2,h3,h4) *,
.block-container [data-testid="stMarkdownContainer"]>:is(p,ul,ol),
.block-container [data-testid="stMarkdownContainer"]>:is(p,ul,ol) *,
.block-container [data-testid="stCaptionContainer"],.block-container [data-testid="stCaptionContainer"] *,
.block-container [data-testid="stWidgetLabel"] *,
.block-container [data-testid="stBaseButton-tertiary"],.block-container [data-testid="stBaseButton-tertiary"] *,
.yt-onphoto,.yt-onphoto *{{color:#fff !important;{SHADOW}}}
/* 하얀 상자 안의 글자는 진한 색 */
.block-container :is({WHITE_BOX},button:not([data-testid="stBaseButton-tertiary"]),[data-baseweb="select"],[data-testid="stDataFrame"])
  :is(h1,h2,h3,h4,p,ul,ol,li,span,label,small,strong,b,em,a,[data-testid="stCaptionContainer"]){{
  color:#14212e !important;text-shadow:none !important}}
.block-container :is(div[class*="st-key-card_"],div[class*="st-key-nrow"],[data-testid="stExpander"],[data-testid="stForm"]) [data-testid="stCaptionContainer"] *{{color:#5b6b7a !important}}
.block-container div[class*="st-key-card_"]{{background:rgba(255,255,255,.9);border-radius:.6rem}}
/* 상단 메뉴 */
div[data-testid="stSegmentedControl"] button{{min-height:44px;font-size:15px}}
.block-container :is([data-testid="stButtonGroup"],[data-testid="stSegmentedControl"]) button{{background:rgba(255,255,255,.95) !important;color:#14212e;border-color:#c5d0dc}}
.block-container :is([data-testid="stButtonGroup"],[data-testid="stSegmentedControl"]) button[aria-checked="true"]{{background:#c8102e !important;border-color:#c8102e !important}}
.block-container :is([data-testid="stButtonGroup"],[data-testid="stSegmentedControl"]) button[aria-checked="true"] *{{color:#fff !important}}
.block-container [data-testid] button[data-testid^="stBaseButton-primary"] :is(p,span,div){{color:#fff !important;text-shadow:none !important}}
@media (max-width:640px){{   /* 휴대폰: 제목·🔔·로그아웃이 한 줄에 겹치지 않게 조금 작게 */
  .ytl:not(.glow){{font-size:21px !important;letter-spacing:.02em !important}}
  .block-container [data-testid="stBaseButton-tertiary"] p{{font-size:13px}}
}}
"""
    return "<style>" + bg + card + "</style>"


# ─────────────────────────────────────────────
# 3. 로그인 화면
# ─────────────────────────────────────────────
def login_page():
    st.markdown(christmas_css(), unsafe_allow_html=True)
    if st.session_state.pop("clear_cookie", False):
        write_cookie("", 0)          # 로그아웃했거나 열쇠가 무효 → 브라우저 쿠키 삭제
    st.markdown("<div style='text-align:center;margin-bottom:6px'>🎄</div>" + rainbow(size=50, center=True), unsafe_allow_html=True)
    st.caption("Merry Christmas! 관리자가 승인한 사람만 들어올 수 있어요.")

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
            remember = st.checkbox(f"로그인 상태 유지 ({TOKEN_DAYS}일)", value=True,
                                   help="이 기기에서는 다음부터 바로 들어가요. 회사·공용 PC에서는 꺼 주세요.")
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
                if remember:
                    token = issue_token(user)
                    if token:
                        st.session_state.update(token=token, set_cookie=token)   # 다음 화면에서 쿠키 저장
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
# 4-0. 홈 (메인 화면): 다가오는 일정 + 최근 공지
# ─────────────────────────────────────────────
WEATHER_CITY = ("인천", 37.46, 126.71)   # 홈 날씨 지역 (이름, 위도, 경도) — 바꾸려면 여기만 고치면 돼요
# WMO 날씨 코드 → (아이콘, 설명)
WMO = {0: ("☀️", "맑음"), 1: ("🌤", "대체로 맑음"), 2: ("⛅", "구름 조금"), 3: ("☁️", "흐림"),
       45: ("🌫", "안개"), 48: ("🌫", "안개"), 51: ("🌦", "이슬비"), 53: ("🌦", "이슬비"), 55: ("🌦", "이슬비"),
       56: ("🌧", "어는 비"), 57: ("🌧", "어는 비"), 61: ("🌧", "약한 비"), 63: ("🌧", "비"), 65: ("🌧", "강한 비"),
       66: ("🌧", "어는 비"), 67: ("🌧", "어는 비"), 71: ("🌨", "약한 눈"), 73: ("🌨", "눈"), 75: ("❄️", "많은 눈"),
       77: ("🌨", "싸락눈"), 80: ("🌦", "소나기"), 81: ("🌦", "소나기"), 82: ("⛈", "강한 소나기"),
       85: ("🌨", "눈 소나기"), 86: ("🌨", "눈 소나기"), 95: ("⛈", "뇌우"), 96: ("⛈", "뇌우·우박"), 99: ("⛈", "뇌우·우박")}


@st.cache_data(ttl=1800, show_spinner=False)   # 30분마다 새로 가져와요
def weekly_weather(lat, lon):
    """Open-Meteo(무료, 키 없음)에서 7일 예보를 가져와요"""
    import json
    import urllib.request
    url = ("https://api.open-meteo.com/v1/forecast?"
           f"latitude={lat}&longitude={lon}&timezone=Asia%2FSeoul&forecast_days=7"
           "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max")
    with urllib.request.urlopen(url, timeout=8) as r:
        return json.loads(r.read().decode())["daily"]


def weather_block():
    city, lat, lon = WEATHER_CITY
    st.subheader(f"🌤 {city} 주간 날씨")
    try:
        d = weekly_weather(lat, lon)
    except Exception:
        st.caption("날씨 정보를 잠시 불러오지 못했어요. 조금 뒤 새로고침해 주세요.")
        return
    cards = ""
    for i, day in enumerate(d["time"]):
        dd = dt.date.fromisoformat(day)
        icon, desc = WMO.get(d["weather_code"][i], ("🌡", "-"))
        wd = WEEK[dd.weekday()]
        label = "오늘" if i == 0 else f"{dd.month}/{dd.day} ({wd})"
        wcol = "#e0245e" if wd == "일" else ("#1d6fd8" if wd == "토" else "#14212e")
        hi, lo = round(d["temperature_2m_max"][i]), round(d["temperature_2m_min"][i])
        rain = d["precipitation_probability_max"][i]
        rain_txt = f"<div style='font-size:12px;color:#1d6fd8'>☔ {rain}%</div>" if rain else "<div style='font-size:12px'>&nbsp;</div>"
        bg = "#fff4f4" if i == 0 else "#f4f7fb"
        cards += (f"<div style='flex:1 0 88px;background:{bg};border:1px solid #d5dde6;border-radius:12px;padding:8px 4px;text-align:center'>"
                  f"<div style='font-size:13px;font-weight:700;color:{wcol}'>{label}</div>"
                  f"<div style='font-size:30px;line-height:1.3'>{icon}</div>"
                  f"<div style='font-size:12px;color:#5a6b7d'>{desc}</div>"
                  f"<div style='font-size:14px;margin-top:2px'><b style='color:#c8102e'>{hi}°</b> / "
                  f"<span style='color:#1d6fd8'>{lo}°</span></div>{rain_txt}</div>")
    st.markdown(f"<div style='display:flex;gap:8px;overflow-x:auto;padding-bottom:4px'>{cards}</div>",
                unsafe_allow_html=True)


# 🏠 홈 '다가오는 일정' 카드 — 카드를 누르면 그 일정 창(😆 반응 · 💬 댓글)이 열려요
HOME_EV_CSS = """<style>
.hev{display:flex;gap:12px;align-items:flex-start;background:#fff;border:1px solid #d5dde6;border-left:5px solid #1d6fd8;
  border-radius:10px;padding:10px 12px;margin-bottom:8px;cursor:pointer;transition:background .15s,box-shadow .15s;
  font-family:"Source Sans Pro","Noto Sans KR",sans-serif}
.hev:hover{background:#f3f7fd;box-shadow:0 0 0 2px #9bbcf0}
.hev .hb{min-width:62px;text-align:center}
.hev .hbg{color:#fff;border-radius:999px;font-size:13px;font-weight:700;padding:2px 0}
.hev .hd{font-size:12px;color:#5a6b7d;margin-top:4px}
.hev .ht{font-weight:700;color:#14212e;font-size:15px}
.hev .hm{color:#5a6b7d;font-size:13px;margin-top:2px;white-space:pre-wrap}
.hev .ha{color:#8a98a8;font-size:12px;margin-top:2px}
.hev .hc{color:#c8102e;font-weight:600}
</style>"""
LIST_CLICK_JS = """
export default function (component) {
  const { data, setTriggerValue, parentElement } = component;
  let box = parentElement.querySelector(".ytlist");
  if (!box) { box = document.createElement("div"); box.className = "ytlist"; parentElement.appendChild(box); }
  box.innerHTML = data;
  box.querySelectorAll("[data-ev]").forEach(function (el) {
    el.onclick = function () { setTriggerValue("ev", el.getAttribute("data-ev")); };
  });
}
"""
_list_click = st.components.v2.component("yt_list_click", js=LIST_CLICK_JS)


@st.dialog("📅 일정", width="medium", on_dismiss="rerun")   # 창을 닫으면 홈의 반응·댓글 수도 새로 그려요
def event_dialog(me, ev_id):
    found = rows("events", id=ev_id)
    if not found:
        st.info("이 일정은 지워졌어요.")
        return
    e = found[0]
    d = dt.date.fromisoformat(e["ev_date"])
    left_days = (d - dt.datetime.now(KST).date()).days
    badge = "오늘" if left_days == 0 else ("내일" if left_days == 1 else (f"D-{left_days}" if left_days > 0 else f"D+{-left_days}"))
    st.markdown(f"<div style='color:#5a6b7d;font-size:14px'>{d.year}년 {d.month}월 {d.day}일 ({WEEK[d.weekday()]}) · "
                f"<b style='color:#c8102e'>{badge}</b></div>"
                f"<div style='font-size:20px;font-weight:700;color:#14212e;margin:2px 0 4px'>"
                f"{html.escape(e.get('ev_time') or '종일')} · {html.escape(e['title'])}</div>", unsafe_allow_html=True)
    if e.get("memo"):
        st.write(e["memo"])
    st.caption(f"{e['author']} 작성")
    rx = load_reactions("event", [e["id"]])
    reaction_bar(me, "event", e["id"], None if rx is None else rx.get(e["id"], []), "home")
    c1, c2 = st.columns(2)
    if c1.button("📅 달력에서 보기", key=f"evgo{e['id']}", width="stretch"):
        st.session_state.update(goto_menu="📅 달력", cal_month=d.replace(day=1))
        st.rerun()
    if can_edit(me, e):
        if c2.button("🗑 일정 삭제", key=f"evdelh{e['id']}", width="stretch"):
            db.table("events").delete().eq("id", e["id"]).execute()
            drop_reactions("event", [e["id"]])
            st.toast("일정을 지웠어요.", icon="🗑"); st.rerun()
    st.markdown("<hr style='margin:6px 0 2px;border:none;border-top:1px solid #e3e8ee'>", unsafe_allow_html=True)
    event_comments(me, e, "home", boxed=False)


def home_page(me):
    today = dt.datetime.now(KST).date()
    st.markdown(f"<div class='yt-onphoto' style='font-size:16px;font-weight:600;color:#14212e;margin:-8px 0 2px'>👋 {html.escape(me['name'])}님, 반가워요! "
                f"<span style='font-size:13px;font-weight:400;color:#5a6b7d'>오늘은 {today.month}월 {today.day}일 "
                f"({WEEK[today.weekday()]})</span></div>", unsafe_allow_html=True)
    weather_block()

    left, right = st.columns([3, 2])
    with left:
        st.subheader("📅 다가오는 일정")
        days = st.segmented_control("기간", ["7일", "30일", "90일"], default="30일", required=True,
                                    key="home_range", label_visibility="collapsed")
        n = int((days or "30일")[:-1])
        upto = today + dt.timedelta(days=n)
        evs = (db.table("events").select("*")
               .gte("ev_date", today.isoformat()).lte("ev_date", upto.isoformat())
               .order("ev_date").execute().data or [])
        evs.sort(key=lambda e: (e["ev_date"], e.get("ev_time") or ""))
        if not evs:
            st.info(f"앞으로 {n}일 안에는 일정이 없어요. 📅 달력에서 일정을 적어 보세요.")
        shown = evs[:15]
        ids = [e["id"] for e in shown]
        rx = load_reactions("event", ids) or {}
        cm = load_event_comments(ids) or {}
        cards = []
        for e in shown:
            d = dt.date.fromisoformat(e["ev_date"])
            left_days = (d - today).days
            badge = "오늘" if left_days == 0 else ("내일" if left_days == 1 else f"D-{left_days}")
            color = "#c8102e" if left_days <= 1 else ("#e08a00" if left_days <= 7 else "#1d6fd8")
            memo = f"<div class='hm'>{html.escape(e['memo'])}</div>" if e.get("memo") else ""
            # 반응·댓글 수 한 줄 (예: 😍 2 👍 1 · 💬 3)
            counts = [f"{emo} {k}" for emo, _ in REACTIONS
                      if (k := sum(1 for r in rx.get(e["id"], []) if r["emoji"] == emo))]
            if cm.get(e["id"]):
                counts.append(f"💬 {len(cm[e['id']])}")
            info = (" · ".join(counts) + " · ") if counts else ""
            cards.append(f"<div class='hev' data-ev='{e['id']}' style='border-left-color:{color}' title='눌러서 댓글·반응 남기기'>"
                      f"<div class='hb'><div class='hbg' style='background:{color}'>{badge}</div>"
                      f"<div class='hd'>{d.month}/{d.day} ({WEEK[d.weekday()]})</div></div>"
                      f"<div class='hx'><div class='ht'>{html.escape(e.get('ev_time') or '종일')} · {html.escape(e['title'])}</div>"
                      f"{memo}<div class='ha'>{html.escape(e['author'])} 작성 · <span class='hc'>{info}눌러서 댓글·반응 ›</span></div>"
                      f"</div></div>")
        if shown:
            res = _list_click(data=HOME_EV_CSS + "".join(cards), key=f"homeev{n}", on_ev_change=lambda: None)
            clicked = getattr(res, "ev", None)
            if clicked:
                event_dialog(me, int(clicked))
        if len(evs) > 15:
            st.caption(f"외 {len(evs) - 15}개 일정은 📅 달력에서 볼 수 있어요.")

    with right:
        st.subheader("📢 최근 공지")
        try:
            items = rows("notices")
        except Exception:
            items = []
        items.sort(key=lambda x: not x.get("pinned"))
        if not items:
            st.info("아직 공지가 없어요.")
        for nt in items[:3]:
            with st.container(border=True, key=f"card_hn{nt['id']}"):
                if st.button(f"{'📌 ' if nt.get('pinned') else ''}{nt['title']}", key=f"hn{nt['id']}", type="tertiary"):
                    st.session_state.update(goto_menu="📢 공지사항", notice_id=nt["id"]); st.rerun()   # 누르면 공지 본문으로
                body = (nt.get("body") or "")
                st.caption(f"{str(nt.get('created_at', ''))[:10].replace('-', '.')} · " + body[:60] + ("…" if len(body) > 60 else ""))


# ─────────────────────────────────────────────
# 4. 공유 달력
# ─────────────────────────────────────────────
CAL_CSS = """
<style>
.mcal{width:100%;border-collapse:separate;border-spacing:3px;table-layout:fixed}
.mcal th{font-size:13px;padding:4px 0;color:#555;background:rgba(255,255,255,.92);border-radius:6px}
.mcal th.sun,.mcal td.sun .dn{color:#e0245e}.mcal th.sat,.mcal td.sat .dn{color:#1d6fd8}
.mcal td{vertical-align:top;height:92px;background:#f4f7fb;border-radius:8px;padding:4px 5px;overflow:hidden}
.mcal td.out{background:#e3e8ee}.mcal td.out *{opacity:.45}
.mcal td.today{outline:2px solid #1d6fd8}
.mcal td[data-day]{cursor:pointer;transition:background .15s,box-shadow .15s}
.mcal td[data-day]:hover{background:#e6eefb;box-shadow:inset 0 0 0 2px #9bbcf0}
.mcal td.pick{background:#fff4d6;box-shadow:inset 0 0 0 2px #f0b400}
.mcal .dn{font-size:13px;font-weight:700}
.mcal .ev{display:block;font-size:11.5px;line-height:1.35;margin-top:2px;padding:1px 4px;border-radius:4px;
  background:#dbe8ff;color:#123;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.mcal .more{font-size:11px;color:#666}
@media (max-width:640px){.mcal td{height:64px;padding:2px 3px}.mcal .ev{font-size:10px;padding:0 2px}.mcal .dn{font-size:12px}}
</style>
"""


def month_html(m, by_day, today, pick=None):
    """한 달을 7칸 표로 그려요 (휴대폰에서도 7칸 그대로 보여요)
    - 이번 달 칸에는 data-day(날짜)를 붙여서, 칸을 누르면 그날 일정 창이 열려요."""
    head = "".join(f'<th class="{"sun" if w == "일" else "sat" if w == "토" else ""}">{w}</th>' for w in WEEK_SUN)
    body = ""
    for week in calendar.Calendar(firstweekday=6).monthdatescalendar(m.year, m.month):
        body += "<tr>"
        for d in week:
            cls = []
            if d.month != m.month: cls.append("out")
            if d == today: cls.append("today")
            if d == pick and d.month == m.month: cls.append("pick")
            if d.weekday() == 6: cls.append("sun")
            if d.weekday() == 5: cls.append("sat")
            evs = by_day.get(d.isoformat(), []) if d.month == m.month else []
            chips = "".join(
                f'<span class="ev" title="{html.escape(e["title"])}">'
                f'{html.escape((e.get("ev_time") or "") + " " + e["title"]).strip()}</span>' for e in evs[:3])
            more = f'<span class="more">+{len(evs) - 3}</span>' if len(evs) > 3 else ""
            day_attr = f' data-day="{d.isoformat()}"' if d.month == m.month else ""
            body += f'<td class="{" ".join(cls)}"{day_attr}><span class="dn">{d.day}</span>{chips}{more}</td>'
        body += "</tr>"
    return CAL_CSS + f'<table class="mcal"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>'


def calendar_image_html(m, by_day):
    """이미지로 저장할 달력 (화면 밖에 그려 두고 html2canvas로 PNG를 만들어요)
    - 칸마다 일정을 전부 보여 주고(+n 없음), 아래에 날짜순 목록도 붙여요."""
    e = html.escape
    head = "".join(f'<th style="color:{"#e0245e" if w == "일" else "#1d6fd8" if w == "토" else "#555"}">{w}</th>'
                   for w in WEEK_SUN)
    body = ""
    for week in calendar.Calendar(firstweekday=6).monthdatescalendar(m.year, m.month):
        body += "<tr>"
        for d in week:
            out = d.month != m.month
            col = "#e0245e" if d.weekday() == 6 else ("#1d6fd8" if d.weekday() == 5 else "#14212e")
            chips = "" if out else "".join(
                f'<div class="ev">{e(((x.get("ev_time") or "") + " " + x["title"]).strip())}</div>'
                for x in by_day.get(d.isoformat(), []))
            body += (f'<td style="opacity:{.35 if out else 1}"><div class="dn" style="color:{col}">{d.day}</div>'
                     f'{chips}</td>')
        body += "</tr>"
    items = ""
    for day in sorted(by_day):
        d = dt.date.fromisoformat(day)
        for x in by_day[day]:
            memo = f' <span class="memo">— {e(x["memo"])}</span>' if x.get("memo") else ""
            items += (f'<li><b>{d.month}/{d.day} ({WEEK[d.weekday()]})</b> {e(x.get("ev_time") or "종일")} · '
                      f'{e(x["title"])}{memo} <span class="who">{e(x["author"])}</span></li>')
    rainbow_title = "".join(f'<span style="color:{LETTER_COLORS_ON_WHITE[i % 8]}">{c}</span>'
                            for i, c in enumerate(APP_NAME))
    return f"""
<div id="cap" style="position:absolute;left:-10000px;top:0;width:980px;padding:28px;background:#fff;
  font-family:'Malgun Gothic','Apple SD Gothic Neo','Noto Sans KR',sans-serif;color:#14212e;border-top:8px solid #c8102e">
<style>
#cap table{{width:100%;border-collapse:separate;border-spacing:4px;table-layout:fixed}}
#cap th{{font-size:15px;padding:4px 0}}
#cap td{{vertical-align:top;min-height:96px;height:96px;background:#f4f7fb;border-radius:8px;padding:5px 6px}}
#cap .dn{{font-weight:700;font-size:15px}}
#cap .ev{{font-size:12.5px;line-height:1.35;margin-top:3px;padding:2px 5px;border-radius:4px;background:#dbe8ff;word-break:keep-all}}
#cap ul{{margin:16px 0 0;padding-left:20px;font-size:14px;line-height:1.8}}
#cap .memo{{color:#5a6b7d}} #cap .who{{color:#8a98a8;font-size:12px}}
</style>
<div style="display:flex;justify-content:space-between;align-items:flex-end;margin-bottom:10px">
  <div style="font-size:30px;font-weight:800;letter-spacing:.06em;font-family:{TITLE_FONT}">{rainbow_title}</div>
  <div style="font-size:26px;font-weight:800">{m.year}년 {m.month}월 일정</div></div>
<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>
{('<ul>' + items + '</ul>') if items else '<p style="color:#5a6b7d">이번 달 일정이 없어요.</p>'}
<div style="text-align:right;color:#8a98a8;font-size:12px;margin-top:10px">{dt.datetime.now(KST):%Y-%m-%d %H:%M} 저장</div>
</div>"""


def calendar_downloads(m, evs, by_day):
    """이번 달 일정을 이미지(PNG) / 엑셀(CSV)로 내려받기"""
    import csv
    import io
    fname = f"YUNANTAE_{m.year}-{m.month:02d}_일정"
    c1, c2 = st.columns(2)
    with c1:
        # 버튼을 누르면 브라우저가 화면 밖의 달력을 사진처럼 찍어서 PNG로 저장해요 (한글 글꼴도 그대로)
        _run_js(f"""<html><body style="margin:0">
<script src="https://cdn.jsdelivr.net/npm/html2canvas@1.4.1/dist/html2canvas.min.js"></script>
<button id="b" style="width:100%;height:40px;border:1px solid #c8102e;background:#c8102e;color:#fff;
  border-radius:8px;font-size:15px;font-weight:600;cursor:pointer;font-family:inherit">🖼 달력 이미지로 저장</button>
{calendar_image_html(m, by_day)}
<script>
document.getElementById("b").onclick = async function () {{
  var b = this; b.disabled = true; b.textContent = "이미지 만드는 중…";
  try {{
    var c = await html2canvas(document.getElementById("cap"), {{scale: 2, backgroundColor: "#ffffff"}});
    var a = document.createElement("a");
    a.download = "{fname}.png"; a.href = c.toDataURL("image/png");
    document.body.appendChild(a); a.click(); a.remove();
    b.textContent = "✅ 저장했어요 (다운로드 폴더)";
  }} catch (e) {{ b.textContent = "⚠️ 저장 실패 — 다시 눌러 주세요"; }}
  setTimeout(function () {{ b.disabled = false; b.textContent = "🖼 달력 이미지로 저장"; }}, 3000);
}};
</script></body></html>""" , height=44)
    with c2:
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["날짜", "요일", "시간", "제목", "메모", "작성자"])
        for x in sorted(evs, key=lambda x: (x["ev_date"], x.get("ev_time") or "")):
            d = dt.date.fromisoformat(x["ev_date"])
            w.writerow([x["ev_date"], WEEK[d.weekday()], x.get("ev_time") or "종일", x["title"],
                        x.get("memo") or "", x["author"]])
        st.download_button("📊 엑셀(CSV)로 받기", buf.getvalue().encode("utf-8-sig"), file_name=f"{fname}.csv",
                           mime="text/csv", width="stretch", on_click="ignore")


# ── 달력 칸 누르기 ──
#   Streamlit의 st.components.v2로 달력 표를 그리고, 칸을 누르면 그 날짜를 파이썬으로 돌려받아요.
CAL_CLICK_JS = """
export default function (component) {
  const { data, setTriggerValue, parentElement } = component;
  let box = parentElement.querySelector(".ytcal");
  if (!box) { box = document.createElement("div"); box.className = "ytcal"; parentElement.appendChild(box); }
  box.innerHTML = data;
  box.querySelectorAll("td[data-day]").forEach(function (td) {
    td.onclick = function () { setTriggerValue("day", td.getAttribute("data-day")); };
  });
}
"""
_cal_click = st.components.v2.component("yt_calendar_click", js=CAL_CLICK_JS)


def day_events(me, day, where):
    """그 날짜의 일정 카드들 (메모 · 작성자 · 😆 반응 · 💬 댓글 · 삭제). where는 버튼 이름이 겹치지 않게 붙이는 표시"""
    day_evs = rows("events", order="ev_time", desc=False, ev_date=day.isoformat())
    if not day_evs:
        st.info("이 날은 일정이 없어요.")
        return
    rx = load_reactions("event", [e["id"] for e in day_evs])
    for e in day_evs:
        with st.container(border=True, key=f"card_ev{where}{e['id']}"):
            st.markdown(f"**{e.get('ev_time') or '종일'} · {e['title']}**")
            if e.get("memo"):
                st.write(e["memo"])
            st.caption(f"{e['author']} 작성")
            reaction_bar(me, "event", e["id"], None if rx is None else rx.get(e["id"], []), where)
            event_comments(me, e, where)
            if can_edit(me, e):
                if st.button("삭제", key=f"evdel{where}{e['id']}", type="tertiary"):
                    db.table("events").delete().eq("id", e["id"]).execute()
                    drop_reactions("event", [e["id"]]); st.rerun()


@st.dialog("📅 일정 보기", width="medium", on_dismiss="rerun")   # 창을 닫으면 달력·목록도 새로 그려요
def day_dialog(me, day):
    st.markdown(f"#### {day.year}년 {day.month}월 {day.day}일 ({WEEK[day.weekday()]})")
    day_events(me, day, "dlg")
    with st.expander("✏️ 이 날 새 일정 쓰기"):
        with st.form("ev_add_dlg", clear_on_submit=True):
            title = st.text_input("제목")
            all_day = st.checkbox("종일", value=True)
            t = st.time_input("시간 (종일 체크를 끄면 적용)", value=dt.time(9, 0))
            memo = st.text_area("메모")
            if st.form_submit_button("저장", type="primary"):
                if title.strip():
                    add_event(me, day, None if all_day else t.strftime("%H:%M"), title, memo)
                    st.rerun()
                else:
                    st.error("제목을 적어 주세요.")


def add_event(me, d, ev_time, title, memo):
    db.table("events").insert({
        "ev_date": d.isoformat(), "ev_time": ev_time,
        "title": title.strip(), "memo": memo.strip(),
        "author": me["name"], "author_id": me["username"]}).execute()
    st.session_state.cal_month = d.replace(day=1)
    notify(me, "📅 달력", f"새 일정 {d.month}/{d.day}: {_short(title)}")
    st.toast("일정을 저장했어요.", icon="✅")


def calendar_page(me):
    st.header("📅 공유 달력")
    today = dt.datetime.now(KST).date()
    if "cal_month" not in st.session_state:
        st.session_state.cal_month = today.replace(day=1)
    m = st.session_state.cal_month

    c1, c2, c3 = st.columns([1, 2, 1])
    if c1.button("◀", width="stretch", help="이전 달"):
        st.session_state.cal_month = (m - dt.timedelta(days=1)).replace(day=1); st.rerun()
    c2.markdown(f"<h3 style='text-align:center;margin:0'>{m.year}년 {m.month}월</h3>", unsafe_allow_html=True)
    if c3.button("▶", width="stretch", help="다음 달"):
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

    # 아래 '날짜별 일정'에서 고른 날짜 (달을 바꾸면 그 달 1일, 이번 달이면 오늘)
    if st.session_state.get("cal_pick_month") != m:
        st.session_state["cal_pick"] = today if m == today.replace(day=1) else m
        st.session_state["cal_pick_month"] = m
    pick = st.session_state["cal_pick"]
    cal = month_html(m, by_day, today, pick)
    res = _cal_click(data=cal, key=f"calclick{m.isoformat()}", on_day_change=lambda: None)
    clicked = getattr(res, "day", None)
    if clicked:
        day = dt.date.fromisoformat(clicked)
        st.session_state["cal_pick"] = day
        day_dialog(me, day)
    st.caption(f"이번 달 일정 {len(evs)}개 · 파란 테두리가 오늘이에요 · **날짜 칸을 누르면 그날 일정이 열려요.**")
    calendar_downloads(m, evs, by_day)

    st.divider()
    left, right = st.columns(2)
    with left:
        pick = st.date_input("📌 날짜별 일정 자세히 보기", key="cal_pick")
        day_events(me, pick, "list")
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
                    add_event(me, d, None if all_day else t.strftime("%H:%M"), title, memo)
                    st.rerun()
                else:
                    st.error("제목을 적어 주세요.")


# ─────────────────────────────────────────────
# 4-2. 공지사항 — 사내 게시판 형식 (목록 표 → 누르면 본문 화면)
#   목록: 번호 · 제목 · 작성자 · 등록일 · 조회, 📌고정 글은 맨 위 [공지] 표시, 검색, 10개씩 쪽 나눔
#   본문: 제목 / 작성자·등록일·조회 / 내용 / 이전글·다음글 / 목록, (권한 있으면) 수정·고정·삭제
#   조회수는 notices.views 칸 (없으면 조회수만 안 보이고 나머지는 그대로)
# ─────────────────────────────────────────────
NOTICE_PAGE_SIZE = 10

NOTICE_CSS = """<style>
.nb-head{display:flex;gap:8px;padding:9px 6px;border-top:2px solid #14212e;border-bottom:1px solid #c9d2dc;
  background:#f4f7fb;font-size:13px;font-weight:700;color:#14212e;text-align:center}
.nb-head .t{flex:1}
.nb-c{font-size:13px;color:#5a6b7d;text-align:center;white-space:nowrap}
.nb-badge{display:inline-block;background:#c8102e;color:#fff;border-radius:4px;font-size:11px;font-weight:700;padding:1px 6px}
div[class*="st-key-nrow"]{border-bottom:1px solid #e3e8ef;padding:2px 6px;gap:8px;background:#fff}
div[class*="st-key-nrowp"]{background:#fff6f6}
div[class*="st-key-nrow"] .stButton,div[class*="st-key-nrow"] .stButton button{width:100%;justify-content:flex-start;text-align:left}
div[class*="st-key-nrow"] .stButton button>div{justify-content:flex-start}
div[class*="st-key-nrow"] [data-testid="stMarkdownContainer"]{text-align:left}
div[class*="st-key-nrow"] button p{font-size:14px;color:#14212e;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.nv-box{background:#fff;border-top:2px solid #14212e;border-bottom:1px solid #c9d2dc}
.nv-cat{font-size:12px;color:#c8102e;font-weight:700;padding:14px 16px 0}
.nv-title{font-size:20px;font-weight:700;color:#14212e;padding:4px 16px 10px;line-height:1.4;word-break:break-all}
.nv-meta{display:flex;flex-wrap:wrap;gap:6px 16px;font-size:13px;color:#5a6b7d;padding:8px 16px;background:#f4f7fb;
  border-top:1px solid #e3e8ef;border-bottom:1px solid #e3e8ef}
.nv-meta b{color:#14212e;font-weight:600;margin-right:4px}
.nv-body{padding:22px 16px 30px;font-size:15px;line-height:1.75;color:#14212e;min-height:160px;word-break:break-all}
.nv-nav{font-size:13px;color:#5a6b7d}
div[class*="st-key-nrow_nav"]{min-height:40px;align-items:center}
</style>"""


def _ndate(n, short=False):
    d = str(n.get("created_at", ""))[:10]
    return d[5:].replace("-", ".") if short else d.replace("-", ".")


def _sorted_notices():
    items = rows("notices")                         # 최신순
    total = len(items)
    for i, n in enumerate(items):
        n["_no"] = total - i                        # 게시판 번호 (오래된 글이 1번)
    return items


def notice_page(me):
    st.markdown(NOTICE_CSS, unsafe_allow_html=True)
    items = _sorted_notices()
    nid = st.session_state.get("notice_id")
    mode = st.session_state.get("notice_mode")      # None / "write" / "edit"
    cur = next((n for n in items if n["id"] == nid), None)
    if mode == "write" or (mode == "edit" and cur):
        notice_form(me, cur if mode == "edit" else None)
    elif cur:
        notice_view(me, cur, items)
    else:
        st.session_state["notice_id"] = None
        notice_list(me, items)


def notice_form(me, n=None):
    st.header("📢 공지사항 " + ("수정" if n else "글쓰기"))
    with st.form("notice_form"):
        title = st.text_input("제목", value=n["title"] if n else "")
        body = st.text_area("내용", value=(n.get("body") or "") if n else "", height=280)
        pinned = st.checkbox("📌 맨 위에 고정 ([공지] 표시)", value=bool(n and n.get("pinned")))
        c1, c2 = st.columns(2)
        save = c1.form_submit_button("등록" if not n else "수정 완료", type="primary", width="stretch")
        cancel = c2.form_submit_button("취소", width="stretch")
    if cancel:
        st.session_state["notice_mode"] = None; st.rerun()
    if save:
        if not title.strip():
            st.error("제목을 적어 주세요."); return
        data = {"title": title.strip(), "body": body.strip(), "pinned": pinned}
        if n:
            db.table("notices").update(data).eq("id", n["id"]).execute()
        else:
            data.update(author=me["name"], author_id=me["username"])
            r = db.table("notices").insert(data).execute()
            notify(me, "📢 공지사항", f"새 공지: {_short(title)}")
            if r.data:
                st.session_state["notice_id"] = r.data[0]["id"]
        st.session_state["notice_mode"] = None; st.rerun()


def notice_list(me, items):
    with st.container(horizontal=True, wrap=False, vertical_alignment="center"):
        st.header("📢 공지사항", width="stretch")
        if can_edit(me) and st.button("✏️ 글쓰기", type="primary"):
            st.session_state["notice_mode"] = "write"; st.rerun()

    q = st.text_input("검색", placeholder="🔍 제목·내용 검색", label_visibility="collapsed", key="notice_q")
    if q.strip():
        k = q.strip().lower()
        items = [n for n in items if k in n["title"].lower() or k in (n.get("body") or "").lower()]
    pins = [n for n in items if n.get("pinned")]
    rest = [n for n in items if not n.get("pinned")]
    st.caption(f"전체 {len(items)}건")

    pages = max(1, -(-len(rest) // NOTICE_PAGE_SIZE))
    page = min(st.session_state.get("notice_pg", 1), pages)
    show = pins + rest[(page - 1) * NOTICE_PAGE_SIZE: page * NOTICE_PAGE_SIZE]
    has_views = any("views" in n for n in items)

    st.markdown("<div class='nb-head'><div style='width:42px'>번호</div><div class='t'>제목</div>"
                "<div style='width:64px'>작성자</div><div style='width:46px'>등록일</div>"
                + ("<div style='width:34px'>조회</div>" if has_views else "") + "</div>", unsafe_allow_html=True)
    if not show:
        st.markdown("<div style='text-align:center;color:#8a98a8;padding:30px 0;border-bottom:1px solid #e3e8ef'>"
                    "등록된 공지가 없어요.</div>", unsafe_allow_html=True)
    for n in show:
        pin = n.get("pinned")
        with st.container(horizontal=True, wrap=False, vertical_alignment="center", key=f"nrow{'p' if pin else ''}{n['id']}"):
            st.markdown(f"<div class='nb-c'>{'<span class=nb-badge>공지</span>' if pin else n['_no']}</div>",
                        unsafe_allow_html=True, width=42)
            if st.button(n["title"], key=f"nt_open{n['id']}", type="tertiary", width="stretch"):
                st.session_state["notice_id"] = n["id"]; st.rerun()
            st.markdown(f"<div class='nb-c'>{html.escape(n['author'][:5])}</div>", unsafe_allow_html=True, width=64)
            st.markdown(f"<div class='nb-c'>{_ndate(n, short=True)}</div>", unsafe_allow_html=True, width=46)
            if has_views:
                st.markdown(f"<div class='nb-c'>{n.get('views') or 0}</div>", unsafe_allow_html=True, width=34)

    if pages > 1:
        with st.container(horizontal=True, horizontal_alignment="center", gap="small"):
            for p in range(1, pages + 1):
                if st.button(str(p), key=f"npg{p}", type="primary" if p == page else "tertiary"):
                    st.session_state["notice_pg"] = p; st.rerun()


def notice_view(me, n, items):
    # 조회수: 이 접속에서 처음 열 때만 1 올려요
    seen = st.session_state.setdefault("notice_seen", set())
    if n["id"] not in seen and "views" in n:
        seen.add(n["id"])
        try:
            n["views"] = (n.get("views") or 0) + 1
            db.table("notices").update({"views": n["views"]}).eq("id", n["id"]).execute()
        except Exception:
            pass

    if st.button("← 목록", key="nv_back"):
        st.session_state["notice_id"] = None; st.rerun()
    body = html.escape(n.get("body") or "").replace("\n", "<br>") or "<span style='color:#8a98a8'>(내용 없음)</span>"
    views = f"<span><b>조회</b>{n.get('views') or 0}</span>" if "views" in n else ""
    st.markdown(
        f"<div class='nv-box'><div class='nv-cat'>공지사항{' · 📌 고정 공지' if n.get('pinned') else ''}</div>"
        f"<div class='nv-title'>{html.escape(n['title'])}</div>"
        f"<div class='nv-meta'><span><b>작성자</b>{html.escape(n['author'])}</span>"
        f"<span><b>등록일</b>{_ndate(n)}</span>{views}<span><b>번호</b>{n['_no']}</span></div>"
        f"<div class='nv-body'>{body}</div></div>", unsafe_allow_html=True)
    rx = load_reactions("notice", [n["id"]])
    reaction_bar(me, "notice", n["id"], None if rx is None else rx.get(n["id"], []))

    # 이전글(더 오래된 글) / 다음글(더 최근 글)
    i = next(k for k, x in enumerate(items) if x["id"] == n["id"])
    newer = items[i - 1] if i > 0 else None
    older = items[i + 1] if i + 1 < len(items) else None
    for label, x in (("▲ 다음글", newer), ("▼ 이전글", older)):
        with st.container(horizontal=True, wrap=False, vertical_alignment="center", key=f"nrow_nav{label[0]}"):
            st.markdown(f"<div class='nb-c' style='font-weight:700'>{label}</div>", unsafe_allow_html=True, width=64)
            if x:
                if st.button(x["title"], key=f"nv_go{x['id']}", type="tertiary", width="stretch"):
                    st.session_state["notice_id"] = x["id"]; st.rerun()
            else:
                st.markdown("<div class='nv-nav'>글이 없어요.</div>", unsafe_allow_html=True, width="stretch")

    st.write("")
    with st.container(horizontal=True, gap="small"):
        if st.button("목록", key="nv_list", width="content"):
            st.session_state["notice_id"] = None; st.rerun()
        if can_edit(me, n):
            if st.button("수정", key="nv_edit"):
                st.session_state["notice_mode"] = "edit"; st.rerun()
            if st.button("고정 해제" if n.get("pinned") else "📌 고정", key="nv_pin"):
                db.table("notices").update({"pinned": not n.get("pinned")}).eq("id", n["id"]).execute(); st.rerun()
            if st.button("삭제", key="nv_del"):
                st.session_state["nv_del_ask"] = n["id"]
    if st.session_state.get("nv_del_ask") == n["id"]:
        st.warning("이 공지를 삭제할까요? 되돌릴 수 없어요.")
        c1, c2, _ = st.columns([1, 1, 3])
        if c1.button("삭제", type="primary", key="nv_del_yes"):
            db.table("notices").delete().eq("id", n["id"]).execute()
            drop_reactions("notice", [n["id"]])
            st.session_state.update(notice_id=None, nv_del_ask=None); st.rerun()
        if c2.button("취소", key="nv_del_no"):
            st.session_state["nv_del_ask"] = None; st.rerun()


# ─────────────────────────────────────────────
# 5. 사진첩 (파일은 Supabase Storage의 비공개 'photos' 통에 저장)
# ─────────────────────────────────────────────
@st.cache_data(ttl=600, show_spinner=False)
def photo_bytes(path):
    return db.storage.from_("photos").download(path)


MIME = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "gif": "image/gif", "webp": "image/webp"}


def photo_filename(p):
    """내려받을 파일 이름: 날짜_설명.확장자 (설명이 없으면 날짜_번호)"""
    ext = p["path"].rsplit(".", 1)[-1].lower()
    day = str(p.get("created_at", ""))[:10].replace("-", "")
    cap = re.sub(r"[^0-9A-Za-z가-힣 _-]", "", p.get("caption") or "").strip()[:30].replace(" ", "_")
    return f"{day}_{cap or p['id']}.{ext}"


def zip_download(pics, tag="전체"):
    """사진을 zip 하나로 묶어 내려받기 (누를 때만 묶어서 화면이 느려지지 않게)"""
    import io
    import zipfile
    zkey = f"photo_zip_{tag}"
    c1, c2 = st.columns([1, 2], vertical_alignment="center")
    if c1.button(f"📦 사진 {len(pics)}장 묶기", width="stretch", key=f"zipbtn_{tag}"):
        buf, used = io.BytesIO(), set()
        with st.spinner("사진을 묶는 중이에요…"):
            with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
                for p in pics:
                    name = photo_filename(p)
                    if name in used:                      # 이름이 겹치면 번호를 붙여요
                        stem, ext = name.rsplit(".", 1); name = f"{stem}_{p['id']}.{ext}"
                    used.add(name)
                    try:
                        z.writestr(name, photo_bytes(p["path"]))
                    except Exception:
                        pass
        st.session_state[zkey] = buf.getvalue()
    if st.session_state.get(zkey):
        safe = re.sub(r"[^0-9A-Za-z가-힣_-]", "", tag.replace(" ", "_"))[:30] or "앨범"
        c2.download_button("⬇ zip 파일 받기", st.session_state[zkey], type="primary",
                           file_name=f"YUNANTAE_{safe}_{dt.datetime.now(KST):%Y%m%d}.zip", mime="application/zip",
                           on_click="ignore", key=f"zipdl_{tag}")


# ── 앨범 ──
#   albums 표에 앨범을 만들고, photos.album_id로 사진을 앨범에 넣어요.
#   앨범 없이 예전에 올린 사진은 '📂 미분류'에 모여 보이고, 사진마다 '📁 앨범 이동'으로 옮길 수 있어요.
#   albums 표가 없으면 예전처럼 앨범 없이 사진첩 한 화면으로 보여요.
UNSORTED = 0          # '미분류'를 가리키는 번호 (실제 앨범 번호는 1부터)


def _albums():
    try:
        return rows("albums", order="created_at", desc=False), True
    except Exception:
        return [], False


def photos_page(me):
    albums, album_ok = _albums()
    pics = rows("photos")
    if not album_ok:
        st.header("🖼 사진첩")
        st.warning("📁 앨범 표(`albums`)가 아직 없어요. Supabase SQL Editor에서 앨범 SQL을 Run 해 주세요. "
                   "(그동안은 예전처럼 한 화면으로 보여요)")
        album_photos(me, None, pics, [])
        return

    cur = st.session_state.get("album")
    ids = {a["id"] for a in albums}
    if cur is not None and cur != UNSORTED and cur not in ids:
        cur = st.session_state["album"] = None            # 지워진 앨범이면 목록으로
    if cur is None:
        album_list(me, albums, pics)
    else:
        album = next((a for a in albums if a["id"] == cur), None)
        in_album = [p for p in pics if (p.get("album_id") or UNSORTED) == cur]
        if cur == UNSORTED and not in_album:               # 미분류를 다 옮겼으면 목록으로
            st.session_state["album"] = None; st.rerun()
        album_photos(me, album, in_album, albums)


def album_list(me, albums, pics):
    st.header("🖼 사진첩")
    with st.expander("➕ 새 앨범 만들기"):
        with st.form("album_add", clear_on_submit=True):
            name = st.text_input("앨범 이름", placeholder="예) 2026 크리스마스")
            desc = st.text_input("설명 (선택)")
            if st.form_submit_button("만들기", type="primary"):
                if name.strip():
                    r = db.table("albums").insert({"name": name.strip()[:40], "description": desc.strip()[:200],
                                                   "author": me["name"], "author_id": me["username"]}).execute()
                    notify(me, "🖼 사진첩", f"새 앨범: {_short(name)}")
                    if r.data:
                        st.session_state["album"] = r.data[0]["id"]     # 만든 앨범으로 바로 들어가서 업로드
                    st.rerun()
                else:
                    st.error("앨범 이름을 적어 주세요.")

    count = {}
    for p in pics:
        count.setdefault(p.get("album_id") or UNSORTED, []).append(p)
    cards = list(albums)
    if count.get(UNSORTED):
        cards.append({"id": UNSORTED, "name": "📂 미분류", "description": "앨범 없이 올린 사진"})
    if not cards:
        st.info("아직 앨범이 없어요. 위의 ➕ 새 앨범 만들기로 첫 앨범을 만들어 보세요.")
        return

    cols = st.columns(3)
    for i, a in enumerate(cards):
        ps = count.get(a["id"], [])
        with cols[i % 3].container(border=True, key=f"card_al{a['id']}"):
            if ps:
                try:
                    st.image(photo_bytes(ps[0]["path"]), width="stretch")   # 가장 최근 사진이 표지
                except Exception:
                    st.markdown("<div style='height:120px;display:flex;align-items:center;justify-content:center;"
                                "font-size:48px'>🖼</div>", unsafe_allow_html=True)
            else:
                st.markdown("<div style='height:120px;display:flex;align-items:center;justify-content:center;"
                            "font-size:48px;background:#f4f7fb;border-radius:8px'>📁</div>", unsafe_allow_html=True)
            st.markdown(f"**{html.escape(a['name'])}**  ·  사진 {len(ps)}장")
            if a.get("description"):
                st.caption(a["description"])
            if st.button("열기", key=f"alb{a['id']}", width="stretch", type="primary"):
                st.session_state["album"] = a["id"]; st.rerun()


def album_photos(me, album, pics, albums):
    """앨범 하나의 화면 (album=None이면 미분류, albums=[]이면 앨범 기능 없는 예전 방식)"""
    if albums or album is not None or st.session_state.get("album") == UNSORTED:
        top_l, top_r = st.columns([1, 3], vertical_alignment="center")
        if top_l.button("← 앨범 목록", width="stretch"):
            st.session_state["album"] = None; st.rerun()
        title = album["name"] if album else "📂 미분류"
        top_r.markdown(f"<h3 style='margin:0'>📁 {html.escape(title)}</h3>", unsafe_allow_html=True)
        if album and album.get("description"):
            st.caption(album["description"])
    album_id = album["id"] if album else None
    tag = album["name"] if album else "미분류"

    if album and can_edit(me, album):
        with st.expander("⚙️ 앨범 이름 바꾸기 · 삭제"):
            with st.form(f"alb_edit{album_id}"):
                nn = st.text_input("앨범 이름", value=album["name"])
                nd = st.text_input("설명", value=album.get("description") or "")
                if st.form_submit_button("저장") and nn.strip():
                    db.table("albums").update({"name": nn.strip()[:40], "description": nd.strip()[:200]}) \
                        .eq("id", album_id).execute(); st.rerun()
            st.markdown("**앨범 삭제** — 앨범 안의 사진과 댓글도 모두 지워져요.")
            sure = st.checkbox(f"사진 {len(pics)}장까지 모두 지우는 것에 동의해요", key=f"albsure{album_id}")
            if st.button("🗑 앨범 삭제", key=f"albdel{album_id}", disabled=not sure):
                if pics:
                    try:
                        db.storage.from_("photos").remove([p["path"] for p in pics])
                    except Exception:
                        pass
                db.table("albums").delete().eq("id", album_id).execute()   # 사진·댓글도 함께 삭제
                drop_reactions("photo", [p["id"] for p in pics])
                st.session_state["album"] = None; st.rerun()

    # 업로드: 지금 보고 있는 앨범에 바로 들어가요
    if album is not None or not albums:
        with st.form(f"up{album_id}", clear_on_submit=True):
            files = st.file_uploader(f"'{tag}' 앨범에 사진 올리기 (여러 장 가능)" if album else "사진 고르기 (여러 장 가능)",
                                     type=["jpg", "jpeg", "png", "gif", "webp"], accept_multiple_files=True)
            cap = st.text_input("설명 (선택)")
            if st.form_submit_button("올리기", type="primary") and files:
                for f in files:
                    ext = f.name.rsplit(".", 1)[-1].lower()
                    path = f"{uuid.uuid4().hex}.{ext}"
                    db.storage.from_("photos").upload(path=path, file=f.getvalue(),
                                                      file_options={"content-type": f.type or "image/jpeg"})
                    row = {"path": path, "caption": cap.strip(), "author": me["name"], "author_id": me["username"]}
                    if album_id:
                        row["album_id"] = album_id
                    db.table("photos").insert(row).execute()
                where = f"'{_short(tag, 15)}' 앨범에 " if album else ""
                notify(me, "🖼 사진첩", f"{where}사진 {len(files)}장을 올렸어요" + (f": {_short(cap)}" if cap.strip() else ""))
                st.success(f"{len(files)}장을 올렸어요."); st.rerun()
    else:
        st.caption("미분류 사진은 각 사진의 '📁 앨범 이동'으로 원하는 앨범에 옮길 수 있어요. 새 사진은 앨범을 열고 올려 주세요.")

    if not pics:
        st.info("이 앨범에는 아직 사진이 없어요.")
        return

    # 댓글은 사진마다 따로 부르지 않고 한 번에 불러와서 사진별로 나눠요 (빠름)
    comments, cm_ok = {}, True
    try:
        allc = (db.table("photo_comments").select("*").in_("photo_id", [p["id"] for p in pics])
                .order("created_at").execute().data or [])
        for c in allc:
            comments.setdefault(c["photo_id"], []).append(c)
    except Exception:
        cm_ok = False
        st.warning("💬 댓글 표(`photo_comments`)가 아직 없어요. (사진은 그대로 볼 수 있어요)")

    rx = load_reactions("photo", [p["id"] for p in pics])      # 😆 반응도 한 번에 불러와요
    zip_download(pics, tag)

    cols = st.columns(3)
    for i, p in enumerate(pics):
        with cols[i % 3].container(border=True, key=f"card_ph{p['id']}"):
            data = None
            try:
                data = photo_bytes(p["path"])
                st.image(data, width="stretch")
            except Exception:
                st.warning("사진을 불러오지 못했어요.")
            cs = comments.get(p["id"], [])
            cnt = f"  ·  💬 {len(cs)}" if cs else ""
            st.caption(f"{p.get('caption') or ''}  ·  {p['author']}{cnt}")
            reaction_bar(me, "photo", p["id"], None if rx is None else rx.get(p["id"], []))
            b1, b2, b3 = st.columns(3)
            if data:
                b1.download_button("⬇", data, file_name=photo_filename(p), key=f"pdl{p['id']}", help="다운로드",
                                   mime=MIME.get(p["path"].rsplit(".", 1)[-1].lower(), "image/jpeg"), width="stretch")
            if can_edit(me, p):
                if albums:
                    with b2.popover("📁", help="앨범 이동", width="stretch"):
                        names = {a["id"]: a["name"] for a in albums}
                        opts = [a["id"] for a in albums if a["id"] != album_id]
                        if not opts:
                            st.caption("옮길 다른 앨범이 없어요.")
                        else:
                            to = st.selectbox("어느 앨범으로?", opts, format_func=lambda k: names[k], key=f"mv{p['id']}")
                            if st.button("이동", key=f"mvb{p['id']}", type="primary"):
                                db.table("photos").update({"album_id": to}).eq("id", p["id"]).execute(); st.rerun()
                if b3.button("🗑", key=f"pdel{p['id']}", help="사진 삭제", width="stretch"):
                    db.storage.from_("photos").remove([p["path"]])
                    db.table("photos").delete().eq("id", p["id"]).execute()   # 댓글도 자동 삭제
                    drop_reactions("photo", [p["id"]]); st.rerun()
            if cm_ok:
                photo_comments(me, p, cs)


def photo_comments(me, p, cs):
    """사진 한 장의 댓글 목록 + 쓰기 (제목이 바뀌지 않게 해서 다시 그려져도 열린 상태 유지)"""
    with st.expander("💬 댓글 보기 · 쓰기"):
        if not cs:
            st.caption("첫 댓글을 남겨 보세요.")
        for c in cs:
            when = str(c.get("created_at", ""))[5:16].replace("T", " ").replace("-", "/")
            st.markdown(f"**{html.escape(c['author'])}** · <span style='color:#8a98a8;font-size:12px'>{html.escape(when)}</span>",
                        unsafe_allow_html=True)
            st.write(c["body"])
            if can_edit(me, c):
                if st.button("댓글 삭제", key=f"pcdel{c['id']}", type="tertiary"):
                    db.table("photo_comments").delete().eq("id", c["id"]).execute(); st.rerun()
        with st.form(f"pc{p['id']}", clear_on_submit=True):
            txt = st.text_input("댓글", placeholder="댓글을 적어 보세요", label_visibility="collapsed")
            if st.form_submit_button("등록") and txt.strip():
                db.table("photo_comments").insert({"photo_id": p["id"], "body": txt.strip()[:500],
                                                   "author": me["name"], "author_id": me["username"]}).execute()
                notify(me, "🖼 사진첩", f"사진에 댓글: {_short(txt)}")
                st.rerun()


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
                notify(me, "💬 Q&A", f"새 질문: {_short(title)}")
                st.rerun()

    qs = rows("questions")
    answers = {}                                     # 답변은 질문마다 따로 부르지 않고 한 번에 불러와요 (빠름)
    if qs:
        for a in (db.table("answers").select("*").in_("question_id", [q["id"] for q in qs])
                  .order("created_at").execute().data or []):
            answers.setdefault(a["question_id"], []).append(a)
    for q in qs:
        tag = "✅ 해결됨" if q["solved"] else "⏳ 답변 대기"
        with st.expander(f"{tag}  |  {q['title']}  —  {q['author']}"):
            st.write(q.get("body") or "")
            mine = can_edit(me, q)
            if mine:
                b1, b2, _ = st.columns([1, 1, 4])
                if b1.button("해결 취소" if q["solved"] else "해결로 표시", key=f"sol{q['id']}"):
                    db.table("questions").update({"solved": not q["solved"]}).eq("id", q["id"]).execute(); st.rerun()
                if b2.button("질문 삭제", key=f"qdel{q['id']}"):
                    db.table("questions").delete().eq("id", q["id"]).execute(); st.rerun()
            st.markdown("---")
            for a in answers.get(q["id"], []):
                st.markdown(f"💬 {a['body']}")
                st.caption(a["author"])
                if can_edit(me, a) and st.button("답변 삭제", key=f"adel{a['id']}", type="tertiary"):
                    db.table("answers").delete().eq("id", a["id"]).execute(); st.rerun()
            with st.form(f"ans{q['id']}", clear_on_submit=True):
                txt = st.text_area("답변 쓰기", key=f"ta{q['id']}")
                if st.form_submit_button("답변 올리기") and txt.strip():
                    db.table("answers").insert({"question_id": q["id"], "body": txt.strip(),
                                                "author": me["name"], "author_id": me["username"]}).execute()
                    notify(me, "💬 Q&A", f"'{_short(q['title'], 15)}'에 답변: {_short(txt)}")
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
        with st.container(border=True, key=f"card_u{u['username']}"):
            a, b = st.columns([3, 2])
            a.markdown(f"**{u['name']}** ({u['username']})  ·  {label.get(u['status'], u['status'])}")
            with b:
                c1, c2 = st.columns(2)
                if u["status"] != "approved" and c1.button("승인", key=f"ok{u['id']}", type="primary"):
                    db.table("users").update({"status": "approved"}).eq("id", u["id"]).execute(); st.rerun()
                if u["status"] == "approved" and c1.button("사용 중지", key=f"off{u['id']}"):
                    db.table("users").update({"status": "disabled"}).eq("id", u["id"]).execute()
                    drop_user_tokens(u["username"]); st.rerun()      # 모든 기기 자동 로그인도 해제
                if c2.button("삭제", key=f"del{u['id']}"):
                    db.table("users").delete().eq("id", u["id"]).execute()
                    drop_user_tokens(u["username"]); st.rerun()


# ─────────────────────────────────────────────
# 8. 화면 시작
# ─────────────────────────────────────────────
me = st.session_state.get("user")
url_tok = st.query_params.get("yt")          # cookie_bridge가 넘겨준 열쇠
if url_tok:
    del st.query_params["yt"]                # 주소창에서 바로 지워요
if not me and not st.session_state.get("no_auto"):
    # 자동 로그인: 쿠키(서버가 받은 것) 또는 브라우저가 넘겨준 열쇠를 DB와 맞춰 봐요
    tok = read_cookie() or url_tok
    if tok:
        me = user_from_token(tok)
        if me:
            st.session_state.update(user=me, token=tok)
        else:
            st.session_state.update(no_auto=True, clear_cookie=True)   # 만료·무효 열쇠는 지워요
if not me:
    if not st.session_state.get("no_auto") and not url_tok:
        cookie_bridge()                      # 쿠키에 열쇠가 있으면 브라우저가 한 번 넘겨줌
    login_page()
    st.stop()

if st.session_state.pop("set_cookie", None):
    write_cookie(st.session_state["token"], TOKEN_DAYS)   # 방금 '로그인 상태 유지'로 로그인함

# 😆 반응 버튼이 잠깐 기억해 둔 목록은 화면 전체를 새로 그릴 때마다 비워요 (항상 최신 반응을 보여 주려고)
for _k in [k for k in st.session_state if str(k).startswith("rx_cache_")]:
    del st.session_state[_k]

# 접속 중에 사용 중지·삭제되면 로그아웃 (매번이 아니라 1분에 한 번만 확인해서 가볍게)
if not me["admin"] and (st.session_state.get("_ucheck", 0) + 60 < dt.datetime.now().timestamp()):
    cur = rows("users", username=me["username"])
    if not cur or cur[0]["status"] != "approved":
        logout()
    st.session_state["_ucheck"] = dt.datetime.now().timestamp()

# ── 배경 + 상단 메뉴바 (휴대폰에서도 바로 보이게 화면 맨 위에 가로로) ──
st.markdown(christmas_css("app") + RX_CSS, unsafe_allow_html=True)
update_ticker()                         # 📣 맨 위: 최근 업데이트 흐르는 띠
menu_list = ["🏠 홈", "📢 공지사항", "📅 달력", "🖼 사진첩", "💬 Q&A"] + (["👥 회원 관리"] if me["admin"] else [])
goto = st.session_state.pop("goto_menu", None)      # 🔔 알림을 눌렀을 때 그 메뉴로 이동
if goto in menu_list:
    st.session_state["menu"] = goto
# 한 줄 가로 배치: 왼쪽 YUNANTAE, 오른쪽 위 작은 🔔·로그아웃 (휴대폰에서도 줄이 나뉘지 않게 wrap=False)
with st.container(horizontal=True, wrap=False, vertical_alignment="center", gap="small"):
    st.markdown(f"<div style='white-space:nowrap'>{rainbow(size=28, shadow=False)}</div>",
                unsafe_allow_html=True, width="stretch")
    with st.container(horizontal=True, wrap=False, width="content", vertical_alignment="center", gap="small"):
        notif_bell(me)                      # 🔔과 로그아웃을 오른쪽 끝에 붙여서 묶어요
        if st.button("로그아웃", type="tertiary", key="logout_btn",
                     help=f"{me['name']}님 로그아웃 · 이 기기의 자동 로그인도 함께 풀려요"):
            logout()

menu = st.segmented_control("메뉴", menu_list, default=None if "menu" in st.session_state else menu_list[0], required=True,
                            key="menu", label_visibility="collapsed", width="stretch")
menu = menu or menu_list[0]
if st.session_state.get("_last_menu") != menu:      # 메뉴를 새로 누르면 공지는 목록, 사진첩은 앨범 목록부터
    if not goto:
        st.session_state.update(notice_id=None, notice_mode=None, album=None)
    st.session_state["_last_menu"] = menu

try:
    if menu.startswith("🏠"):
        home_page(me)
    elif menu.startswith("📢"):
        notice_page(me)
    elif menu.startswith("📅"):
        calendar_page(me)
    elif menu.startswith("🖼"):
        photos_page(me)
    elif menu.startswith("💬"):
        qna_page(me)
    else:
        members_page()
except Exception as e:
    text = str(e)
    st.error("⚠️ 이 메뉴의 자료를 불러오지 못했어요.")
    if "PGRST205" in text or "does not exist" in text or "schema cache" in text:
        st.markdown("이 메뉴가 쓰는 **표가 Supabase에 아직 없어요.** SQL Editor에서 표 만들기 SQL을 Run 해 주세요. "
                    "이미 Run 했다면 `notify pgrst, 'reload schema';` 한 줄을 더 Run 해 주세요.")
    elif "42501" in text or "permission denied" in text:
        st.markdown("표는 있는데 **앱에 사용 권한이 없어요.** SQL Editor에서 `grant all on all tables in schema public to service_role;`을 Run 해 주세요.")
    with st.expander("자세한 오류 (관리자용)"):
        st.code(f"{type(e).__name__}: {text[:500]}")
