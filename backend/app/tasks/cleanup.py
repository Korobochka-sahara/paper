from app.storage.factory import open_storage


def cleanup_tokens_job() -> None:
    with open_storage() as storage:
        deleted_count = storage.cleanup_refresh_tokens()
    print(f"Refresh token cleanup: deleted {deleted_count} tokens")
