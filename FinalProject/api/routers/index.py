from .api import router


def load_routes(app):
    app.include_router(router)
