# Задание 2

Реализация состоит из 3 подпрограмм:

1. `generate_storage.py` - генерация тестового хранилища документов и архивов.
2. `crawler.py` - сканирование хранилища, парсинг содержимого и выгрузка в CSV.
3. `build_search_db.py` - импорт CSV в SQLite FTS5 и экспорт результатов поискового запроса.

## Форматы

Документы:

- `.doc`, `.docx`, `.xls`, `.xlsx`, `.pdf`

Архивы:

- `.zip`, `.rar`, `.7z`.

## Запуск

```bash
cd task2
python3 generate_storage.py
python3 crawler.py -root storage -out output/crawled_data.csv
python3 build_search_db.py -csv output/crawled_data.csv -db output/search.db -query-out output/query_results.csv
```

## Файлы

- Скрипты: `generate_storage.py`, `crawler.py`, `build_search_db.py`
- Примеры документов: папка `storage/`
- CSV из краулера: `output/crawled_data.csv`
- База FTS: `output/search.db`
- Пример результата поиска: `output/query_results.csv`

## Структура CSV

Поля:

- `source_path` - путь к документу (для файлов из архивов используется `archive::inner_path`)
- `file_name`
- `file_ext`
- `size_bytes`
- `parse_status` (`ok`, `empty_or_unparsed`, `unsupported_archive:*`)
- `content` - извлеченный текст
