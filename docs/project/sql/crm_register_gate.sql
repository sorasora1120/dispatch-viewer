-- 最初の1回の登録は「受け付け中」のしくみだけ（2026-12-14、Supabase に適用済み）
insert into public.ops_flags(key, value, updated_by) values ('register:video-agency', 'on', 'init') on conflict (key) do nothing;
create or replace function public._ops_auth(p_source text, p_token text) returns void
language plpgsql security definer set search_path = public, extensions as $$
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
end $$;
revoke all on function public._ops_auth(text,text) from public, anon, authenticated;
