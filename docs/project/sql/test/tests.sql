-- ローカルの Postgres で CRM の SQL を確かめる（run_tests.sh から。本番では動かさない）
\set ON_ERROR_STOP 1
create or replace function pg_temp.ok(c boolean, name text) returns void language plpgsql as $$
begin if c is not true then raise exception 'FAIL: %', name; end if; raise notice 'ok  %', name; end $$;
create or replace function pg_temp.fails(q text, name text) returns void language plpgsql as $$
begin begin execute q; exception when others then raise notice 'ok  % (%)', name, sqlerrm; return; end;
  raise exception 'FAIL (no error): %', name; end $$;

-- 登録の受け付け
update ops_flags set value='on' where key='register:video-agency';
insert into ops_flags(key,value) values ('register:sales-agent','on'),('register:discord-bot','on') on conflict (key) do update set value='on';
select pg_temp.fails($$select crm_count('control-center', repeat('c',24))$$, '受け付けていないしくみは登録できない');
select pg_temp.fails($$select crm_count('video-agency', 'short')$$, '短いトークンは通らない');
select pg_temp.fails($$select crm_count('nobody', repeat('x',24))$$, '知らないしくみは通らない');
select crm_count('video-agency', repeat('v',24));
select pg_temp.ok((select value from ops_flags where key='register:video-agency')='off', '登録したら受け付けは閉じる');
select pg_temp.fails($$select crm_count('video-agency', repeat('w',24))$$, '違うトークンは通らない');
select crm_count('sales-agent', repeat('s',24)); select crm_count('discord-bot', repeat('d',24));

-- 1. 同じお店の二重登録
select crm_sync('video-agency', repeat('v',24), '[{"business_id":"jp:a","name":"カフェA","region":"JP","email":"A@shop.example","address":"渋谷1-1","batch":"b1"}]', '[]');
select crm_sync('video-agency', repeat('v',24), '[{"business_id":"jp:a","name":"カフェA","region":"JP","phone":"03-1111-2222"}]', '[]');
select pg_temp.ok((select count(*) from crm_shops where business_id='jp:a')=1, '同じ business_id は1行');
select pg_temp.ok((select email from crm_shops where business_id='jp:a')='A@shop.example', '空で来た項目は前の値を消さない');
select pg_temp.ok((select phone from crm_shops where business_id='jp:a')='03-1111-2222', '新しい項目は足される');
-- 連絡の二重登録
select crm_sync('video-agency', repeat('v',24), '[]', '[{"business_id":"jp:a","business":"video","channel":"email","direction":"out","kind":"first","at":"2026-12-10T00:00:00Z","source_ref":"send:1","batch":"b1"}]');
select crm_sync('video-agency', repeat('v',24), '[]', '[{"business_id":"jp:a","business":"video","channel":"email","direction":"out","kind":"first","at":"2026-12-10T00:00:00Z","source_ref":"send:1","result":"accepted"}]');
select pg_temp.ok((select count(*) from crm_touches)=1, '同じ source_ref の連絡は1行');
select pg_temp.ok((select result from crm_touches)='accepted', '結果はあとから足せる');
select pg_temp.fails($$select crm_sync('video-agency', repeat('v',24), '[]', '[{"business_id":"jp:none","business":"video","channel":"email","direction":"out","at":"2026-12-10T00:00:00Z","source_ref":"send:9"}]')$$, 'お店のない連絡は入らない（全部取り消し）');
select pg_temp.fails($$select crm_sync('video-agency', repeat('v',24), '[{"business_id":"","name":"x"}]', '[]')$$, 'ID のないお店は入らない');

-- 2. 同じアドレスの照合（ID が違う）
select crm_sync('sales-agent', repeat('s',24), '[{"business_id":"ca:x","name":"Other","region":"CA","email":"a@SHOP.example","do_not_contact":true,"dnc_reason":"不要"}]', '[]');
select pg_temp.ok((crm_check('video-agency', repeat('v',24), 'video', array['jp:zzz'], array['a@shop.example'], 30)->'blocked_emails') ? 'a@shop.example', 'ID が違ってもアドレスで止まる');
select pg_temp.ok(exists(select 1 from crm_merge_candidates where reason='same_email' and a='ca:x' and b='jp:a'), '同じアドレスは「同じお店かも」の候補（まとめない）');
select pg_temp.ok((select count(*) from crm_shops where business_id in ('jp:a','ca:x'))=2, '候補にしてもお店は2行のまま');

