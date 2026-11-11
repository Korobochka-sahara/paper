# Business services

В этой папке находится интеграция OCR. Операции PostgreSQL перенесены в [storage/postgres](../storage/postgres/README.md).

- `mineru.py` — HTTP-клиент ML OCR-сервиса.
- `ocr_service.py` — координация MinerU, Qwen-парсера и product matching; не записывает распознанные позиции в инвентарь.
- `receipt_parser.py` — вспомогательная/ранняя реализация парсинга Markdown; проверь её использование перед расширением.

Пример вызова общего хранилища в `OCRService`:

```python
candidates = await run_in_threadpool(
    db.find_product_candidates, receipt_item=item, limit=3
)
```
