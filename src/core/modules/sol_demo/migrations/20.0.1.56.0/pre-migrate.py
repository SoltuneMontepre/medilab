from odoo.tools import SQL

# The customer's names of the demo samples from data files, by XML id, before and after they named branded products.
XML_SAMPLES = {
    "demo_sample_cabbage_draft": ("Bắp cải Đà Lạt lô 12", "Bắp cải VinEco 1 kg, lô 1201"),
    "demo_sample_bottled_water_paid": ("Nước uống đóng chai An Phú 500 mL", "Nước khoáng La Vie 500 mL, lô 2411"),
    "demo_sample_cabbage_received": ("Bắp cải Đà Lạt lô 15", "Bắp cải VinEco 1 kg, lô 1502"),
    "demo_sample_bottled_water_testing": (
        "Nước uống đóng chai An Phú 1,5 L",
        "Nước tinh khiết Aquafina 1,5 L, lô 2412",
    ),
    "demo_sample_cabbage_completed": ("Bắp cải Đà Lạt lô 09", "Bắp cải VinEco 1 kg, lô 0903"),
    "demo_sample_bottled_water_reported": (
        "Nước uống đóng chai An Phú 350 mL",
        "Nước khoáng Vĩnh Hảo 350 mL, lô 2408",
    ),
    "demo_sample_order_package": ("Nước uống đóng chai An Phú 1 L", "Nước tinh khiết Dasani 1 L, lô 2410"),
    "demo_sample_order_cabbage": ("Bắp cải Đà Lạt lô 21", "Bắp cải VinEco 500 g, lô 2104"),
    "demo_sample_reception_good": ("Nước uống đóng chai An Phú 2 L", "Nước tinh khiết Satori 1,5 L, lô 2413"),
    "demo_sample_reception_damaged": ("Nước khoáng Phan Thiết chai nứt", "Nước khoáng Vĩnh Hảo 500 mL, lô 2405"),
    "demo_sample_reception_insufficient": ("Bắp cải Đà Lạt thiếu khối lượng", "Bắp cải VinEco 500 g, lô 1106"),
    "demo_sample_retained_soon": (
        "Nước uống đóng chai An Phú sắp hết hạn lưu",
        "Nước khoáng La Vie 350 mL, lô 2402",
    ),
    "demo_sample_retained_over": (
        "Nước uống đóng chai An Phú quá hạn lưu",
        "Nước khoáng La Vie 1,5 L, lô 2309",
    ),
    "demo_sample_returned": (
        "Nước uống đóng chai An Phú khách nhận lại",
        "Nước tinh khiết Aquafina 500 mL, lô 2403",
    ),
    "demo_sample_disposed": ("Nước uống đóng chai An Phú đã hủy", "Nước tinh khiết Dasani 500 mL, lô 2310"),
    "demo_sample_lead_done": ("Nước khoáng Suối Mát 500 mL", "Nước khoáng Thạch Bích 500 mL, lô 2414"),
    "demo_sample_lead_running": ("Nước tinh khiết Sông Xanh 1,5 L", "Nước tinh khiết Ion Life 1,25 L, lô 2415"),
    "demo_sample_lead_today": ("Nước uống đóng bình Hòa Bình 19 L", "Nước uống đóng bình La Vie 19 L, lô 2416"),
    "demo_sample_lead_tomorrow": (
        "Nước khoáng có ga Thạch Tuyền 330 mL",
        "Nước khoáng có ga Vĩnh Hảo 330 mL, lô 2417",
    ),
    "demo_sample_lead_proposed": ("Nước tinh khiết Đồng Xanh 500 mL", "Nước tinh khiết Vital 500 mL, lô 2418"),
    "demo_sample_lead_marked_urgent": (
        "Nước suối đóng chai An Phú 500 mL",
        "Nước khoáng Đảnh Thạnh 500 mL, lô 2419",
    ),
    "demo_sample_lead_due_soon": ("Nước khoáng Vĩnh An 500 mL", "Nước khoáng Kim Bôi 500 mL, lô 2420"),
    "demo_sample_lead_outsourcing": (
        "Nước uống đóng chai Bình Minh 350 mL",
        "Nước tinh khiết Aquafina 355 mL, lô 2421",
    ),
    "demo_sample_lead_urgent": ("Nước uống đóng chai Ánh Dương 1 L", "Nước tinh khiết Satori 1 L, lô 2422"),
    "demo_sample_lead_room_booked": ("Nước uống đóng chai Gia Lâm 1 L", "Nước tinh khiết Dasani 1 L, lô 2423"),
    "demo_sample_lead_room_waiting": ("Nước uống đóng chai Đông Anh 1 L", "Nước tinh khiết Vĩnh Hảo 1 L, lô 2424"),
    "demo_sample_lead_overtime": ("Nước uống đóng chai Suối Trong 500 mL", "Nước tinh khiết Vĩnh Hảo 500 mL, lô 2425"),
    "demo_sample_due_date": ("Nước khoáng Vĩnh An 500 mL", "Nước khoáng Kim Bôi 350 mL, lô 2426"),
    "demo_sample_icpoes_metals_1": ("Nước uống đóng chai Sóc Sơn 1 L", "Nước tinh khiết Sapuwa 1 L, lô 2427"),
    "demo_sample_icpoes_metals_2": ("Nước uống đóng chai Mê Linh 1 L", "Nước tinh khiết Vikoda 1,5 L, lô 2428"),
    "demo_sample_label_scan": ("Nước khoáng Núi Xanh 500 mL", "Nước khoáng Thạch Bích 1,5 L, lô 2429"),
    "demo_sample_lead_overrun": ("Nước uống đóng chai Sóc Sơn 1 L", "Nước tinh khiết Ion Life 450 mL, lô 2430"),
    "demo_sample_lead_overrun_next": ("Nước uống đóng chai Mê Linh 1 L", "Nước tinh khiết Vital 1,5 L, lô 2431"),
    "demo_sample_lead_interrupted": ("Nước uống đóng chai Phúc Thọ 1 L", "Nước tinh khiết Satori 500 mL, lô 2432"),
    "demo_sample_lead_leave": ("Nước uống đóng chai Ba Vì 1 L", "Nước khoáng Đảnh Thạnh 1,5 L, lô 2433"),
    "demo_sample_icpoes_metals_3": ("Nước uống đóng chai Thạch Thất 1 L", "Nước tinh khiết Sapuwa 500 mL, lô 2434"),
}
# The customer's names of the demo samples that seeding functions created, by table, before and after.
SEEDED_SAMPLES = {
    "medilab_sample": {
        "Nước khoáng An Phú 500 mL lô 0925": "Nước khoáng La Vie 500 mL, lô 0925",
        "Nước uống đóng chai An Phú 1 L lô 0926": "Nước tinh khiết Aquafina 1,5 L, lô 0926",
        "Nước tinh khiết An Phú 19 L lô 0927": "Nước uống đóng bình La Vie 19 L, lô 0927",
        "Nước khoáng An Phú 330 mL lô 0928": "Nước khoáng có ga Vĩnh Hảo 330 mL, lô 0928",
        "Nước khoáng An Phú 500 mL lô 0929": "Nước khoáng La Vie 500 mL, lô 0929",
        "Nước suối Green Farm 500 mL lô 1103": "Nước khoáng Vĩnh Hảo 500 mL, lô 1103",
        "Bắp cải Green Farm lô 1104": "Bắp cải VinEco 1 kg, lô 1104",
        "Cải bắp chợ Bình Điền lô 1003": "Bắp cải VinEco 1 kg, lô 1003",
        "Cải bắp chợ Bình Điền lô 1004": "Bắp cải VinEco 1 kg, lô 1004",
        "Nước uống đóng chai Suối Mát lô 2611": "Nước tinh khiết Aquafina 500 mL, lô 2611",
        "Cải bắp chợ Bình Điền lô 2101": "Bắp cải VinEco 1 kg, lô 2101",
        "Cải bắp chợ Bình Điền lô 2102": "Bắp cải VinEco 1 kg, lô 2102",
        "Cải bắp chợ Bình Điền lô 2103": "Bắp cải VinEco 1 kg, lô 2103",
        "Cải bắp chợ Bình Điền lô 2201": "Bắp cải VinEco 1 kg, lô 2201",
        "Cải bắp chợ Bình Điền lô 2202": "Bắp cải VinEco 1 kg, lô 2202",
        "Cải bắp chợ Bình Điền lô 2203": "Bắp cải VinEco 1 kg, lô 2203",
        "Nước khoáng Suối Mát 500 mL lô 1001": "Nước khoáng Thạch Bích 500 mL, lô 1001",
        "Nước tinh khiết Suối Mát 19 L lô 1002": "Nước tinh khiết Ion Life 19 L, lô 1002",
        "Nước uống đóng chai Suối Mát 1 L lô 1003": "Nước tinh khiết Dasani 1 L, lô 1003",
        "Nước khoáng Suối Mát 330 mL lô 1004": "Nước khoáng Thạch Bích 330 mL, lô 1004",
        "Suoi Mat mineral water 500 mL lot 1005": "La Vie mineral water 500 mL, lot 1005",
        "Nước uống đóng chai Suối Mát 5 L lô 1006": "Nước tinh khiết Vĩnh Hảo 5 L, lô 1006",
        "Nước khoáng Suối Mát 1,5 L lô 1007": "Nước khoáng Thạch Bích 1,5 L, lô 1007",
        "Nước khoáng An Phú 500 mL lô 1001": "Nước khoáng La Vie 500 mL, lô 1001",
        "Nước khoáng An Phú 500 mL lô 1002": "Nước khoáng La Vie 500 mL, lô 1002",
        "Nước suối Green Farm 500 mL lô 1001": "Nước khoáng Vĩnh Hảo 500 mL, lô 1001",
        "Nước suối Green Farm 500 mL lô 1002": "Nước khoáng Vĩnh Hảo 500 mL, lô 1002",
        "Nước suối Green Farm 500 mL lô 1003": "Nước khoáng Vĩnh Hảo 500 mL, lô 1003",
        "Nước suối Green Farm 500 mL lô 1004": "Nước khoáng Vĩnh Hảo 500 mL, lô 1004",
        "Nước suối Green Farm 500 mL lô 1005": "Nước khoáng Vĩnh Hảo 500 mL, lô 1005",
        "Nước uống đóng chai 500 ml": "Nước khoáng La Vie 500 mL, lô 2501",
    },
    "medilab_order_sample": {
        "Nước uống đóng chai 500 ml": "Nước khoáng La Vie 500 mL, lô 2501",
    },
}


def _rename(table, old, new):
    """Write the new name in every language the sample has a name in, where its name is still the old one."""
    return SQL(
        """UPDATE %s
              SET customer_sample_name = (
                      SELECT jsonb_object_agg(lang, to_jsonb(%s::text)) FROM jsonb_object_keys(customer_sample_name) lang
                  )
            WHERE customer_sample_name->>'en_US' = %s""",
        SQL.identifier(table),
        new,
        old,
    )


def migrate(cr, _version):
    # Demo samples name branded products with their pack and lot. A sample renamed during a demo keeps its name.
    for xml_id, (old, new) in XML_SAMPLES.items():
        cr.execute(
            SQL(
                """%s AND id = (SELECT res_id FROM ir_model_data
                                 WHERE module = 'sol_demo' AND model = 'medilab.sample' AND name = %s)""",
                _rename("medilab_sample", old, new),
                xml_id,
            )
        )
    for table, names in SEEDED_SAMPLES.items():
        for old, new in names.items():
            cr.execute(_rename(table, old, new))
