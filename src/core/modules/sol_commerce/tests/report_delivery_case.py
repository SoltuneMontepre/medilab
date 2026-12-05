from odoo.addons.sol_laboratory.constants.models import MODEL_PERMISSION

# What a salesperson holds to start the delivery of the report of any order.
SALES_DELIVERY_PERMISSIONS = ("order.read.all", "order.edit.all")


def start_as_sales(case, report, method=None, **values):
    """Start the delivery of the issued report of an order as a salesperson who edits every order, the way the request
    says, and return the salesperson. The case's courier claims the posting task of a postal delivery, then records
    it."""
    sales = case.create_person("Phan Van Son", login="son.sales")
    sales.permission_ids = case.env[MODEL_PERMISSION].search([("code", "in", SALES_DELIVERY_PERMISSIONS)])
    case.start_delivery(report, sales, method, claimer=case.courier, **values)
    return sales
