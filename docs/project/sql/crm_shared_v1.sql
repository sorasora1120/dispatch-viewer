-- 共通 CRM（2026-12-14、Supabase に適用済み・migration 名 crm_shared_v1）。1店1行。Web と動画の連絡履歴は crm_touches に事業ごと。
-- 書き込みは SECURITY DEFINER の関数だけ（しくみごとのトークン）。読むのは Sora のログインだけ。
-- _ops_auth は crm_register_gate.sql、crm_check は crm_check_v2.sql で上書き済み。
create table if not exists public.crm_shops (
  business_id text primary key,             -- 例 jp:<dedup_key> / ca:<名前@緯度,経度>
  name text not null, region text, address text, industry text,
  website text, instagram text, facebook text, email text, phone text,
  source text, source_date date, confidence text,
  web_fit int, web_why text, video_fit int, video_why text,
  sales_status text, interest text,
  do_not_contact boolean not null default false, dnc_reason text, dnc_at timestamptz,
  next_action text, owner_agent text,
  facts jsonb not null default '{}'::jsonb, guesses jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(), updated_at timestamptz not null default now()
);
create index if not exists crm_shops_email on public.crm_shops (lower(email));

create table if not exists public.crm_touches (
  id bigint generated always as identity primary key,
  business_id text not null references public.crm_shops(business_id),
  business text not null check (business in ('web','video')),
  channel text not null, direction text not null check (direction in ('out','in','note')),
  kind text, at timestamptz not null, subject text, summary text, result text,
  source text not null, source_ref text not null, unique (source, source_ref)
);
create index if not exists crm_touches_shop on public.crm_touches (business_id, at desc);

create table if not exists public.ops_tokens (source text primary key, token_hash text not null, created_at timestamptz not null default now());
create table if not exists public.ops_flags (key text primary key, value text not null, updated_at timestamptz not null default now(), updated_by text);
insert into public.ops_flags(key, value, updated_by) values ('stop_all', 'off', 'init') on conflict do nothing;
create table if not exists public.ops_runs (id bigint generated always as identity primary key, source text not null,
  started_at timestamptz not null default now(), status text not null, summary jsonb);
create table if not exists public.ops_approvals (
  id bigint generated always as identity primary key, business text, action text not null, target text, detail jsonb, expires_at timestamptz,
  status text not null default 'pending' check (status in ('pending','approved','rejected','expired','done')),
  requested_by text, decided_at timestamptz, decided_by text, idempotency_key text unique, created_at timestamptz not null default now()
);

alter table public.crm_shops enable row level security;
alter table public.crm_touches enable row level security;
alter table public.ops_tokens enable row level security;
alter table public.ops_flags enable row level security;
alter table public.ops_runs enable row level security;
alter table public.ops_approvals enable row level security;
do $$ declare t text; begin
  foreach t in array array['crm_shops','crm_touches','ops_flags','ops_runs','ops_approvals'] loop
    execute format('drop policy if exists owner_read on public.%I', t);
    execute format('create policy owner_read on public.%I for select to authenticated using (auth.uid() = ''74961dcf-045b-4ca9-900c-997ba0a5a422''::uuid)', t);
  end loop; end $$;

create extension if not exists pgcrypto with schema extensions;

