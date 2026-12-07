# Settings

Stories: SH-01, SH-02, SH-03

## Goal

Every value a laboratory may change is a system parameter with a default, declared once by the module that needs it, shown in that module's block of the settings screen and changed only by administrators. Secrets never enter the database, except the key of an outside service that an administrator enters in Settings because the module ships on the Odoo marketplace, which has no server environment of its own: today only the Anthropic API key of Onboarding. A module can be installed and uninstalled without touching the data of the modules it depends on.

## Design

### Declaring a parameter

A parameter is a field on `res.config.settings`, declared by the module that reads it. `config_parameter` is the key `sol_<module>.<name>` in Odoo's system parameter table. `default` is the value a fresh installation uses, and the value an installation falls back to when the parameter is missing. `help` is the explanation shown on the settings screen.

The Laboratory block holds the safety margin, the urgency threshold, the collection travel buffer (60 minutes), the days after which an issued report waiting for delivery is [flagged late](../functional/ecommerce_module/features/sales.md#8-report-delivery-us-s28), 3 by default, three separate machine warning windows (7 days before calibration, 7 days before maintenance and 7 days after repair), the [audit](audit-trail.md) retention period, the [lock](document-locking.md) timeout, the retention periods of the [cleanup job](scheduled-jobs.md#cleanup), [digital signing](digital-signing.md) with the days before the certificate expires when administrators are alerted, how long a [signing confirmation](signatures.md#signing-confirmation) lasts, 10 minutes by default, from 1 to 60 minutes, the days before a quality registration expires when administrators are warned, 30 by default, the retention period of archived [laboratory folders](laboratory-files.md#administering-a-folder), how long a [laboratory file lock](laboratory-files.md#file-locks) lasts, the idle period of [online editing sessions](laboratory-files.md#opening-and-joining), how long the address of a [laboratory file's content](laboratory-files.md#stored-content) lasts, 15 minutes by default, from 1 minute to 7 days, how long an unfinished upload of a laboratory file lasts, 24 hours by default, from 1 hour to less than 7 days, and how many times and how far apart a [mandatory email](../functional/shared.md#sh-11-schedules-and-reminders) that failed temporarily is sent again, 3 times 1 hour apart by default. It opens Code formats, the `medilab.*` sequences, and the signing certificates. Each later module adds its own `<app>` block, shown only while that module is installed. The Assistant block holds the [assistant](assistant.md#settings)'s model, how long its conversations are kept, each person's daily limit and the laboratory's, and how much of the application guide a conversation is given. The E-commerce block holds the payment deadline and the [priority order settings](../functional/ecommerce_module/features/admin.md#4-priority-orders-us-ad39): whether priority orders are offered, the shortest priority turnaround and the priority surcharge, and whether confirming an order that is [no longer feasible](../functional/ecommerce_module/features/admin.md#5-order-feasibility-us-ad40) warns, the default, or refuses.

### Reading a parameter

Features read a parameter through the settings model, never through `ir.config_parameter` directly:

```python
days = self.env[MODEL_RES_CONFIG_SETTINGS]._get_parameter("safety_margin_days")
```

`_get_parameter` returns the stored value converted to the field's type, or the field's default when the parameter is missing or empty. It reads with full rights, because only administrators may read system parameters while features read them for everyone, including jobs and public pages.

### Who changes settings

Settings sits under the Configuration menu of the Laboratory app, as settings do in Odoo's own apps, and opens the settings screen on the Laboratory block; Odoo's Settings app shows the same blocks. The menu is limited to Odoo's settings group. The administrator role implies that group. A setting that changes the behaviour of existing documents applies to documents created from then on; the safety margin is an example, because a sample test keeps the due date it already stored.

### Installation and removal

Laboratory installs alone. E-commerce and Inventory each depend on Laboratory and on the Odoo Community apps named in the module boundaries, and on no other MediLab module. Uninstalling E-commerce or Inventory deletes the permissions that module shipped, including the group and access each permission generated, and leaves Laboratory's records, people and logins in place. Uninstalling E-commerce warns first, and test requests keep the number of their order as text: Odoo's uninstall dialog shows the warning when it removes E-commerce and keeps Laboratory, and E-commerce's uninstall hook copies each order's number into the Order Number of its test request, a Laboratory field shown once it is filled, before Odoo drops the link. A stored column on a Laboratory table may only come from Laboratory.

## Related documents

- [Shared technical features](../functional/shared.md): SH-01, SH-02, SH-03
- [Setting up](../workflows/setting-up.md)
- [Module boundaries](../business/module-boundaries.md)
- [Permissions](permissions.md)
