#!/bin/sh
# ローカルの Postgres（ポート 55432）にテスト用の DB を作り直して、CRM の SQL を順に入れる
set -e
H=${PGHOST:-/var/tmp/crmpg}; P=${PGPORT:-55432}; D=$(dirname "$0")
psql -q -h $H -p $P -U postgres -d postgres -c "drop database if exists ${PGDATABASE:-crmtest}" -c "create database ${PGDATABASE:-crmtest}"
for f in test/supabase_stub.sql crm_shared_v1.sql crm_register_gate.sql crm_check_v2.sql ${EXTRA_SQL}; do
  psql -q -v ON_ERROR_STOP=1 -h $H -p $P -U postgres -d ${PGDATABASE:-crmtest} -f "$D/../$f" >/dev/null
done
echo loaded
