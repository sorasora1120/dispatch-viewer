-- 本番（Supabase ggonrzyuntrzrjthufwa）の CRM 部分のバックアップ：v2 を入れる前（2026-12-14）
-- 取り方：execute_sql で pg_get_functiondef と information_schema を読んだだけ（読み取りのみ）
-- 戻し方：v2 で置き換えた関数は _ops_auth と crm_sync の2つだけ。下の2つをそのまま流せば元に戻る。
--         v2 で足した表・関数・トリガーを消すのは docs/project/sql/rollback-v2.sql（データが0件の時だけ）。
--
-- 入れる前の件数（確認済み）：crm_shops 0 / crm_touches 0 / ops_tokens 0 / ops_runs 0 / ops_approvals 0 / ops_flags 2
--   ops_flags: stop_all=off, register:video-agency=off
--   ai-company の表（触らない）：tasks 17 / approvals 0 / activity_logs 39
-- 本番とリポジトリの比較（空白をそろえた md5）：
--   _ops_auth・crm_check・crm_count・ops_log_run は crm_shared_v1.sql + crm_register_gate.sql + crm_check_v2.sql と同じ。
--   crm_sync はコメントの位置だけ違う（中身は同じ）。本番の文を下にそのまま残す。
-- 表：crm_shops / crm_touches / ops_tokens / ops_flags / ops_runs / ops_approvals（列は crm_shared_v1.sql のとおり）
-- 索引：crm_shops_pkey, crm_shops_email, crm_touches_pkey, crm_touches_source_source_ref_key, crm_touches_shop,
--       ops_tokens_pkey, ops_flags_pkey, ops_runs_pkey, ops_approvals_pkey, ops_approvals_idempotency_key_key
-- 権限：_ops_auth は postgres と service_role だけ。ほかの4つは anon・authenticated も実行できる。

CREATE OR REPLACE FUNCTION public._ops_auth(p_source text, p_token text)
 RETURNS void
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public', 'extensions'
AS $function$
declare h text := encode(extensions.digest(coalesce(p_token,''), 'sha256'), 'hex'); cur text; open_reg text;
begin
  if p_source not in ('video-agency','sales-agent','control-center') then raise exception 'unknown source'; end if;
  if length(coalesce(p_token,'')) < 20 then raise exception 'token too short'; end if;
  select token_hash into cur from ops_tokens where source = p_source;
  if cur is null then
    select value into open_reg from ops_flags where key = 'register:' || p_source;
    if coalesce(open_reg,'off') <> 'on' then raise exception 'source not open for registration'; end if;
    insert into ops_tokens(source, token_hash) values (p_source, h);
    update ops_flags set value = 'off', updated_at = now(), updated_by = 'registered' where key = 'register:' || p_source;
  elsif cur <> h then raise exception 'bad token'; end if;
end $function$;
revoke all on function public._ops_auth(text,text) from public, anon, authenticated;

CREATE OR REPLACE FUNCTION public.crm_sync(p_source text, p_token text, p_shops jsonb, p_touches jsonb)
 RETURNS jsonb
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public'
AS $function$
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
      -- 配信停止は一度 true になったら同期では戻さない
      do_not_contact = c.do_not_contact or excluded.do_not_contact,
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
end $function$;
revoke all on function public.crm_sync(text,text,jsonb,jsonb) from public;
grant execute on function public.crm_sync(text,text,jsonb,jsonb) to anon, authenticated;
