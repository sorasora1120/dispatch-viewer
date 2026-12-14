-- 共通 CRM v2（2026-12-14 夜、足すだけの変更）。★ まだ本番（Supabase）には入れていない。Sora の OK のあとで入れる。
-- 前の表・列・関数は消さない。ローカルの Postgres で docs/project/sql/test/run_tests.sh が全部通ったもの。
--  1. 変更の履歴（crm_shop_history）
--  2. 同じお店かもしれない候補（crm_merge_candidates）：自動でまとめない・人が見る
--  3. 移行の取り消し（batch と crm_rollback_batch）：配信停止・ほかのしくみの記録は消さない
--  4. Discord の承認・STOP・RETRY（ops_commands・ops_audit）：二重に押しても1回・承認できる人だけ・期限つき

-- ---------- 0. しくみに discord-bot を足す ----------
create or replace function public._ops_auth(p_source text, p_token text) returns void
language plpgsql security definer set search_path = public, extensions as $$
declare h text := encode(extensions.digest(coalesce(p_token,''), 'sha256'), 'hex'); cur text; open_reg text;
begin
  if p_source not in ('video-agency','sales-agent','control-center','discord-bot') then raise exception 'unknown source'; end if;
  if length(coalesce(p_token,'')) < 20 then raise exception 'token too short'; end if;
  select token_hash into cur from ops_tokens where source = p_source;
  if cur is null then
    select value into open_reg from ops_flags where key = 'register:' || p_source;
    if coalesce(open_reg,'off') <> 'on' then raise exception 'source not open for registration'; end if;
    insert into ops_tokens(source, token_hash) values (p_source, h);
    update ops_flags set value = 'off', updated_at = now(), updated_by = 'registered' where key = 'register:' || p_source;
  elsif cur <> h then raise exception 'bad token'; end if;
end $$;
revoke all on function public._ops_auth(text,text) from public, anon, authenticated;

-- ---------- 1. 変更の履歴 ----------
create table if not exists public.crm_shop_history (
  id bigint generated always as identity primary key,
  business_id text not null, at timestamptz not null default now(), source text, op text not null, changed jsonb not null
);
create index if not exists crm_shop_history_shop on public.crm_shop_history (business_id, at desc);
alter table public.crm_shop_history enable row level security;
drop policy if exists owner_read on public.crm_shop_history;
create policy owner_read on public.crm_shop_history for select to authenticated using (auth.uid() = '74961dcf-045b-4ca9-900c-997ba0a5a422'::uuid);

create or replace function public._crm_shop_history() returns trigger language plpgsql security definer set search_path = public as $$
declare o jsonb; n jsonb; d jsonb := '{}'; k text;
begin
  if tg_op = 'DELETE' then
    insert into crm_shop_history(business_id, source, op, changed) values (old.business_id, current_setting('crm.source', true), 'delete', to_jsonb(old));
    return old;
  end if;
  n := to_jsonb(new) - 'updated_at' - 'created_at';
  if tg_op = 'INSERT' then
    insert into crm_shop_history(business_id, source, op, changed) values (new.business_id, current_setting('crm.source', true), 'insert', n);
    return new;
  end if;
  o := to_jsonb(old) - 'updated_at' - 'created_at';
  for k in select jsonb_object_keys(n) loop
    if (o -> k) is distinct from (n -> k) then d := d || jsonb_build_object(k, jsonb_build_array(o -> k, n -> k)); end if;
  end loop;
  if d <> '{}'::jsonb then
    insert into crm_shop_history(business_id, source, op, changed) values (new.business_id, current_setting('crm.source', true), 'update', d);
  end if;
  return new;
end $$;
drop trigger if exists crm_shop_history on public.crm_shops;
revoke all on function public._crm_shop_history() from public, anon, authenticated;
create trigger crm_shop_history after insert or update or delete on public.crm_shops for each row execute function public._crm_shop_history();

