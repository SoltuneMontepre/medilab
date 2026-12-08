# Installs the modules in a throwaway database for assistant:check:install, inside the Odoo container, without
# running their tests. Needs MODULES, TEST_DB and TEST_RUN_DIR.
set -e
. "$(dirname "$0")/test_core_common.sh"

runuser -u odoo -- mkdir -p "$TEST_RUN_DIR"
cd /mnt/extra-addons
prepare_vietnamese_accounting
runuser -u odoo -- python3 -m odoo \
  --db_host "$HOST" --db_user "$USER" --db_password "$PASSWORD" --data-dir "$TEST_RUN_DIR/data" \
  --stop-after-init --log-level=warn -d "$TEST_DB" -i "$MODULES"
