from . import (
    customers,
    inventory,
    menu_items,
    order_details,
    orders,
    payments,
    promotions,
    recipes,
    reports,
    reviews,
)


def load_routes(app):
    app.include_router(orders.router)
    app.include_router(order_details.router)
    app.include_router(menu_items.router)
    app.include_router(customers.router)
    app.include_router(payments.router)
    app.include_router(promotions.router)
    app.include_router(reviews.router)
    app.include_router(inventory.router)
    app.include_router(recipes.router)
    app.include_router(reports.router)
