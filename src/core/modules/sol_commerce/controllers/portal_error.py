from odoo.http import request

# The session key holding why the customer's last action on a portal page was refused.
ERROR_KEY = "sol_commerce_portal_error"


def redirect_with_error(path, error):
    """Go back to a portal page that shows why the action was refused. The reason stays in the session, never in the
    address, so a link cannot make the laboratory's site show a text of its own."""
    request.session[ERROR_KEY] = str(error)
    return request.redirect(path)


def pop_error():
    return request.session.pop(ERROR_KEY, None)
