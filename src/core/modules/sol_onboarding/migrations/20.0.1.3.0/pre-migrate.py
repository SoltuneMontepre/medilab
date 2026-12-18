def migrate(cr, _version):
    """Remove the Settings view that showed the Anthropic API key: it names a field that no longer exists, so every
    later check of the Settings form, such as a module that adds to it, would fail on it before this module reloads."""
    cr.execute(
        """
        DELETE FROM ir_ui_view
         WHERE id IN (
               SELECT res_id
                 FROM ir_model_data
                WHERE module = 'sol_onboarding'
                  AND name = 'res_config_settings_view_form_onboarding'
                  AND model = 'ir.ui.view'
         )
        """
    )
    cr.execute(
        """
        DELETE FROM ir_model_data
         WHERE module = 'sol_onboarding'
           AND name = 'res_config_settings_view_form_onboarding'
        """
    )