-- 3/4. 名前の候補・支店はまとめない
select crm_sync('video-agency', repeat('v',24), '[{"business_id":"jp:b1","name":"スターカフェ 渋谷店","region":"JP","address":"渋谷2-2"},{"business_id":"jp:b2","name":"スターカフェ　渋谷店","region":"JP","address":"新宿3-3"},{"business_id":"jp:b3","name":"スターカフェ渋谷店","region":"JP"}]', '[]');
select pg_temp.ok((select count(*) from crm_shops where business_id like 'jp:b%')=3, '同じ名前の別のお店は3行のまま');
select pg_temp.ok(not exists(select 1 from crm_merge_candidates where a='jp:b1' and b='jp:b2'), '住所が違う同じ名前（支店）は候補にもしない');
select pg_temp.ok(exists(select 1 from crm_merge_candidates where a='jp:b1' and b='jp:b3' and reason='same_name'), '住所がない方とは候補にする');
select pg_temp.ok(not exists(select 1 from crm_merge_candidates where reason='same_name' and (a like 'ca:%' or b like 'ca:%') and (a like 'jp:b%' or b like 'jp:b%')), '地域が違えば候補にしない');

-- 5. 配信停止は戻らない・優先
select crm_sync('video-agency', repeat('v',24), '[{"business_id":"jp:a","name":"カフェA","do_not_contact":true,"dnc_reason":"返信で不要"}]', '[]');
select crm_sync('video-agency', repeat('v',24), '[{"business_id":"jp:a","name":"カフェA","do_not_contact":false,"dnc_reason":"x"}]', '[]');
select crm_sync('sales-agent', repeat('s',24), '[{"business_id":"jp:a","name":"カフェA","do_not_contact":false}]', '[]');
select pg_temp.ok((select do_not_contact from crm_shops where business_id='jp:a'), '配信停止は同期で戻らない（どのしくみからでも）');
select pg_temp.ok((select dnc_reason from crm_shops where business_id='jp:a')='返信で不要', '配信停止の理由も上書きされない');
select pg_temp.ok((crm_check('sales-agent', repeat('s',24), 'web', array['jp:a'], '{}', 30)->'blocked'->>'jp:a') like '配信停止%', '配信停止は別の事業でも止まる（同じ事業でも）');

-- 6. 事業ごとの履歴：Web が連絡 → 動画は30日止まる、Web 自身は止まらない
select crm_sync('sales-agent', repeat('s',24), '[{"business_id":"ca:w","name":"Web Shop","region":"CA"}]', format('[{"business_id":"ca:w","business":"web","channel":"facebook","direction":"out","at":"%s","source_ref":"int:1"}]', now())::jsonb);
select pg_temp.ok((crm_check('video-agency', repeat('v',24), 'video', array['ca:w'], '{}', 30)->'blocked') ? 'ca:w', '別の事業が30日内に連絡 → 止まる');
select pg_temp.ok(not ((crm_check('sales-agent', repeat('s',24), 'web', array['ca:w'], '{}', 30)->'blocked') ? 'ca:w'), '同じ事業は止めない（その事業の決まりで）');
select pg_temp.ok(not ((crm_check('video-agency', repeat('v',24), 'video', array['ca:w'], '{}', 0)->'blocked') ? 'ca:w'), '期間の外なら止めない');

-- 7. 変更の履歴
select pg_temp.ok((select count(*) from crm_shop_history where business_id='jp:a' and op='insert')=1, '作った時の履歴');
select pg_temp.ok(exists(select 1 from crm_shop_history where business_id='jp:a' and changed ? 'do_not_contact' and source='video-agency'), '配信停止にした履歴（どのしくみか）');
select pg_temp.ok(not exists(select 1 from crm_shop_history h where business_id='jp:a' and op='update' and changed = '{}'::jsonb), '変わっていない時は履歴を作らない');

-- 8. 権限：anon は表を読めない・関数の中の助け関数は呼べない
set role anon;
select pg_temp.fails($$select * from crm_shops$$, 'anon は crm_shops を読めない');
select pg_temp.fails($$select _ops_auth('video-agency', repeat('v',24))$$, 'anon は _ops_auth を呼べない');
select pg_temp.ok((crm_count('video-agency', repeat('v',24))->>'shops')::int >= 1, 'anon でもトークンがあれば関数は使える');
reset role;

