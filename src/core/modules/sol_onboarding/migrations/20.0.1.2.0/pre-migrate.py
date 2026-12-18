def migrate(cr, version):
    """Remove the Anthropic API key Settings held, which no screen shows any more: the suggestions come from the
    assistant's model. It is deleted in SQL so that its value is not written to the audit trail."""
    cr.execute("DELETE FROM ir_config_parameter WHERE key = %s", ("sol_onboarding.anthropic_api_key",))
