from . import customers, menu_items, order_details, orders, payments


def load_routes(app):
    app.include_router(orders.router)
    app.include_router(order_details.router)
    app.include_router(menu_items.router)
    app.include_router(customers.router)
    app.include_router(payments.router)
