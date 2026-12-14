-- CRM v2 を取り消す（2026-12-14）。v2 で足したものだけを消して、置き換えた2つの関数を backup-20261214-before-v2.sql で元に戻す。
-- 使う前に：v2 の表にデータがあるなら、先に中身を書き出すこと。下の do ブロックは、どれかの表に行があると止まる。
-- 流し方：このファイル → backup-20261214-before-v2.sql の順。
do $$ begin
  if exists (select 1 from public.crm_shop_history) or exists (select 1 from public.crm_merge_candidates)
     or exists (select 1 from public.ops_audit) or exists (select 1 from public.ops_commands) then
    raise exception 'v2 tables are not empty: export them first';
  end if;
end $$;
drop trigger if exists crm_shop_history on public.crm_shops;
drop function if exists public.ops_request_approval(text,text,text,text,text,jsonb,int,text);
drop function if exists public.ops_decide(text,text,bigint,text,text);
drop function if exists public.ops_command(text,text,text,text,text,text);
drop function if exists public.ops_take_commands(text,text,text);
drop function if exists public.ops_finish_command(text,text,bigint,boolean,jsonb);
drop function if exists public.ops_consume_approval(text,text,bigint);
drop function if exists public.ops_overview(text,text);
drop function if exists public.crm_rollback_batch(text,text,text);
drop table if exists public.ops_commands;
drop table if exists public.ops_audit;
drop table if exists public.crm_merge_candidates;
drop table if exists public.crm_shop_history;
drop function if exists public._ops_is_approver(text);
drop function if exists public._ops_audit_append_only();
drop function if exists public._crm_shop_history();
drop index if exists public.crm_shops_norm_name;
drop index if exists public.crm_shops_phone_digits;
drop function if exists public._crm_candidates(text);
drop function if exists public._crm_norm(text);
alter table public.crm_shops drop column if exists batch;
alter table public.crm_touches drop column if exists batch;
delete from public.ops_flags where key in ('approvers','allow_rollback');
