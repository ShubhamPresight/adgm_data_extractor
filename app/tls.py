import os


def enable_os_trust_store() -> None:
    try:
        import truststore
    except ImportError:
        return

    try:
        truststore.inject_into_ssl()
    except Exception:
        return


def httpx_verify():
    return os.getenv("ALLOW_INSECURE_TLS", "false").lower() not in {"1", "true", "yes"}
