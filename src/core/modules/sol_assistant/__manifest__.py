{
    "name": "Medilab - Assistant",
    "version": "20.0.1.0.0",
    "summary": "Ask about your work in your own words",
    "category": "Services/Laboratory",
    "icon": "/sol_assistant/static/description/icon.svg",
    "author": "Soltune Montepre",
    "license": "LGPL-3",
    "depends": ["sol_laboratory"],
    "external_dependencies": {"python": ["boto3"]},
    "data": [
        "data/permission_data.xml",
        "security/ir.access.csv",
        "views/system/res_config_settings_views.xml",
        "views/system/person_views.xml",
        "views/system/role_views.xml",
        "views/system/audit_entry_views.xml",
        "views/assistant/assistant_action_views.xml",
        "views/system/menus.xml",
    ],
    "assets": {
        "web.assets_backend": ["sol_assistant/static/src/**/*"],
    },
}