-- 9. 冪等：同じ呼び出しを2回 → 件数が同じ
do $$ declare a int; b int; begin
  a := (select count(*) from crm_shops) + (select count(*) from crm_touches) + (select count(*) from crm_merge_candidates);
  perform crm_sync('video-agency', repeat('v',24), '[{"business_id":"jp:b1","name":"スターカフェ 渋谷店","region":"JP","address":"渋谷2-2"}]', '[{"business_id":"jp:a","business":"video","channel":"email","direction":"out","kind":"first","at":"2026-12-10T00:00:00Z","source_ref":"send:1"}]');
  b := (select count(*) from crm_shops) + (select count(*) from crm_touches) + (select count(*) from crm_merge_candidates);
  perform pg_temp.ok(a = b, '同じ同期を2回しても増えない');
end $$;

-- 11. 移行の取り消し
select crm_sync('sales-agent', repeat('s',24), '[{"business_id":"ca:m1","name":"M1","region":"CA","batch":"mig1"},{"business_id":"ca:m2","name":"M2","region":"CA","batch":"mig1","do_not_contact":true},{"business_id":"ca:m3","name":"M3","region":"CA","batch":"mig1"}]',
  '[{"business_id":"ca:m1","business":"web","channel":"facebook","direction":"out","at":"2026-12-01T00:00:00Z","source_ref":"int:m1","batch":"mig1"}]');
select crm_sync('video-agency', repeat('v',24), '[]', '[{"business_id":"ca:m3","business":"video","channel":"email","direction":"out","at":"2026-12-01T00:00:00Z","source_ref":"send:m3"}]');
select pg_temp.fails($$select crm_rollback_batch('sales-agent', repeat('s',24), 'mig1')$$, 'allow_rollback が off なら取り消せない');
update ops_flags set value='on' where key='allow_rollback';
select pg_temp.ok((crm_rollback_batch('sales-agent', repeat('s',24), 'mig1')->>'shops_deleted')::int = 1, '取り消しで消えるのは m1 だけ（m2 は配信停止・m3 はほかのしくみの連絡あり）');
select pg_temp.ok(exists(select 1 from crm_shops where business_id='ca:m2') and exists(select 1 from crm_shops where business_id='ca:m3') and not exists(select 1 from crm_shops where business_id='ca:m1'), '配信停止とほかの記録は残る');
select pg_temp.ok((select value from ops_flags where key='allow_rollback')='off', '取り消したら allow_rollback は自動で off');
select pg_temp.ok(exists(select 1 from crm_touches where source_ref='send:m3'), 'ほかのしくみの連絡は消さない');

