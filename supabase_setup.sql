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
