# Linked workbook integration

`neon_operations/etl.py` defines the swimming workbook contract. All five input sheets belong to one logical batch, not five independent imports. Derived workbook sheets (debtors, weekday grids, parameters, lesson dates and coverage views) are not stored as separate entities. No customer files are included.

## Exact input schema

Filenames are case-sensitive; use exactly one source-language or English alias per logical sheet. CSV header prefixes below are exact, including their order. The parser scans for one unique header row and delimiter (comma, semicolon or tab). UTF-8 with optional BOM; preserve title rows and positional columns. Trailing cells may be empty. Source-language names below are schema metadata, not organization data.

| File / alias | Header prefix (in order) | Output |
| --- | --- | --- |
| `01_Группы.csv` / `groups.csv` | `Код группы`, `День недели`, `Время`, `Уровень`, `Классы`, `Цена модуля, AMD`, `Мест всего`, `Активна` | groups |
| `02_Ученики.csv` / `students.csv` | `ID`, `ФИО`, `Класс`, `Родитель`, `Контакт`, `Комментарий` | students |
| `03_Распределение.csv` / `enrollments.csv` | `Ученик`, `Группа`, `Дата начала`, `Дата окончания` | enrollments |
| `04_Календарь.csv` / `calendar.csv` | `Дата`, `Группа (пусто = все)`, `Причина` | season and exceptions |
| `05_Платежи.csv` / `payments.csv` | `№`, `Дата оплаты`, `Ученик`, `Группа`, `Модулей`, `Сумма, AMD`, `Способ`, `Занятий` | payments |

Calendar additionally requires first-column labels `Первый учебный день:` and `Последний учебный день:` with corresponding dates in column B. Payment columns I/J (zero-based 8/9) contain cached coverage bounds; column L (11) is notes. Other calculated columns are not imported. Keep column positions even when blank. Dates: ISO, DD.MM.YYYY, DD/MM/YYYY, YYYY/MM/DD or integer Excel 1900 serial ≥61. Times: local HH:MM or fractional Excel day. Whole number fields accept comma decimals only if integral. Russian weekday labels from Monday to Sunday map to 0–6; active accepts да/нет, yes/no, 1/0 (case-insensitive).

## Dependencies and identity

| Import order | Resolution |
| --- | --- |
| Season | `season-` + normalized start date; one season per batch |
| Groups | baseline key `[season ID, source group code]`; match existing season/code |
| Students | globally unique source ID; reject reused ID with different source name, duplicate name/identity or ambiguous existing local record |
| Enrollments | resolve source student name and group code to internal IDs; baseline key `[season ID, student ID, group ID]` |
| Exceptions | season ID, nullable resolved group ID and date |
| Payments | resolve enrollment; season prefix + SHA-256 of normalized receipt fields + occurrence count |

Source names/codes resolve only within the batch maps. Internal links are permanent IDs. Do not renumber student IDs or reuse them in another season. The adapter is not an arbitrary column mapper. Row order matters for original payment credit allocation. Receipt fingerprint includes enrollment ID, date, modules, lessons, amount, method, notes, void source value; no stable upstream transaction ID is available. Original payment rows must remain unchanged and in existing order within an enrollment; newly appended rows are allowed subject to validation. An edited or removed original payment is blocked instead of guessing which receipt it replaces. Correct/void in app; a new source row matching a local receipt by enrollment/date/amount requires reconciliation. Identical source rows get distinct occurrence counts; these are not proof of separate real transactions.

## Merge and billing

For baseline-managed entities, `etl_baseline.source_json` is the last normalized incoming source value, not a copy of the current local record. For each field compare baseline B, local L, incoming S: if S=B preserve L; otherwise use S unless both L and S changed from B to different values, in which case abort. Then validate merged fields and write baseline and changes in the same transaction. A missing local record with unchanged exception input is retained as locally deleted. Missing source groups/students/enrollments/exceptions are reported and retained; no implicit deletes. Attendance and waivers are app-owned. Existing payment fingerprints bypass normal field merge; their local corrections and fixed historical coverage remain intact.

On initial season import, legacy receipts keep cached coverage dates and explicit credits; absent bounds are reconstructed using source schedule, source enrollment start and cumulative source credits, then reported. Cached dates differing from reconstruction are kept and warned. Missing amount uses incoming source tariff, not locally changed tariff. Missing modules may be inferred only from a multiple of five credits. Subsequent new receipts use monthly coverage from receipt date; nonstandard new credits require reconciliation. Existing historical payment coverage is never shifted by a later import. See [domain](domain.md) for eligibility/debt semantics.

## Preview/apply pipeline

1. Browser `import_ui.prepare` validates filename set and base64, hashes normalized logical kind + file bytes, writes to a temporary directory. XLSX reader resolves workbook relationships and extracts the five sheets (hidden included); it uses saved values, not formula execution.
2. `etl.import_folder` parses all required CSVs, initializes storage and acquires a writer transaction. Optional `guard` rechecks permissions. Revision is `[max audit ID, import count, business today]`.
3. Preview executes the complete domain and merge path but rolls back all data, audit and baseline writes; returns counts, warnings and revision. Browser receives signed token from `import_ui.issue` (15 minutes, process-local key).
4. Apply checks user, file fingerprint, expiry and revision under writer lock; makes online backup; executes same adapter; persists import summary. Any error rolls back the entire batch. Backup file may remain even when apply fails. Temporary source files are cleaned by context manager. Browser does not retain originals server-side.
5. CLI `python -m neon_operations.cli import DIRECTORY [--apply]` uses the same ETL, but does not require browser token; applied CLI import creates its backup under the same writer lock as browser apply. Trusted host script transfers CSVs into container temporary storage. Offline `scripts/xlsx-to-csv.py` is a separate trusted local exporter, not the bounded browser upload parser. Recalculate and save source before either extraction.

## Limits and troubleshooting

Browser decoded total 8 MiB, JSON envelope 12 MiB; XLSX ≤500 ZIP members, ≤64 MiB expanded, ≤16 MiB each XML part, ≤20,000 rows and ≤256 columns per selected sheet, generated CSV total ≤8 MiB. Duplicate ZIP entries, DTD/entity declarations, unsupported 1904 date system and unexpected sheet locations rejected. CLI CSV per-file limit 32 MiB. CLI is trusted, not a substitute for web upload validation. If file format fails, export exact five UTF-8 CSVs or resave XLSX with cached formulas. If conflict occurs, compare local record and source baseline privately, correct the authoritative record, then preview again. Do not remove baseline/request tables to bypass a conflict.

Warnings are aggregate counts (module inference, explicit credit overrides, reconstructed/unresolved/different legacy coverage, retained rows missing from CSV, over-capacity groups, off-weekday exceptions, payment without eligible dates, overlaps and new monthly payments). `static/app.js::importWarnings` maps keys to operator explanations. Keep new warnings privacy-safe and update UI labels and tests together.
