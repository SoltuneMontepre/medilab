from datetime import datetime
from zoneinfo import ZoneInfo


def migrate(cr, _version):
    """Give each package the first regulation in force, on the company's day, that limits every one of its parameters
    on a sample type the laboratory has a way of testing each of them on, before the regulation becomes required."""
    cr.execute("ALTER TABLE medilab_service_package ADD COLUMN IF NOT EXISTS regulation_id integer")
    cr.execute(
        "SELECT partner.tz FROM res_company company JOIN res_partner partner ON partner.id = company.partner_id "
        "ORDER BY company.id LIMIT 1"
    )
    row = cr.fetchone()
    today = datetime.now(ZoneInfo((row and row[0]) or "UTC")).date()
    cr.execute(
        """
        UPDATE medilab_service_package package
           SET regulation_id = (
               SELECT regulation.id
                 FROM medilab_regulation regulation
                WHERE regulation.active
                  AND (regulation.valid_from IS NULL OR regulation.valid_from <= %(today)s)
                  AND (regulation.valid_until IS NULL OR regulation.valid_until >= %(today)s)
                  AND EXISTS (
                      SELECT 1
                        FROM medilab_sample_type sample_type
                       WHERE NOT EXISTS (
                             SELECT 1
                               FROM medilab_service_package_line line
                              WHERE line.package_id = package.id
                                AND (NOT EXISTS (
                                    SELECT 1
                                      FROM medilab_regulation_limit regulation_limit
                                     WHERE regulation_limit.regulation_id = regulation.id
                                       AND regulation_limit.parameter_id = line.parameter_id
                                       AND regulation_limit.sample_type_id = sample_type.id
                                )
                                 OR NOT EXISTS (
                                    SELECT 1
                                      FROM medilab_parameter_method_sample_type applicability
                                      JOIN medilab_parameter_method way ON way.id = applicability.parameter_method_id
                                     WHERE way.active
                                       AND applicability.parameter_id = line.parameter_id
                                       AND applicability.sample_type_id = sample_type.id
                                ))
                       )
                  )
                ORDER BY regulation.code
                LIMIT 1
           )
         WHERE package.regulation_id IS NULL
        """,
        {"today": today},
    )