-- ---------- 2. 同じお店かもしれない候補（まとめない） ----------
create table if not exists public.crm_merge_candidates (
  id bigint generated always as identity primary key,
  a text not null, b text not null, reason text not null,
  status text not null default 'open' check (status in ('open','same','different')),
  created_at timestamptz not null default now(),
  unique (a, b, reason), check (a < b)
);
alter table public.crm_merge_candidates enable row level security;
drop policy if exists owner_read on public.crm_merge_candidates;
create policy owner_read on public.crm_merge_candidates for select to authenticated using (auth.uid() = '74961dcf-045b-4ca9-900c-997ba0a5a422'::uuid);

create or replace function public._crm_norm(t text) returns text language sql immutable as $$
  select regexp_replace(lower(coalesce(t,'')), '[\s　・\-_.,''"()（）&＆]|株式会社|有限会社|合同会社', '', 'g') $$;
revoke all on function public._crm_norm(text) from public, anon, authenticated;

-- 候補さがしを速くする索引（1件ごとに全部を読まない）
create index if not exists crm_shops_norm_name on public.crm_shops (public._crm_norm(name), region);
create index if not exists crm_shops_phone_digits on public.crm_shops ((regexp_replace(phone, '\D', '', 'g')));

create or replace function public._crm_candidates(p_id text) returns void language plpgsql security definer set search_path = public as $$
declare s crm_shops;
begin
  select * into s from crm_shops where business_id = p_id;
  if not found then return; end if;
  -- 同じアドレス（ID が違う）
  insert into crm_merge_candidates(a, b, reason)
    select least(s.business_id, c.business_id), greatest(s.business_id, c.business_id), 'same_email'
    from crm_shops c where nullif(trim(s.email),'') is not null and lower(c.email) = lower(s.email) and c.business_id <> s.business_id
  on conflict do nothing;
  -- 同じ電話（ID が違う）
  insert into crm_merge_candidates(a, b, reason)
    select least(s.business_id, c.business_id), greatest(s.business_id, c.business_id), 'same_phone'
    from crm_shops c where length(regexp_replace(coalesce(s.phone,''),'\D','','g')) >= 8
      and regexp_replace(c.phone,'\D','','g') = regexp_replace(s.phone,'\D','','g')
      and c.business_id <> s.business_id
  on conflict do nothing;
  -- 同じ名前・同じ地域：住所も同じ（または片方が空）の時だけ候補。住所が違えば支店として別のまま（候補にもしない）
  insert into crm_merge_candidates(a, b, reason)
    select least(s.business_id, c.business_id), greatest(s.business_id, c.business_id), 'same_name'
    from crm_shops c where _crm_norm(c.name) = _crm_norm(s.name) and c.region is not distinct from s.region
      and _crm_norm(s.name) <> '' and c.business_id <> s.business_id
      and (coalesce(c.address,'') = '' or coalesce(s.address,'') = '' or _crm_norm(c.address) = _crm_norm(s.address))
  on conflict do nothing;
end $$;
revoke all on function public._crm_candidates(text) from public, anon, authenticated;

-- ---------- 3. 移行の取り消し用の batch ----------
alter table public.crm_shops add column if not exists batch text;
alter table public.crm_touches add column if not exists batch text;
insert into public.ops_flags(key, value, updated_by) values ('allow_rollback', 'off', 'init') on conflict do nothing;

