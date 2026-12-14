-- crm_check v2（2026-12-14、Supabase に適用済み）：ID が違ってもアドレスが同じお店を blocked_emails で返す
create or replace function public.crm_check(p_source text, p_token text, p_business text, p_ids text[], p_emails text[], p_days int default 30)
returns jsonb language plpgsql security definer set search_path = public as $$
declare stop text; blocked jsonb; blocked_emails jsonb;
begin
  perform _ops_auth(p_source, p_token);
  if coalesce(array_length(p_ids,1),0) > 2000 or coalesce(array_length(p_emails,1),0) > 2000 then raise exception 'too many'; end if;
  select value into stop from ops_flags where key = 'stop_all';
  with hit as (
    select s.business_id, lower(s.email) as em,
      case when s.do_not_contact then '配信停止（' || coalesce(s.dnc_reason,'') || '）'
           else '別の事業がこの' || p_days || '日に連絡した' end as why
    from crm_shops s
    where (s.business_id = any(coalesce(p_ids,'{}')) or lower(s.email) = any(select lower(x) from unnest(coalesce(p_emails,'{}')) x))
      and (s.do_not_contact or exists (select 1 from crm_touches t where t.business_id = s.business_id
            and t.business <> p_business and t.direction = 'out' and t.at > now() - make_interval(days => p_days)))
  )
  select coalesce((select jsonb_object_agg(business_id, why) from hit where business_id = any(coalesce(p_ids,'{}'))), '{}'),
         coalesce((select jsonb_object_agg(em, why) from (select distinct on (em) em, why from hit
                   where em = any(select lower(x) from unnest(coalesce(p_emails,'{}')) x) order by em, (why like '配信停止%') desc) q), '{}')
    into blocked, blocked_emails;
  return jsonb_build_object('stop_all', coalesce(stop,'off'), 'blocked', blocked, 'blocked_emails', blocked_emails);
end $$;
revoke all on function public.crm_check(text,text,text,text[],text[],int) from public;
grant execute on function public.crm_check(text,text,text,text[],text[],int) to anon, authenticated;
