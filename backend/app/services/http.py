import httpx


def make_http_client() -> httpx.Client:
    """Single place that builds outbound HTTP clients, so tests can swap in a mock transport."""
    return httpx.Client(timeout=20)
