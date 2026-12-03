# Data model and swimming rules

Authoritative schema: `core/neon_core/db.py::CORE_SCHEMA` and `neon_operations/product.py` (schema version 5). Domain field types and writable fields: `neon_operations/pool.py::FIELDS`. Records are dictionaries keyed by column names. All business IDs are text; new local records use UUID hex. `rev` starts at 1 and increments on changed saves. Date text is ISO `YYYY-MM-DD`; empty optional enrollment/payment dates use `''`, nullable exception group uses SQL NULL. Weekdays use Monday=0 … Sunday=6. Local teaching time is HH:MM; `db.today()` uses APP_TIMEZONE, audit timestamps UTC. Money stored as whole AMD; estimated amounts returned as decimal strings.

```mermaid
erDiagram
  SEASONS ||--o{ GROUPS : contains
  SEASONS ||--o{ EXCEPTIONS : defines
  GROUPS o|--o{ EXCEPTIONS : targets
  STUDENTS ||--o{ ENROLLMENTS : holds
  GROUPS ||--o{ ENROLLMENTS : contains
  ENROLLMENTS ||--o{ PAYMENTS : receives
  ENROLLMENTS ||--o{ PAUSES : waives
  ENROLLMENTS ||--o{ ATTENDANCE : records
  USERS ||--o{ SESSIONS : owns
  USERS ||--o{ WRITE_REQUESTS : owns
```

## Entity reference

| Table | Important fields besides ID/rev | Constraints / ownership |
| --- | --- | --- |
| `seasons` | name, start, end | Inclusive teaching interval; ≤730 days difference |
| `students` | source_id, name, class_name, parent, contact, notes | source_id unique when present; source metadata managed by ETL |
| `groups` | season_id, code, weekday, time, level, classes, price, capacity, active | unique season+code; immutable season; weekly schedule |
| `enrollments` | student_id, group_id, start, end | unique student+group; immutable links; optional inclusive end |
| `exceptions` | season_id, group_id, date, reason | unique season+nullable group+date; NULL group applies to all groups |
| `payments` | enrollment_id, date, modules, lessons, coverage_mode, period_start, period_end, amount, method, notes, void, position, source_key | immutable enrollment; unique non-null source_key; position server-owned; void cannot be reactivated |
| `pauses` | enrollment_id, start, end, reason | immutable enrollment, inclusive approved non-billable interval, reason required |
| `attendance` | enrollment_id, date, status, notes | unique enrollment+date; immutable identity, non-future eligible lesson |
| `users` | email, role, password, google_sub, enabled | unique email and Google subject; password hash only |
| `user_names` | user_id, first_name, last_name | optional presentation metadata; user_directory view resolves display name or email |
| `sessions` | token, user_id, csrf, expires, auth_mode | token digest is PK; expires in epoch seconds |
| `audit` | integer id, at, actor, entity, entity_id, action, before_json, after_json | append-only via supported API; actor may be user ID or CLI/ETL label, not FK |
| `imports` | id, at, actor, summary | applied batch summaries only |
| `etl_baseline` | entity, source_key, record_id, source_json | composite PK entity/source_key; last normalized source fields; logical record reference |
| `write_requests` | user_id, request_id, fingerprint, result_json | composite PK user/request_id; persisted replay result |

`db.save` skips identical writes, increments rev on changes, records audit in the same transaction. `db.delete` checks rev. The web API supports physical deletion only for exceptions, attendance and pauses. Terminate memberships by end date, deactivate groups, void payments. Foreign keys are enabled on every connection. Audit is not tamper-proof against a trusted host operator with DB access.

## Schedule and eligibility

`pool.schedule(group, season, exceptions)` returns `(all_dates, eligible_dates)` in increasing order. It finds the first matching weekday and advances weekly through the inclusive season end. Season-wide/group-specific matching exceptions remove dates from eligibility. An exception off the weekday does not remove a date. Enrollment eligibility intersects those dates with start/end. Group `active` affects membership status and active capacity counts; it does not erase historical schedule/debt. Season, group, enrollment and exception writes must call `check_attendance` so existing attendance remains eligible, and `check_payment_coverage` to reject changes that leave an active non-legacy receipt with no eligible lessons. Imported historical receipts may retain unresolved coverage. Actual attendance is independently recorded as present/absent/excused/unknown; absence never automatically waives payment.

## Receipt periods

- Monthly: default start = receipt date (or explicit coverage start). `modules` is number of months (1–24), `monthly_end` = clamped calendar anniversary minus one day. Example 2026-12-01 → 2026-12-31; 2026-12-15 → 2027-01-14; 2027-01-31 → 2027-02-27. Server derives end, sets `lessons=0` for non-legacy modes.
- Custom: explicit inclusive bounds; actual money received recorded separately. A valid new/edited non-void period must contain eligible dates and not overlap another non-voided interval for the same enrollment. Custom periods can be used for historical debt. Bounds can extend beyond season; coverage is intersected with eligibility.
- Legacy: ETL-only creation, original explicit lesson credits and cached/reconstructed period. An unresolved historical interval covers no dates. Existing legacy overlap can be reported; corrections to bounds must pass overlap validation. Stored dates are fixed unless explicitly edited.
- Voiding preserves receipt and removes its coverage. A voided record is immutable; voiding cannot simultaneously edit its details. Other periods never shift.
- Pauses approve uncovered dates only; paid coverage takes priority, so pauses do not extend periods or automatically refund money.

## Projection contract

For each enrollment let E be eligible dates in its bounds; P the union of eligible dates covered by non-void receipts; W approved dates in E excluding P; D elapsed dates in E excluding P and W. `asof` defaults to business today; an elapsed date is ≤ asof. `debt_lessons=|D|`; `debt_amount=Decimal(current_group.price)/5 × |D|`. The latter is an estimate, not a historical tariff ledger or invoiced monthly balance. Rate changes recompute debt; amounts received remain stored. Unpaid runs split on an intervening paid/waived eligible date or month boundary. Cancelled dates are not eligible.

`snapshot` returns lists for all eight business tables, `schedules[group_id]` (`dates`, `eligible`), `payment_coverage[payment_id]` (`start`, `end`, `dates`, `overlap`) for non-void records, `coverage` rows per enrollment, `asof`. Coverage includes IDs, status (active/planned/ended/inactive), past count, paid count (including future covered dates), remaining future paid dates, paid_through, debt counts/amount, debt_periods (`start`, `end`, `dates`, `amount`), waived_dates, cells and attendance. Cells: cancelled, outside, paid, waived, due, future in priority order. Group `enrolled` counts active enrollments; `free=capacity-enrolled`, may be negative. `paid_through` is latest covered date, not a guarantee that all earlier dates are paid.

Instructor redaction removes student source ID/contact/parent/notes, group prices, payment/waiver collections and derived financial fields; billing cells collapse to `eligible` while cancelled/outside remain. The API adds `role` and `write` list. See access policy for exact role scopes.

## Diagnostic storage

`diagnostic_reports` stores immutable completed support report JSON and indexed-by-primary-key metadata; `diagnostic_receipts` records acknowledgment per administrator, with cascade deletion when a report is removed. These are system tables, outside the swimming record API, snapshot and module audit. Database backup/restore includes them. See [diagnostics](diagnostics.md).
