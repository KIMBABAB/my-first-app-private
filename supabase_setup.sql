-- 나의 공유 공간: Supabase 표 만들기
-- Supabase 화면 왼쪽 [SQL Editor] → 이 내용을 통째로 붙여 넣고 [Run]

create table if not exists users (
  id bigint generated always as identity primary key,
  username text unique not null,
  name text not null,
  pw_hash text not null,
  status text not null default 'pending',
  created_at timestamptz default now()
);

create table if not exists events (
  id bigint generated always as identity primary key,
  ev_date date not null,
  ev_time text,
  title text not null,
  memo text,
  author text not null,
  author_id text,
  created_at timestamptz default now()
);

create table if not exists photos (
  id bigint generated always as identity primary key,
  path text not null,
  caption text,
  author text not null,
  author_id text,
  created_at timestamptz default now()
);

create table if not exists questions (
  id bigint generated always as identity primary key,
  title text not null,
  body text,
  author text not null,
  author_id text,
  solved boolean not null default false,
  created_at timestamptz default now()
);

create table if not exists answers (
  id bigint generated always as identity primary key,
  question_id bigint not null references questions(id) on delete cascade,
  body text not null,
  author text not null,
  author_id text,
  created_at timestamptz default now()
);

-- 보안: 바깥에서 표를 직접 읽거나 쓰지 못하게 잠가요 (앱은 비밀 키로만 접근)
alter table users     enable row level security;
alter table events    enable row level security;
alter table photos    enable row level security;
alter table questions enable row level security;
alter table answers   enable row level security;

-- 사진 보관함(비공개) 만들기
insert into storage.buckets (id, name, public)
values ('photos', 'photos', false)
on conflict (id) do nothing;

-- ─────────────────────────────────────────────
-- 🔔 알림 (2026-12-07 추가) — 이 부분만 따로 Run 해도 안전해요
-- ─────────────────────────────────────────────
create table if not exists notifications (
  id bigint generated always as identity primary key,
  menu text,
  message text not null,
  author text not null,
  author_id text,
  created_at timestamptz default now()
);
create table if not exists notif_seen (
  username text primary key,
  last_id bigint not null default 0,
  updated_at timestamptz default now()
);
alter table notifications enable row level security;
alter table notif_seen    enable row level security;
grant all on notifications to service_role;
grant all on notif_seen    to service_role;
grant all on all sequences in schema public to service_role;
notify pgrst, 'reload schema';

-- ─────────────────────────────────────────────
-- 📁 사진 앨범 (2026-12-07 추가) — 이 부분만 따로 Run 해도 안전해요
--   앨범을 지우면 그 앨범의 사진(→ 댓글)도 함께 지워져요. 예전 사진은 album_id가 비어 '미분류'로 보여요.
-- ─────────────────────────────────────────────
create table if not exists albums (
  id bigint generated always as identity primary key,
  name text not null,
  description text,
  author text not null,
  author_id text,
  created_at timestamptz default now()
);
alter table photos add column if not exists album_id bigint references albums(id) on delete cascade;
create index if not exists photos_album_id_idx on photos(album_id);
alter table albums enable row level security;
grant all on albums to service_role;
grant all on all sequences in schema public to service_role;
notify pgrst, 'reload schema';

-- ─────────────────────────────────────────────
-- 📢 공지사항 조회수 (2026-12-07 추가)
-- ─────────────────────────────────────────────
alter table notices add column if not exists views integer not null default 0;
notify pgrst, 'reload schema';

-- ─────────────────────────────────────────────
-- 😆 이모티콘 반응 (2026-12-08 추가) — 이 부분만 따로 Run 해도 안전해요
--   target: 'notice'(공지) / 'event'(일정) / 'photo'(사진), target_id: 그 글의 번호
--   한 사람이 같은 글에 같은 이모티콘은 한 번만 (다시 누르면 앱이 지워서 취소)
-- ─────────────────────────────────────────────
create table if not exists reactions (
  id bigint generated always as identity primary key,
  target text not null,
  target_id bigint not null,
  emoji text not null,
  username text not null,
  name text not null,
  created_at timestamptz default now(),
  unique (target, target_id, emoji, username)
);
create index if not exists reactions_target_idx on reactions(target, target_id);
alter table reactions enable row level security;
grant all on reactions to service_role;
grant all on all sequences in schema public to service_role;
notify pgrst, 'reload schema';

-- ─────────────────────────────────────────────
-- 💬 일정 댓글 (2026-12-08 추가) — 이 부분만 따로 Run 해도 안전해요
--   일정을 지우면 그 일정의 댓글도 함께 지워져요.
-- ─────────────────────────────────────────────
create table if not exists event_comments (
  id bigint generated always as identity primary key,
  event_id bigint not null references events(id) on delete cascade,
  body text not null,
  author text not null,
  author_id text,
  created_at timestamptz default now()
);
create index if not exists event_comments_event_id_idx on event_comments(event_id);
alter table event_comments enable row level security;
grant all on event_comments to service_role;
grant all on all sequences in schema public to service_role;
notify pgrst, 'reload schema';
