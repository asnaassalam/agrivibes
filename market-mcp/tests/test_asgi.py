"""The web entry point that uvicorn and Docker start."""


def test_the_asgi_app_can_be_imported() -> None:
    from market_mcp.asgi import app

    assert app is not None
