from app.storage.factory import open_storage


def cleanup_tokens_job() -> None:
    with open_storage() as storage:
        storage.cleanup_refresh_tokens()
