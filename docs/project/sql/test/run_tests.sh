#!/bin/sh
# ローカルの Postgres に CRM の SQL（今の本番と同じもの＋crm_v2_additive.sql）を入れて tests.sql を流す
set -e
D=$(dirname "$0")
EXTRA_SQL=crm_v2_additive.sql sh "$D/load.sh" >/dev/null 2>&1
psql -q -v ON_ERROR_STOP=1 -h ${PGHOST:-/var/tmp/crmpg} -p ${PGPORT:-55432} -U postgres -d ${PGDATABASE:-crmtest} -f "$D/tests.sql" 2>&1 | grep -E "ok  |FAIL|ERROR|PASSED"