-- crm_sync（同じ名前・同じ引数で上書き。今までの動きはそのまま、batch・履歴・候補を足す）
create or replace function public.crm_sync(p_source text, p_token text, p_shops jsonb, p_touches jsonb)
returns jsonb language plpgsql security definer set search_path = public as $$
declare s jsonb; t jsonb; ns int := 0; nt int := 0; o crm_shops; n crm_shops;
begin
  perform _ops_auth(p_source, p_token);
  if jsonb_array_length(coalesce(p_shops,'[]')) > 2000 or jsonb_array_length(coalesce(p_touches,'[]')) > 2000 then
    raise exception 'too many rows in one call'; end if;
  perform set_config('crm.source', p_source, true);
  for s in select * from jsonb_array_elements(coalesce(p_shops,'[]')) loop
    if coalesce(s->>'business_id','') = '' or coalesce(s->>'name','') = '' then raise exception 'shop without business_id or name'; end if;
    select * into o from crm_shops where business_id = s->>'business_id';
    insert into crm_shops as c (business_id, name, region, address, industry, website, instagram, facebook, email, phone,
      source, source_date, confidence, web_fit, web_why, video_fit, video_why, sales_status, interest,
      do_not_contact, dnc_reason, dnc_at, next_action, owner_agent, facts, guesses, batch)
    values (s->>'business_id', s->>'name', s->>'region', s->>'address', s->>'industry', s->>'website', s->>'instagram',
      s->>'facebook', nullif(trim(s->>'email'),''), nullif(trim(s->>'phone'),''), p_source, (s->>'source_date')::date, s->>'confidence',
      (s->>'web_fit')::int, s->>'web_why', (s->>'video_fit')::int, s->>'video_why', s->>'sales_status', s->>'interest',
      coalesce((s->>'do_not_contact')::boolean, false), s->>'dnc_reason',
      case when (s->>'do_not_contact')::boolean then now() end, s->>'next_action', s->>'owner_agent',
      coalesce(s->'facts','{}'), coalesce(s->'guesses','{}'), s->>'batch')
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
      -- batch は最初に入れた時のまま（取り消しで、ほかの移行が更新したお店を消さないため）
    select * into n from crm_shops where business_id = s->>'business_id';
    if o.business_id is null or o.name is distinct from n.name or o.email is distinct from n.email
       or o.phone is distinct from n.phone or o.address is distinct from n.address then
      perform _crm_candidates(s->>'business_id');  -- 新しいお店か、名前・連絡先・住所が変わった時だけ
    end if;
    ns := ns + 1;
  end loop;
  for t in select * from jsonb_array_elements(coalesce(p_touches,'[]')) loop
    if not exists (select 1 from crm_shops where business_id = t->>'business_id') then
      raise exception 'touch for unknown shop (send the shop first)'; end if;
    insert into crm_touches(business_id, business, channel, direction, kind, at, subject, summary, result, source, source_ref, batch)
    values (t->>'business_id', t->>'business', t->>'channel', t->>'direction', t->>'kind', (t->>'at')::timestamptz,
      t->>'subject', left(t->>'summary', 2000), t->>'result', p_source, t->>'source_ref', t->>'batch')
    on conflict (source, source_ref) do update set result = coalesce(excluded.result, crm_touches.result);
    nt := nt + 1;
  end loop;
  return jsonb_build_object('shops', ns, 'touches', nt);
end $$;
revoke all on function public.crm_sync(text,text,jsonb,jsonb) from public;
grant execute on function public.crm_sync(text,text,jsonb,jsonb) to anon, authenticated;

-- 取り消し：allow_rollback が on の時だけ。そのしくみ・その batch で入れた連絡と、
-- そのしくみ・その batch で最初に作ったお店のうち「配信停止でない・ほかの連絡が残っていない」ものだけ消す
create or replace function public.crm_rollback_batch(p_source text, p_token text, p_batch text)
returns jsonb language plpgsql security definer set search_path = public as $$
declare nt int; ns int; kept int;
begin
  perform _ops_auth(p_source, p_token);
  if coalesce((select value from ops_flags where key = 'allow_rollback'), 'off') <> 'on' then raise exception 'rollback not allowed'; end if;
  if coalesce(p_batch,'') = '' then raise exception 'batch required'; end if;
  perform set_config('crm.source', p_source, true);
  delete from crm_touches where source = p_source and batch = p_batch;
  get diagnostics nt = row_count;
  -- 残すお店：配信停止・連絡が残っている・ほかのしくみがあとから書き足した（履歴に別の source の update がある）
  create temp table _rb_keep on commit drop as
    select s.business_id from crm_shops s where s.source = p_source and s.batch = p_batch
      and (s.do_not_contact or exists (select 1 from crm_touches t where t.business_id = s.business_id)
           or exists (select 1 from crm_shop_history h where h.business_id = s.business_id and h.op = 'update'
                      and coalesce(h.source,'') <> p_source));
  select count(*) into kept from _rb_keep;
  delete from crm_merge_candidates m using crm_shops s where s.source = p_source and s.batch = p_batch
    and s.business_id not in (select business_id from _rb_keep) and (m.a = s.business_id or m.b = s.business_id);
  delete from crm_shops s where s.source = p_source and s.batch = p_batch
    and s.business_id not in (select business_id from _rb_keep);
  get diagnostics ns = row_count;
  update ops_flags set value = 'off', updated_at = now(), updated_by = 'rollback done' where key = 'allow_rollback';
  return jsonb_build_object('touches_deleted', nt, 'shops_deleted', ns, 'shops_kept', kept);
