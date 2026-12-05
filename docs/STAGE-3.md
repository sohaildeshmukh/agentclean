# Stage 3 — ingestion, profiling and annotation review
Implemented 22 October 2026 in C:\ai agent clean 1.0.

## What changed
- CSV ingestion preserves non-empty fields as text, including leading zeros, large identifiers and literal NA/null markers. Empty fields become missing values. Numeric conversion happens only during selected preprocessing.
- UTF-8/BOM CSV with quoted commas and multiline fields is supported. Unequal field counts, invalid encoding and malformed quotes are rejected with actionable messages.
- Row/column limits are enforced during parsing. XLSX also has a 100 MB expanded archive limit.
- XLSX reads the first worksheet, preserves formula text without evaluating it, and reports multiple-sheet/formula/display-format limitations.
- Source bytes remain immutable. Header normalization and collision renaming are recorded in import metadata.
- Profiles expose full-column whitespace counts, literal null markers, leading-zero strings and numeric parse rates.
- A numeric annotation inferred from a sample is downgraded for review when conflicting values occur elsewhere in the column.
- Confirmation mode requires acknowledgment of low-confidence annotations before plan generation and execution. The approved settings include reviewed column names and persist in the report.
- Automatic mode skips human acknowledgment, as specified. Existing deterministic validation and ambiguity preservation still apply.

## Try it
1. Open http://127.0.0.1:3000/dashboard.
2. Start a new run and upload a CSV/XLSX file.
3. Inspect Column review and click individual column names for evidence.
4. Select explicit column rules where needed.
5. In confirmation mode, tick the acknowledgment below the review table if uncertain columns are present.
6. Review and approve the plan; inspect Results and download the cleaned data.

No database migration or new key is needed. Supabase stores the extra metadata in existing JSON columns.

## Verification
121 backend tests passed, frontend production build passed, and the real-process CSV/XLSX/restart demonstration passed. Tests use temporary local storage and disable external persistence. One upstream Starlette/httpx deprecation warning remains.
Full browser interaction/accessibility acceptance is pending.

## Limits
This is the deterministic/mock implementation of Stage 3. Real provider-backed annotations belong to later agent integration.
CSV currently supports comma-separated UTF-8 only; blank physical records are skipped. CSV cannot distinguish a quoted empty string from an unquoted empty field in this importer.
Excel display formatting (such as numeric cells displayed with leading zeros) is not reconstructed. Original workbook bytes retain that formatting. Formulas are not evaluated.
Import preserves representations before cleaning; selected cleaning options may deliberately normalize text null markers, numeric strings, and whitespace. Review the plan.
Annotation confidence is a rule score, not a calibrated probability. The current acknowledgment is for all flagged columns; individual corrections use explicit column rules.
Older runs keep their earlier imported snapshots; re-upload to use the new ingestion policy.

Next: Stage 4 — agent graph, persisted execution state, stage timing and controlled recovery.