-- 4. Discord：承認・二重押し・承認できない人・期限・STOP/RESUME・RETRY を1回だけ受け取る
update ops_flags set value='111,222' where key='approvers';
select ops_request_approval('video-agency', repeat('v',24), 'video', 'resume_sending', 'video-agency', '{"why":"v3 の文を確認した"}', 24, 'req-1');
select pg_temp.ok((ops_request_approval('video-agency', repeat('v',24), 'video', 'resume_sending', 'video-agency', '{}', 24, 'req-1')->>'id')::int = (select id from ops_approvals where idempotency_key='req-1'), '同じお願いは1件');
select pg_temp.fails($$select ops_decide('video-agency', repeat('v',24), 1, 'approved', '111')$$, 'しくみ自身は承認できない（discord-bot だけ）');
select pg_temp.ok(not (ops_decide('discord-bot', repeat('d',24), (select id from ops_approvals where idempotency_key='req-1'), 'approved', '999')->>'ok')::boolean, '承認できない人は承認できない');
select pg_temp.ok((select status from ops_approvals where idempotency_key='req-1')='pending', '→ pending のまま');
select pg_temp.ok((ops_decide('discord-bot', repeat('d',24), (select id from ops_approvals where idempotency_key='req-1'), 'approved', '111')->>'status')='approved', '承認できる人が承認');
select pg_temp.ok((ops_decide('discord-bot', repeat('d',24), (select id from ops_approvals where idempotency_key='req-1'), 'rejected', '222')->>'already')::boolean, '2回目（別のボタン）は何も変えない');
select pg_temp.ok((select status from ops_approvals where idempotency_key='req-1')='approved', '→ approved のまま');
select ops_request_approval('video-agency', repeat('v',24), 'video', 'x', 't', '{}', 1, 'req-old');
update ops_approvals set expires_at = now() - interval '1 minute' where idempotency_key='req-old';
select pg_temp.ok((ops_decide('discord-bot', repeat('d',24), (select id from ops_approvals where idempotency_key='req-old'), 'approved', '111')->>'status')='expired', '期限切れは承認できない');
select pg_temp.ok((ops_command('discord-bot', repeat('d',24), 'STOP', null, '111', 'cmd-stop-1')->>'ok')::boolean, 'STOP');
select pg_temp.ok((select value from ops_flags where key='stop_all')='on', 'STOP → stop_all on');
select pg_temp.ok((crm_check('video-agency', repeat('v',24), 'video', '{}', '{}', 30)->>'stop_all')='on', 'STOP はしくみの確認に出る');
select pg_temp.ok((ops_command('discord-bot', repeat('d',24), 'STOP', null, '111', 'cmd-stop-1')->>'already')::boolean, 'STOP の二重押しは1回');
select pg_temp.ok(not (ops_command('discord-bot', repeat('d',24), 'RESUME', null, '999', 'cmd-x')->>'ok')::boolean, '承認できない人は RESUME できない');
select pg_temp.ok((select value from ops_flags where key='stop_all')='on', '→ 止まったまま');
select ops_command('discord-bot', repeat('d',24), 'RESUME', null, '222', 'cmd-res-1');
select pg_temp.ok((select value from ops_flags where key='stop_all')='off', 'RESUME → off');
select ops_command('discord-bot', repeat('d',24), 'RETRY', 'video-agency', '111', 'cmd-retry-1');
select ops_command('discord-bot', repeat('d',24), 'RETRY', 'video-agency', '111', 'cmd-retry-1');
select pg_temp.ok(jsonb_array_length(ops_take_commands('video-agency', repeat('v',24), 'video-agency')) = 1, 'RETRY は二重に押しても1つ');
select pg_temp.fails($$select ops_take_commands('sales-agent', repeat('s',24), 'video-agency')$$, 'ほかのしくみのコマンドは取れない');
select pg_temp.ok((ops_finish_command('video-agency', repeat('v',24), (select id from ops_commands where idempotency_key='cmd-retry-1'), true, '{"sent":0}')->>'ok')::boolean, 'RETRY の完了');
select pg_temp.ok(not (ops_finish_command('video-agency', repeat('v',24), (select id from ops_commands where idempotency_key='cmd-retry-1'), true, '{}')->>'ok')::boolean, '完了の二重は変えない');
select pg_temp.ok(jsonb_array_length(ops_take_commands('video-agency', repeat('v',24), 'video-agency')) = 0, '終わったコマンドはもう来ない');
select pg_temp.fails($$update ops_audit set actor='x'$$, '操作の記録は書き換えられない');
select pg_temp.fails($$delete from ops_audit$$, '操作の記録は消せない');
select pg_temp.ok((select count(*) from ops_audit where action in ('decide','command','decide_denied','command_denied'))>=5, '操作の記録が残る');
select pg_temp.ok(jsonb_array_length(ops_overview('discord-bot', repeat('d',24))->'pending') = 0, 'overview：承認待ち（期限切れは出ない）');
-- セキュリティ確認のあとで足したもの
select ops_command('discord-bot', repeat('d',24), 'STOP', null, '111', 'cmd-stop-A');
select ops_command('discord-bot', repeat('d',24), 'RESUME', null, '111', 'cmd-res-A');
select pg_temp.ok((ops_command('discord-bot', repeat('d',24), 'STOP', null, '111', 'cmd-stop-A')->>'stop_all')='on', '古い STOP をもう一度押しても必ず止まる');
select ops_command('discord-bot', repeat('d',24), 'RESUME', null, '111', 'cmd-res-B');
select pg_temp.fails($$select ops_command('discord-bot', repeat('d',24), 'RESUME', null, '111', 'cmd-stop-A')$$, '同じキーで別のコマンドは通らない');
select ops_command('discord-bot', repeat('d',24), 'RETRY', 'video-agency', '111', 'cmd-retry-2');
select pg_temp.fails($$select ops_take_commands('sales-agent', repeat('s',24), 'video-agency')$$, 'ほかのしくみのコマンドは取れない');
select pg_temp.fails($$select ops_request_approval('sales-agent', repeat('s',24), 'video', 'delete_all', 'x', '{}', 24, 'req-1')$$, '別のお願いで同じキーは使えない');
select pg_temp.ok(ops_consume_approval('video-agency', repeat('v',24), (select id from ops_approvals where idempotency_key='req-1')), '承認を使う（1回目）');
select pg_temp.ok(not ops_consume_approval('video-agency', repeat('v',24), (select id from ops_approvals where idempotency_key='req-1')), '2回目は使えない');
select ops_request_approval('video-agency', repeat('v',24), 'video', 'y', 't', '{}', 24, 'req-2');
select ops_decide('discord-bot', repeat('d',24), (select id from ops_approvals where idempotency_key='req-2'), 'approved', '111');
select pg_temp.ok(not ops_consume_approval('sales-agent', repeat('s',24), (select id from ops_approvals where idempotency_key='req-2')), 'ほかのしくみの承認は使えない');
update ops_approvals set expires_at = now() - interval '1 minute' where idempotency_key='req-2';
select pg_temp.ok(not ops_consume_approval('video-agency', repeat('v',24), (select id from ops_approvals where idempotency_key='req-2')), '期限切れの承認は使えない');
set role anon;
select pg_temp.fails($$select _crm_norm('x')$$, 'anon は _crm_norm を呼べない');
select pg_temp.fails($$truncate ops_audit$$, 'anon は ops_audit を消せない');
reset role;
-- 取り消し：ほかのしくみが書き足したお店は残す
select crm_sync('sales-agent', repeat('s',24), '[{"business_id":"ca:r1","name":"R1","region":"CA","batch":"mig2"},{"business_id":"ca:r2","name":"R2","region":"CA","batch":"mig2"}]', '[]');
select crm_sync('video-agency', repeat('v',24), '[{"business_id":"ca:r2","name":"R2","video_fit":80}]', '[]');
update ops_flags set value='on' where key='allow_rollback';
select pg_temp.ok((crm_rollback_batch('sales-agent', repeat('s',24), 'mig2')->>'shops_deleted')::int = 1, '取り消しはほかのしくみが書き足したお店を残す');
select pg_temp.ok(exists(select 1 from crm_shops where business_id='ca:r2' and video_fit=80), '→ r2 と書き足しは残る');
-- 正しさの確認のあとで足したもの
select crm_sync('video-agency', repeat('v',24), '[{"business_id":"jp:e1","name":"E1","region":"JP","email":""},{"business_id":"jp:e2","name":"E2","region":"JP","email":"  "},{"business_id":"jp:e3","name":"E3","region":"JP","phone":"03"}, {"business_id":"jp:e4","name":"E4","region":"JP","phone":"03"}]', '[]');
select pg_temp.ok(not exists(select 1 from crm_merge_candidates where a like 'jp:e%' or b like 'jp:e%'), '空のアドレス・短い電話どうしは候補にしない');
select pg_temp.ok((select email from crm_shops where business_id='jp:e1') is null, '空のアドレスは空（null）で入る');
select crm_sync('video-agency', repeat('v',24), '[{"business_id":"jp:n1","name":"チェーン","region":"JP"},{"business_id":"jp:n2","name":"チェーン","region":"JP"}]', '[]');
select pg_temp.ok(exists(select 1 from crm_merge_candidates where a='jp:n1' and b='jp:n2'), '同じ名前で両方住所がない → 候補にする（人が見る。まとめない）');
select pg_temp.ok((select count(*) from crm_shops where business_id in ('jp:n1','jp:n2'))=2, '→ 2行のまま');
update ops_flags set value='on' where key='allow_rollback';
select crm_sync('sales-agent', repeat('s',24), '[{"business_id":"ca:d1","name":"D1","region":"CA","batch":"mig3"}]', '[]');
select crm_rollback_batch('sales-agent', repeat('s',24), 'mig3');
select pg_temp.ok(exists(select 1 from crm_shop_history where business_id='ca:d1' and op='delete' and source='sales-agent'), '消したお店も履歴に残る');
-- 速さ：2,600店を 500件ずつ入れて、同じものをもう一度（2回目は候補さがしをしない）
do $$ declare t0 timestamptz; t1 interval; t2 interval; j jsonb; i int; begin
  for i in 0..5 loop
    select jsonb_agg(jsonb_build_object('business_id','jp:p'||g,'name','店'||g,'region','JP','email','p'||g||'@x.example','phone','0312'||lpad(g::text,6,'0'),'address','渋谷'||g)) into j
      from generate_series(i*500, i*500+499) g;
    t0 := clock_timestamp(); perform crm_sync('video-agency', repeat('v',24), j, '[]'); t1 := clock_timestamp()-t0;
  end loop;
  t0 := clock_timestamp(); perform crm_sync('video-agency', repeat('v',24), j, '[]'); t2 := clock_timestamp()-t0;
  raise notice 'timing: last new batch %, same batch again %', t1, t2;
  perform pg_temp.ok(t1 < interval '2 seconds' and t2 < interval '2 seconds', '500件の同期が2秒以内（3,000店入っている時）');
end $$;
select 'ALL SQL TESTS PASSED' as result;