end $$;
revoke all on function public.crm_rollback_batch(text,text,text) from public;
grant execute on function public.crm_rollback_batch(text,text,text) to anon, authenticated;

-- ---------- 4. Discord の操作（承認・STOP・RETRY） ----------
create table if not exists public.ops_audit (
  id bigint generated always as identity primary key,
  at timestamptz not null default now(), actor text not null, action text not null, target text, detail jsonb
);
create or replace function public._ops_audit_append_only() returns trigger language plpgsql as $$
begin raise exception 'ops_audit is append-only'; end $$;
drop trigger if exists ops_audit_no_change on public.ops_audit;
create trigger ops_audit_no_change before update or delete on public.ops_audit for each row execute function public._ops_audit_append_only();
alter table public.ops_audit enable row level security;
revoke truncate, update, delete on public.ops_audit from public, anon, authenticated;
drop policy if exists owner_read on public.ops_audit;
create policy owner_read on public.ops_audit for select to authenticated using (auth.uid() = '74961dcf-045b-4ca9-900c-997ba0a5a422'::uuid);

create table if not exists public.ops_commands (
  id bigint generated always as identity primary key,
  command text not null check (command in ('START','STOP','RESUME','RETRY')),
  target text, requested_by text not null, idempotency_key text not null unique,
  status text not null default 'queued' check (status in ('queued','taken','done','failed','expired')),
  taken_by text, taken_at timestamptz, done_at timestamptz, result jsonb,
  expires_at timestamptz not null, created_at timestamptz not null default now()
);
alter table public.ops_commands enable row level security;
drop policy if exists owner_read on public.ops_commands;
create policy owner_read on public.ops_commands for select to authenticated using (auth.uid() = '74961dcf-045b-4ca9-900c-997ba0a5a422'::uuid);
-- 承認できる人（Discord のユーザー ID、カンマ区切り）。空なら誰も承認できない
insert into public.ops_flags(key, value, updated_by) values ('approvers', '', 'init') on conflict do nothing;

create or replace function public._ops_is_approver(p_actor text) returns boolean language sql stable security definer set search_path = public as $$
  select coalesce(p_actor,'') <> '' and p_actor = any(string_to_array(coalesce((select value from ops_flags where key='approvers'),''), ',')) $$;
revoke all on function public._ops_is_approver(text) from public, anon, authenticated;

-- 承認をお願いする（しくみから）。同じ idempotency_key なら前の1件を返す
create or replace function public.ops_request_approval(p_source text, p_token text, p_business text, p_action text,
  p_target text, p_detail jsonb, p_ttl_hours int, p_idem text) returns jsonb
language plpgsql security definer set search_path = public as $$
declare r ops_approvals;
begin
  perform _ops_auth(p_source, p_token);
  if coalesce(p_idem,'') = '' then raise exception 'idempotency key required'; end if;
  insert into ops_approvals(business, action, target, detail, expires_at, requested_by, idempotency_key)
    values (p_business, p_action, p_target, p_detail, now() + make_interval(hours => greatest(1, least(coalesce(p_ttl_hours,24), 168))), p_source, p_idem)
    on conflict (idempotency_key) do nothing;
  select * into r from ops_approvals where idempotency_key = p_idem;
  if r.requested_by is distinct from p_source or r.action is distinct from p_action or r.target is distinct from p_target
     or r.business is distinct from p_business then
    raise exception 'idempotency key already used for a different request';
  end if;
  insert into ops_audit(actor, action, target, detail) values (p_source, 'request_approval', r.id::text, jsonb_build_object('action', p_action));
  return jsonb_build_object('id', r.id, 'status', r.status, 'expires_at', r.expires_at);
end $$;