create or replace function public.crm_sync(p_source text, p_token text, p_shops jsonb, p_touches jsonb)
returns jsonb language plpgsql security definer set search_path = public as $$
declare s jsonb; t jsonb; ns int := 0; nt int := 0;
begin
  perform _ops_auth(p_source, p_token);
  if jsonb_array_length(coalesce(p_shops,'[]')) > 2000 or jsonb_array_length(coalesce(p_touches,'[]')) > 2000 then
    raise exception 'too many rows in one call'; end if;
  for s in select * from jsonb_array_elements(coalesce(p_shops,'[]')) loop
    insert into crm_shops as c (business_id, name, region, address, industry, website, instagram, facebook, email, phone,
      source, source_date, confidence, web_fit, web_why, video_fit, video_why, sales_status, interest,
      do_not_contact, dnc_reason, dnc_at, next_action, owner_agent, facts, guesses)
    values (s->>'business_id', s->>'name', s->>'region', s->>'address', s->>'industry', s->>'website', s->>'instagram',
      s->>'facebook', s->>'email', s->>'phone', p_source, (s->>'source_date')::date, s->>'confidence',
      (s->>'web_fit')::int, s->>'web_why', (s->>'video_fit')::int, s->>'video_why', s->>'sales_status', s->>'interest',
      coalesce((s->>'do_not_contact')::boolean, false), s->>'dnc_reason',
      case when (s->>'do_not_contact')::boolean then now() end, s->>'next_action', s->>'owner_agent',
      coalesce(s->'facts','{}'), coalesce(s->'guesses','{}'))
    on conflict (business_id) do update set
      name = coalesce(excluded.name, c.name), region = coalesce(excluded.region, c.region),
      address = coalesce(excluded.address, c.address), industry = coalesce(excluded.industry, c.industry),
      website = coalesce(excluded.website, c.website), instagram = coalesce(excluded.instagram, c.instagram),
      facebook = coalesce(excluded.facebook, c.facebook), email = coalesce(excluded.email, c.email),
      phone = coalesce(excluded.phone, c.phone), source_date = coalesce(excluded.source_date, c.source_date),
      confidence = coalesce(excluded.confidence, c.confidence),
      web_fit = coalesce(excluded.web_fit, c.web_fit), web_why = coalesce(excluded.web_why, c.web_why),
      video_fit = coalesce(excluded.video_fit, c.video_fit), video_why = coalesce(excluded.video_why, c.video_why),
      sales_status = coalesce(excluded.sales_status, c.sales_status), interest = coalesce(excluded.interest, c.interest),
      do_not_contact = c.do_not_contact or excluded.do_not_contact,   -- 配信停止は同期で戻さない
      dnc_reason = case when c.do_not_contact then c.dnc_reason else excluded.dnc_reason end,
      dnc_at = case when c.do_not_contact then c.dnc_at when excluded.do_not_contact then now() end,
      next_action = coalesce(excluded.next_action, c.next_action), owner_agent = coalesce(excluded.owner_agent, c.owner_agent),
      facts = c.facts || excluded.facts, guesses = c.guesses || excluded.guesses, updated_at = now();
    ns := ns + 1;
  end loop;
  for t in select * from jsonb_array_elements(coalesce(p_touches,'[]')) loop
    insert into crm_touches(business_id, business, channel, direction, kind, at, subject, summary, result, source, source_ref)
    values (t->>'business_id', t->>'business', t->>'channel', t->>'direction', t->>'kind', (t->>'at')::timestamptz,
      t->>'subject', left(t->>'summary', 2000), t->>'result', p_source, t->>'source_ref')
    on conflict (source, source_ref) do update set result = coalesce(excluded.result, crm_touches.result);
    nt := nt + 1;
  end loop;
  return jsonb_build_object('shops', ns, 'touches', nt);
end $$;

create or replace function public.ops_log_run(p_source text, p_token text, p_status text, p_summary jsonb)
returns bigint language plpgsql security definer set search_path = public as $$
declare i bigint; begin
  perform _ops_auth(p_source, p_token);
  insert into ops_runs(source, status, summary) values (p_source, left(p_status, 40), p_summary) returning id into i;
  return i;
end $$;

revoke all on function public.crm_sync(text,text,jsonb,jsonb) from public;
revoke all on function public.ops_log_run(text,text,text,jsonb) from public;
grant execute on function public.crm_sync(text,text,jsonb,jsonb) to anon, authenticated;
grant execute on function public.ops_log_run(text,text,text,jsonb) to anon, authenticated;

-- crm_count（2026-12-14、適用済み）：移行の照合用。そのしくみが入れた件数だけ返す
create or replace function public.crm_count(p_source text, p_token text)
returns jsonb language plpgsql security definer set search_path = public as $$
begin
  perform _ops_auth(p_source, p_token);
  return jsonb_build_object(
    'shops', (select count(*) from crm_shops where source = p_source),
    'touches', (select count(*) from crm_touches where source = p_source),
    'do_not_contact', (select count(*) from crm_shops where source = p_source and do_not_contact));
end $$;
revoke all on function public.crm_count(text,text) from public;
grant execute on function public.crm_count(text,text) to anon, authenticated;