-- 承認・却下（discord-bot だけ）。承認できる人だけ・期限内・pending の時だけ変わる。2回目は今の状態を返すだけ
create or replace function public.ops_decide(p_source text, p_token text, p_id bigint, p_decision text, p_actor text) returns jsonb
language plpgsql security definer set search_path = public as $$
declare r ops_approvals;
begin
  perform _ops_auth(p_source, p_token);
  if p_source <> 'discord-bot' then raise exception 'only discord-bot can decide'; end if;
  if p_decision not in ('approved','rejected') then raise exception 'bad decision'; end if;
  if not _ops_is_approver(p_actor) then
    insert into ops_audit(actor, action, target, detail) values (coalesce(p_actor,'?'), 'decide_denied', p_id::text, '{}');
    return jsonb_build_object('ok', false, 'why', 'not an approver');
  end if;
  select * into r from ops_approvals where id = p_id for update;
  if not found then return jsonb_build_object('ok', false, 'why', 'no such approval'); end if;
  if r.status = 'pending' and r.expires_at is not null and r.expires_at < now() then
    update ops_approvals set status = 'expired' where id = p_id returning * into r;
  end if;
  if r.status <> 'pending' then
    return jsonb_build_object('ok', r.status = p_decision, 'status', r.status, 'already', true);
  end if;
  update ops_approvals set status = p_decision, decided_at = now(), decided_by = p_actor where id = p_id returning * into r;
  insert into ops_audit(actor, action, target, detail) values (p_actor, 'decide', p_id::text, jsonb_build_object('decision', p_decision));
  return jsonb_build_object('ok', true, 'status', r.status);
end $$;

-- コマンド（START / STOP / RESUME / RETRY）を Discord から入れる。STOP と RESUME は stop_all をその場で変える
create or replace function public.ops_command(p_source text, p_token text, p_command text, p_target text, p_actor text, p_idem text)
returns jsonb language plpgsql security definer set search_path = public as $$
declare r ops_commands;
begin
  perform _ops_auth(p_source, p_token);
  if p_source <> 'discord-bot' then raise exception 'only discord-bot can command'; end if;
  if not _ops_is_approver(p_actor) then
    insert into ops_audit(actor, action, target, detail) values (coalesce(p_actor,'?'), 'command_denied', p_command, '{}');
    return jsonb_build_object('ok', false, 'why', 'not an approver');
  end if;
  if coalesce(p_idem,'') = '' then raise exception 'idempotency key required'; end if;
  insert into ops_commands(command, target, requested_by, idempotency_key, expires_at,
                           status, done_at)
    values (p_command, p_target, p_actor, p_idem, now() + interval '12 hours',
            case when p_command in ('STOP','RESUME') then 'done' else 'queued' end,
            case when p_command in ('STOP','RESUME') then now() end)
    on conflict (idempotency_key) do nothing returning * into r;
  if r.id is null then  -- 2回目（二重クリック）：新しいコマンドは作らない
    select * into r from ops_commands where idempotency_key = p_idem;
    if r.command <> p_command then raise exception 'idempotency key already used for a different command'; end if;
    if p_command = 'STOP' then  -- STOP は安全な方なので、何回押しても必ず止める（前に RESUME されていても）
      update ops_flags set value = 'on', updated_at = now(), updated_by = p_actor where key = 'stop_all';
      insert into ops_audit(actor, action, target, detail) values (p_actor, 'command', 'STOP', jsonb_build_object('id', r.id, 'repeat', true));
    end if;
    return jsonb_build_object('ok', true, 'id', r.id, 'status', r.status, 'already', true,
                              'stop_all', (select value from ops_flags where key = 'stop_all'));
  end if;
  if p_command = 'STOP' then
    update ops_flags set value = 'on', updated_at = now(), updated_by = p_actor where key = 'stop_all';
  elsif p_command = 'RESUME' then
    update ops_flags set value = 'off', updated_at = now(), updated_by = p_actor where key = 'stop_all';
  end if;
  insert into ops_audit(actor, action, target, detail) values (p_actor, 'command', p_command, jsonb_build_object('id', r.id, 'target', p_target));
  return jsonb_build_object('ok', true, 'id', r.id, 'status', r.status, 'stop_all', (select value from ops_flags where key = 'stop_all'));
end $$;

-- しくみが自分あての START / RETRY を受け取る（同時に2つが取っても1回だけ）
create or replace function public.ops_take_commands(p_source text, p_token text, p_target text) returns jsonb
language plpgsql security definer set search_path = public as $$
declare out jsonb;
begin
  perform _ops_auth(p_source, p_token);
  if p_target is distinct from p_source then raise exception 'a source can only take its own commands'; end if;
  update ops_commands set status = 'expired' where status = 'queued' and expires_at < now();
  with c as (
    select id from ops_commands where status = 'queued' and target = p_target order by id for update skip locked
  )
  update ops_commands o set status = 'taken', taken_by = p_source, taken_at = now() from c where o.id = c.id;
  select coalesce(jsonb_agg(jsonb_build_object('id', id, 'command', command, 'requested_by', requested_by) order by id), '[]')
    into out from ops_commands where status = 'taken' and taken_by = p_source and done_at is null and target = p_target;
  return out;
end $$;

create or replace function public.ops_finish_command(p_source text, p_token text, p_id bigint, p_ok boolean, p_result jsonb)
returns jsonb language plpgsql security definer set search_path = public as $$
declare n int;
begin
  perform _ops_auth(p_source, p_token);
  update ops_commands set status = case when p_ok then 'done' else 'failed' end, done_at = now(), result = p_result
    where id = p_id and taken_by = p_source and status = 'taken';
  get diagnostics n = row_count;
  insert into ops_audit(actor, action, target, detail) values (p_source, 'finish_command', p_id::text, jsonb_build_object('ok', p_ok, 'changed', n));
  return jsonb_build_object('ok', n = 1);
end $$;

-- 承認を「使う」：お願いした本人だけ・approved・期限内・まだ使っていない → done にして true（1回だけ）
create or replace function public.ops_consume_approval(p_source text, p_token text, p_id bigint) returns boolean
language plpgsql security definer set search_path = public as $$
declare n int;
begin
  perform _ops_auth(p_source, p_token);
  update ops_approvals set status = 'done' where id = p_id and requested_by = p_source and status = 'approved'
    and (expires_at is null or expires_at > now());
  get diagnostics n = row_count;
  insert into ops_audit(actor, action, target, detail) values (p_source, 'consume_approval', p_id::text, jsonb_build_object('ok', n = 1));
  return n = 1;
end $$;

-- 読みもの：承認待ち・最近の実行・コマンド（Discord のレポート用。中身にアドレスは入れない）
create or replace function public.ops_overview(p_source text, p_token text) returns jsonb
language plpgsql security definer set search_path = public as $$
begin
  perform _ops_auth(p_source, p_token);
  update ops_approvals set status = 'expired' where status = 'pending' and expires_at < now();
  return jsonb_build_object(
    'stop_all', (select value from ops_flags where key = 'stop_all'),
    'pending', coalesce((select jsonb_agg(jsonb_build_object('id', id, 'business', business, 'action', action, 'target', target, 'expires_at', expires_at) order by id)
                         from ops_approvals where status = 'pending'), '[]'),
    'runs', coalesce((select jsonb_agg(x order by x->>'started_at' desc) from (select jsonb_build_object('source', source, 'status', status, 'started_at', started_at, 'summary', summary) x
                      from ops_runs order by started_at desc limit 10) q), '[]'),
    'commands', coalesce((select jsonb_agg(jsonb_build_object('id', id, 'command', command, 'target', target, 'status', status) order by id desc)
                          from (select * from ops_commands order by id desc limit 10) q), '[]'));
end $$;

do $$ declare f text; begin
  foreach f in array array['ops_request_approval(text,text,text,text,text,jsonb,int,text)', 'ops_decide(text,text,bigint,text,text)',
    'ops_command(text,text,text,text,text,text)', 'ops_take_commands(text,text,text)', 'ops_finish_command(text,text,bigint,boolean,jsonb)',
    'ops_overview(text,text)', 'ops_consume_approval(text,text,bigint)'] loop
    execute format('revoke all on function public.%s from public', f);
    execute format('grant execute on function public.%s to anon, authenticated', f);
  end loop; end $$;
