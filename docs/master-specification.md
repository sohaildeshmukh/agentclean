# MASTER PROJECT SPECIFICATION — AgentClean

## Production-Minded Multi-Agent Data Standardization, Preprocessing and Exploratory Data Analysis Platform

**Role:** Act as a senior AI engineer, data engineer, full-stack architect, QA engineer, and technical product designer. Build a reliable, testable, research-oriented application that can be demonstrated as a final-year engineering project and evolved into an industry-quality data preparation product.

**Execution instruction:** Do not merely explain how to build the application or generate a superficial prototype. Inspect the existing repository, implement the application in stages, execute the tests, fix failures, and maintain working documentation. If operating in an environment with repository access, make the changes directly in the project. Do not claim that a feature works until it has been implemented and tested.

---

# 1. Project identity

**Project name:** AgentClean  
**Full title:** Multi-Agent Intelligent Data Standardization, Preprocessing and Exploratory Data Analysis Platform.

### Project description

AgentClean is an AI-powered data preparation platform that uses cooperating agents, deterministic data-processing functions, validation mechanisms, and automated error recovery to transform heterogeneous datasets into reliable, analysis-ready data.

Users upload CSV or Excel files and interact with the system through a conversational interface. They can specify requirements in natural language, such as standardizing dates to DD/MM/YYYY, normalizing telephone numbers, resolving inconsistent categories, identifying duplicate records, or preparing numerical data for analysis.

The system profiles the dataset, identifies column types and data-quality problems, generates a structured processing plan, executes approved transformations, verifies the results, and records every operation. It also provides an interactive exploratory data analysis dashboard, narrated insights, downloadable cleaned datasets, and reproducible reports.

An optional benchmarking module compares the multi-agent workflow against direct LLM prompting using the same model where supported, controlled datasets, known ground truth, and measured performance metrics.

### Main objective

Develop a reliable, extensible, multi-agent platform that automates data standardization and preprocessing while improving reproducibility, data quality, transparency, and error recovery.

### Research foundation

Use the paper **“CleanAgent: Automating Data Standardization with LLM-based Agents”** (arXiv:2403.08291) as the conceptual research foundation.

Preserve these central ideas:

- Cooperative agents for dataset analysis, programming and execution.
- Column-type annotation and type-specific standardization.
- The Split–Validate–Transform processing abstraction.
- A structured standardization API.
- Execution feedback and controlled retries.
- Cell-level matching rate as an evaluation metric.

Extend the foundation with preprocessing, validation, interactive EDA, report generation, auditability, and reproducible benchmarking.

Do not claim to reproduce the paper's exact results unless its original datasets, implementation details, and evaluation conditions have actually been reproduced. Clearly distinguish the published paper's results from this application's results.

---

# 2. Scope and non-goals

### Included

1. CSV/XLSX upload and dataset profiling.
2. Column-type annotation with confidence and explanations.
3. Natural-language requirements and structured transformation planning.
4. Deterministic standardization functions.
5. Intelligent, configurable preprocessing.
6. Multi-agent orchestration and bounded error recovery.
7. Data-quality validation and transformation audit logs.
8. Interactive EDA and data visualization.
9. Conversational follow-up actions.
10. Downloadable datasets and HTML/PDF reports.
11. Optional direct-LLM benchmarking.
12. Automated tests, sample datasets, documentation, and reproducible evaluation.

### Explicitly excluded from the initial release

- Training custom foundation models.
- Unrestricted execution of LLM-generated code.
- Streaming ingestion of unlimited datasets.
- Multi-tenant enterprise identity and billing infrastructure.
- Unnecessary vector databases or RAG pipelines.
- Automatic deletion of outliers or rows without explicit policy.
- Claims of universal superiority over ChatGPT, Claude, or other models.

Keep the architecture extensible without implementing unrelated infrastructure prematurely.

---

# 3. Technology stack

Use this as the default stack unless the existing repository establishes a working alternative.

### Backend

- Python 3.11 or a compatible version supported by all selected dependencies.
- FastAPI for HTTP APIs.
- Pandas and NumPy for data processing.
- scikit-learn for appropriate preprocessing and evaluation utilities.
- python-dateutil for date parsing.
- phonenumbers for telephone normalization where applicable.
- Pydantic for configuration and structured schemas.
- LangGraph for explicit, stateful agent orchestration.
- pytest for backend tests.

### Frontend

- Next.js with React and TypeScript.
- Tailwind CSS and shadcn/ui for the interface.
- Recharts for interactive visualizations.
- Lucide icons.
- Server-Sent Events (SSE) for live workflow events.

### Persistence

- Store uploaded and intermediate dataset files in a per-run workspace.
- Store metadata, processing history, audit records, and configuration in SQLite for a simple local deployment or PostgreSQL for a more persistent deployment.
- Use a LangGraph checkpointer compatible with the chosen persistence configuration.
- Do not store large DataFrames in graph state. Persist them to files and pass validated references and metadata.

### LLM integration

Implement a provider abstraction that can support OpenAI-compatible and Anthropic-compatible APIs.

Configure models through environment variables. Separate model configuration for annotation, planning/programming, and narration when supported.

Include a deterministic MockLLM implementation that enables offline development and testing without API credentials.

The application must start in mock mode if no API key is configured. Clearly label mock responses so users cannot confuse them with real model outputs.

Do not hardcode API keys, assume a model identifier is valid, or require paid API access to run the test suite.

---

# 4. System architecture

Implement the application as clearly separated layers:

1. **Presentation layer:** chat, upload, progress, previews, charts, settings, reports.
2. **API/service layer:** request validation, run management, follow-up messages and downloads.
3. **Agent orchestration layer:** graph state, routing, agent nodes, retry policy and events.
4. **Cleaning layer:** deterministic standardization and preprocessing functions.
5. **Validation layer:** schema checks, plausibility checks, quality metrics and rollback decisions.
6. **Evaluation layer:** benchmark execution, ground-truth comparisons and metric calculation.
7. **Persistence layer:** workspaces, run metadata, logs and reproducibility information.

Recommended workflow:

USER UPLOAD + NATURAL-LANGUAGE REQUIREMENT  
↓  
INGESTION AND DATA PROFILING  
↓  
COLUMN ANNOTATION  
↓  
LOW-CONFIDENCE REVIEW, WHEN NEEDED  
↓  
PROCESSING PLANNER  
↓  
PER-COLUMN STANDARDIZATION WORKFLOWS  
↓  
VALIDATION AND CONTROLLED RETRIES  
↓  
PREPROCESSING  
↓  
FINAL QUALITY VERIFICATION  
↓  
EDA STATISTICS AND CHARTS  
↓  
NARRATED INSIGHTS  
↓  
OPTIONAL BENCHMARK  
↓  
REPORT GENERATION AND DATA EXPORT

A user follow-up should enter a dedicated conversation router that determines whether to apply a new transformation, explain a flagged value, display a chart, answer a dataset question, run a benchmark, or generate a report.

Use explicit graph states and typed outputs. Do not let every agent make independent, uncontrolled decisions.

---

# 5. Multi-agent design

## Agent 1 — Ingestion and Profiling

Responsibilities:

- Validate the uploaded file and supported format.
- Load the dataset safely.
- Record dimensions, column names, inferred data types and memory usage.
- Compute missing-value rates, uniqueness, duplicates and descriptive statistics.
- Sample representative values without unnecessarily exposing sensitive data.
- Identify likely date, numeric, categorical, text, email, phone and other supported columns.
- Save profiling results for later stages.

Compute statistics deterministically. The LLM must not invent dataset statistics.

## Agent 2 — Column Annotator

Input:

- Column name.
- Sampled values.
- Deterministic profile.
- Available semantic types.

Output a validated structured object:

- `column_name`
- `detected_type`
- `confidence`
- `reason`
- `evidence`
- `suggested_target_format`

Support `unknown` as a legitimate classification.

Use a confidence threshold to request human confirmation for ambiguous columns. Include automatic mode and review mode.

## Agent 3 — Processing Planner

Convert the user's instructions and profiling results into a structured plan.

Each operation must include:

- Column or dataset scope.
- Operation identifier.
- Target format or parameters.
- Preconditions.
- Expected output type.
- Validation rules.
- Missing-value and invalid-value policies.
- Whether the operation is reversible.
- Risk or confidence information.

Validate the plan against a strict schema and an approved operation registry.

If the user gives no explicit instruction, suggest conservative defaults. Do not automatically infer that all outliers should be removed, all missing values imputed, or all numerical columns scaled.

## Agent 4 — Standardization Programmer

The programmer agent chooses approved functions and arguments rather than emitting unrestricted executable code.

The main abstraction should be:

`clean_type(df, column_name, target_format, **options) -> CleanResult`

Use the following contract:

- Return a new or safely copied DataFrame.
- Return a valid-value mask or equivalent row/cell-level validation information.
- Return structured statistics for valid, changed and invalid values.
- Preserve original values for audit and recovery.
- Support explicit invalid-value policies.
- Avoid mutating the input in place.
- Aim for idempotence: applying the same standardization twice should not introduce further changes.

Implement the standardization logic using **Split → Validate → Transform**:

1. Split values into suitable components when necessary.
2. Validate components and formats.
3. Transform valid values into the requested canonical representation.

Support an initial practical registry for:

- Dates and datetimes.
- Email addresses.
- Telephone numbers.
- URLs.
- IP addresses.
- Names and whitespace normalization.
- Addresses and locations, where deterministic normalization is possible.
- Currency and percentages.
- Durations and temperatures.

Do not pretend that semantic address resolution, ambiguous date interpretation, or location geocoding can always be solved deterministically. Flag uncertain values and request clarification when needed.

## Agent 5 — Executor

Execute only validated operations from the registry.

Requirements:

- Validate every operation and argument before execution.
- Set processing time limits.
- Enforce dataset size and memory limits.
- Prevent filesystem escape, network access, subprocess execution and package installation from transformation logic.
- Return structured success or failure results.
- Capture safe, useful error details.
- Associate each result with the operation and column.
- Never expose API keys or unrelated environment variables in logs.

If an implementation uses a worker process, document and test the process boundary. Do not claim that a timeout alone constitutes a complete security sandbox.

## Agent 6 — Verifier

Validate transformations using deterministic rules first.

Examples:

- Date values parse into the requested format.
- Phone values satisfy the selected regional or E.164 policy.
- Email and URL formats pass appropriate checks.
- Numerical outputs fall within configured bounds.
- Required columns and row relationships remain valid.
- No unexpected row loss occurred.
- Output schema matches the processing plan.

An optional LLM-based critique can supplement deterministic checks, but it must not replace them.

Return flagged cells or rows with reason codes and explanations.

Allow one targeted correction pass by default. If a problem remains unresolved, report it instead of retrying indefinitely.

## Agent 7 — Preprocessing

Build a configurable, type-aware preprocessing engine.

### Missing values

- Detect missing values and common missing-value tokens.
- Support explicit policies such as preserve, drop, median, mean, mode or a user-defined constant where appropriate.
- Apply type-aware safeguards.
- Record imputation counts and values or strategies used.
- Never silently discard substantial data.

### Duplicates

- Detect exact duplicate rows.
- Optionally detect duplicates using selected keys or normalized values.
- Preview candidate duplicates.
- Record which rows were retained or removed.
- Require an explicit or configured policy before deletion.

### Outliers

- Support IQR and z-score-based detection where statistically appropriate.
- Flag potential outliers rather than automatically removing them.
- Explain thresholds and detected values.
- Support configurable treatment only when explicitly requested.

### Data types and categories

- Correct safely inferable data types.
- Normalize inconsistent categorical labels.
- Detect rare categories and inconsistent spelling.
- Preserve original values and mapping tables.

### Text and date preparation

- Normalize whitespace and configurable casing.
- Handle empty strings and common null tokens.
- Standardize dates and time zones when specified.
- Flag ambiguous or invalid date values.
- Support useful date-component extraction when requested.

### Encoding and scaling

- Support one-hot encoding, ordinal encoding and label encoding where appropriate.
- Support Min-Max and standard scaling.
- Fit transformations on training data only when the dataset is part of an ML pipeline.
- Record fitted parameters and column mappings.
- Never scale or encode a dataset by default simply because the operation is available.

Preprocessing decisions must be guided by the dataset, the user's goal and explicit policy. No system can safely apply every preprocessing operation to every dataset.

---

# 6. LangGraph workflow

Implement the graph with typed state and explicit transitions.

Suggested graph state:

- `run_id`
- `raw_path`
- `working_path`
- `cleaned_path`
- `user_requirements`
- `parsed_requirements`
- `profile`
- `annotations`
- `processing_plan`
- `column_results`
- `verification_flags`
- `preprocessing_log`
- `eda_stats`
- `charts`
- `narration`
- `benchmark`
- `timings`
- `token_usage`
- `events`
- `messages`
- `status`
- `errors`

Keep DataFrames out of graph state. Persist them to run-specific files and reference those files through validated identifiers.

Main graph:

`START → ingest_profile → annotate_columns → confirm_annotations → plan_cleaning → clean_columns → verify → preprocess → final_verify → eda → narrate → optional_benchmark → report → END`

Skip annotation confirmation when auto mode is selected or when confidence is sufficient.

Use LangGraph's supported parallel execution mechanism to process independent columns when safe. Control concurrency and avoid multiple workers writing to the same output file.

### Retry subgraph

`programmer → executor → validation → decision`

- Success: return the result.
- Recoverable error: retry with the previous structured plan and sanitized error information.
- Maximum three attempts per operation, including the initial attempt.
- Unrecoverable error: stop that operation and mark it unresolved.
- Exhausted retries: preserve the original data and report the failure.

Retries must be bounded, observable and included in evaluation metrics.

Use graph streaming events to expose stage updates to the UI. Verify the exact LangGraph APIs against the installed version rather than copying obsolete examples.

---

# 7. Chat interface and user experience

Build a polished, responsive web application with a clean data-workbench aesthetic.

### Navigation

- Dashboard.
- New Cleaning Run.
- Datasets and History.
- Benchmarks.
- Reports.
- Settings.

### Initial chat state

Display:

“Upload your dataset and describe how you would like it standardized or cleaned.”

Provide an upload area, a natural-language input, an optional sample-dataset button, and clear controls for automatic versus confirmation mode.

### Live agent trace

Show named activity entries such as:

- Profiler: identified column types and quality issues.
- Annotator: assigned types and confidence scores.
- Planner: prepared the transformation plan.
- Programmer: selected approved cleaning operations.
- Executor: executed the operation.
- Verifier: checked results and flagged issues.
- Preprocessor: applied configured cleaning policies.
- EDA: generated charts and statistics.

Display per-column progress, elapsed time, retry count, success/failure state and relevant error messages.

Do not fake live activity. The interface must reflect actual backend events.

### Result view

After completion, show:

- Original and cleaned dataset previews.
- Changed-cell highlighting.
- Before-and-after data-quality metrics.
- Processing summary.
- Standardization and preprocessing logs.
- Flagged and unresolved values.
- Interactive chart tabs.
- Benchmark results when available.
- Report and dataset export controls.

### Follow-up chat

Support requests such as:

- “Make dates DD/MM/YYYY.”
- “Explain why this column was flagged.”
- “Show the distribution of price.”
- “Detect duplicates using customer email.”
- “Use median imputation for the selected numerical columns.”
- “Undo the last preprocessing operation.”
- “Run the benchmark.”
- “Generate the report.”

The chat router must use structured intents and validated arguments. Unsupported requests should receive a clear explanation instead of crashing or silently applying unrelated transformations.

---

# 8. Interactive EDA dashboard

Compute all chart data using deterministic code. The LLM may explain the resulting statistics but must not invent them.

Implement these visualizations where the dataset supports them:

1. Missing values by column, before and after.
2. Valid-value rates by column.
3. Column-type distribution.
4. Numerical histograms.
5. Box plots with potential outliers.
6. Correlation heatmap.
7. Top-k categorical distributions.
8. Date/time trends grouped by interval.
9. Standardization success and failure rates.
10. Processing time per agent or stage.
11. Benchmark accuracy, time and cost comparisons.
12. Duplicate and row counts before and after.
13. Numerical summary statistics.
14. Data-quality indicators by column.

Handle empty columns, high-cardinality categories, large datasets, invalid dates and datasets with no numeric columns gracefully.

### Data-quality score

If implementing a composite score, document its formula and weights.

Separate at least these dimensions:

- Completeness.
- Validity.
- Consistency.
- Uniqueness.

Do not label an arbitrary score as an industry standard. Explain that different use cases may require different weighting and that quality improvements must not conceal information loss.

---

# 9. Narrated insights

Generate short explanations based on computed statistics.

Examples include:

- Which columns contain the most missing values.
- Which formats were inconsistent.
- Which transformations made the largest changes.
- Which distributions or correlations merit attention.
- Which data-quality issues remain unresolved.

Pass the narrator a structured statistics object, not an unrestricted copy of the full dataset.

Validate generated numerical claims against the computed statistics. If a claim cannot be verified, omit it or clearly mark it as an interpretation.

Distinguish statistical observations from causal conclusions. Do not claim that a correlation proves causation.

---

# 10. Benchmarking and scientific evaluation

Implement an optional comparison between:

**A. AgentClean:** multi-agent planning, approved transformations, validation and bounded retries.

**B. Direct LLM baseline:** one LLM-based cleaning workflow without multi-agent orchestration, using the same model where possible.

Use equivalent source data, target requirements, output scope and evaluation rules. Account for the fact that chunking, tool access and output constraints can affect the comparison.

### Metrics

- Cell-level matching rate.
- Per-column standardization accuracy.
- Preprocessing correctness against known expected results.
- Invalid values remaining.
- Unintended data changes.
- Row and column preservation.
- End-to-end latency.
- LLM calls and token usage.
- API cost when pricing data is available.
- Retry count.
- Execution failure rate.
- Percentage of unresolved issues.

Use a clearly defined formula:

`Cell accuracy = correctly transformed cells / eligible ground-truth cells`

Specify how null values, unchanged cells, invalid inputs and intentionally dropped rows are evaluated. Treat null as equal to null only when that behavior is appropriate to the test definition.

For preprocessing, evaluate the intended operation and its expected output, not only whether two final tables look similar.

### Evaluation datasets

- A small built-in messy dataset with known expected output.
- A deterministic synthetic-data generator that creates controlled formatting inconsistencies and data-quality defects.
- Additional real datasets, including the Flights dataset referenced by the research paper, if legally accessible and compatible with the evaluation schema.

Do not assume the paper's dataset is bundled with the project. Document its source and acquisition procedure.

Run multiple datasets and repeated trials. Record seeds, model identifiers, prompts, configurations, dependency versions and timestamps.

Never hardcode accuracy, speed improvements, token counts or cost savings. If ground truth or provider pricing is unavailable, mark the metric as unavailable rather than fabricate a value.

The benchmark must support an honest outcome in which the baseline wins on some metrics.

---

# 11. Cleaning function contract

Create a reusable registry with explicit allowed arguments.

Suggested interface:

`clean_type(df, column_name, target_format=None, **options) -> CleanResult`

Suggested result structure:

- Transformed DataFrame or Series.
- Validity mask.
- Changed-value mask.
- Invalid-value mask.
- Statistics.
- Structured warnings.
- Operation metadata.

All operations must preserve row alignment unless row removal is explicitly requested.

Test every registered function against:

- Valid values.
- Invalid values.
- Missing values.
- Mixed types.
- Empty columns.
- Unexpected whitespace and casing.
- Ambiguous dates.
- Locale-specific formats.
- Repeated execution.
- Regression fixtures.

For example, ambiguous strings such as `2:30pDec 27` should be flagged if the intended interpretation cannot be established reliably. Landline formats such as `(022) 2345-6789` must be handled according to the configured regional policy, not by blindly applying mobile-number rules.

Keep transformation functions independent of the UI and LLM provider.

---

# 12. File safety, privacy and data integrity

Treat uploaded files, cell values and user-provided instructions as untrusted input.

Implement:

- File-extension and content validation.
- File-size, row-count and column-count limits.
- Safe filename handling.
- Run-specific storage locations.
- Protection against path traversal.
- Safe handling of spreadsheet formulas during export.
- Explicit treatment of macro-enabled or unsupported formats.
- Timeouts and resource limits.
- Parameter validation and strict operation whitelisting.
- Secret redaction in logs.
- Clear cleanup and retention policies.
- No external network calls from data transformation functions.
- No execution of instructions found inside dataset cells.
- Preservation of the original uploaded file.
- Reversible operations where feasible.
- Safe failure behavior when validation fails.

Never execute arbitrary LLM-generated Python directly in the application process.

For large datasets, use bounded sampling for annotation and profiling where appropriate, but calculate final metrics over the required complete dataset when feasible. Clearly indicate when statistics are sample-based.

---

# 13. Reporting and exports

Generate a standalone HTML report and a PDF report where the runtime supports reliable PDF generation.

The report should include:

1. Executive summary.
2. Dataset overview.
3. Data-quality profile before and after.
4. Column annotation results.
5. Processing plan.
6. Column-by-column transformation log.
7. Missing-value and duplicate handling.
8. Outlier flags and treatment.
9. Verification results and unresolved issues.
10. EDA charts and narrated insights.
11. Benchmark results.
12. Timing, token usage and cost breakdown.
13. Model and dependency versions.
14. Exact transformation configuration and evaluation seeds.
15. Limitations and reproducibility instructions.

Do not omit unresolved problems merely to make the report look successful.

Provide CSV and Excel exports when supported. Avoid overwriting the source file. Preserve appropriate data types and document any limitations of the export format.

---

# 14. Persistence, API and observability

Persist run metadata, status, timestamps, configuration, operation logs and evaluation results.

Suggested API endpoints:

- `POST /api/runs` — create a run and upload a dataset.
- `GET /api/runs/{run_id}` — retrieve run status and metadata.
- `GET /api/runs/{run_id}/events` — stream processing events using SSE.
- `POST /api/runs/{run_id}/messages` — submit follow-up chat instructions.
- `GET /api/runs/{run_id}/dataset` — retrieve the current dataset preview.
- `GET /api/runs/{run_id}/charts` — retrieve EDA results.
- `GET /api/runs/{run_id}/report` — generate or retrieve a report.
- `GET /api/runs/{run_id}/export` — download the processed dataset.
- `POST /api/benchmarks` — run a benchmark.
- `GET /api/health` — health check.

Validate all inputs and run identifiers. Do not expose internal filesystem paths or unrestricted exception tracebacks through public endpoints.

Record structured logs for each run, including stage, duration, status, retry count and safe error codes.

Keep provider-specific usage data separate from estimated token costs. If a provider does not supply a metric, mark it as unavailable.

---

# 15. Repository structure

Use a modular layout similar to:

agentclean/
  backend/
    app/
      main.py
      api/
      core/
      models/
      services/
      graph/
        state.py
        build_graph.py
        router.py
        nodes/
      cleaning_layer/
        registry.py
        base.py
      preprocessing/
      validation/
      evaluation/
      reporting/
      storage/
    tests/
    pyproject.toml
  frontend/
    app/
    components/
    features/
    lib/
    tests/
    package.json
  data/
    sample_messy.csv
    sample_ground_truth.csv
  runs/
  docs/
    architecture.md
    methodology.md
    evaluation.md
    api.md
  .env.example
  .gitignore
  README.md

Adapt the structure to the existing repository rather than replacing working code without reason.

Never commit `.env`, API keys, private datasets, temporary run files or generated reports containing sensitive information.

---

# 16. Required test coverage

Create automated tests for:

- Every cleaning function.
- Every preprocessing policy.
- Missing and malformed inputs.
- Type annotation schema validation.
- Processing plan validation.
- Retry limits and recovery.
- Validation failures and rollback.
- Data integrity and row alignment.
- Ground-truth metrics.
- MockLLM workflows.
- API request validation.
- SSE event delivery.
- Dataset exports.
- Report generation.
- UI loading, success and error states.

Use deterministic fixtures and seeds. Tests must not require paid API access or internet connectivity.

Add integration tests that exercise the complete upload-to-export workflow.

Do not proceed to the next major implementation stage while the current stage has failing required tests. If a failure depends on an unavailable service, identify the dependency and provide an offline test alternative.

---

# 17. Implementation stages

Build incrementally. At each stage, provide a working demonstration, run the relevant tests and update the documentation.

### Stage 1 — Repository inspection and foundation

Inspect the project. Report the existing stack and files. Set up configuration, logging, data models, workspace handling and MockLLM. Confirm the application starts.

### Stage 2 — Cleaning layer

Implement the result contract, registry and initial deterministic standardizers. Add comprehensive unit and regression tests.

### Stage 3 — Profiling and annotation

Implement file ingestion, data profiling, column annotation and low-confidence review.

### Stage 4 — Agent graph and retry workflow

Implement the processing planner, approved-function programmer, executor, verifier, bounded retry loop and stage timing.

### Stage 5 — Preprocessing

Add missing-value handling, duplicate detection, outlier flags, type corrections and category/text/date operations. Implement logs and rollback.

### Stage 6 — User interface

Build upload, conversational interaction, live agent trace, column progress, previews, changed-cell highlighting and result cards.

### Stage 7 — EDA and narration

Implement supported charts, data-quality metrics, deterministic statistics and validated narrated insights.

### Stage 8 — Benchmarking

Implement the direct-LLM baseline, ground-truth evaluator, synthetic-data generator, repeated trials and benchmark dashboard.

### Stage 9 — Reports and follow-up chat

Implement HTML/PDF reports, export workflows, follow-up intent routing and human confirmation for ambiguous operations.

### Stage 10 — Hardening and delivery

Run integration tests, fix errors, document limitations, verify environment setup, prepare sample data, and produce a reproducible demo.

The first demonstrable milestone should include upload, profiling, a tested standardization function, before-and-after preview and export. The complete evaluation and reporting system can follow.

---

# 18. Definition of done

The project is complete only when:

- The application starts using documented commands.
- A user can upload a supported dataset and see a preview.
- Profiling results are calculated from actual data.
- Standardization uses tested, deterministic functions.
- Natural-language requirements become validated processing plans.
- The multi-agent workflow reports actual progress.
- Failed transformations receive bounded retries.
- Original data remains recoverable.
- Preprocessing is configurable and auditable.
- The EDA dashboard displays real computed statistics.
- The user can download the processed dataset.
- Benchmark metrics are based on reproducible evaluation runs.
- Mock mode works without API credentials.
- Tests pass for the implemented functionality.
- Security limitations and supported file sizes are documented.
- No fake results, placeholder success messages or fabricated benchmark values remain.

---

# 19. How to work with me

Follow these instructions throughout implementation:

1. Inspect the repository before modifying files.
2. Identify existing working code and preserve it where possible.
3. Provide a concise implementation plan based on the actual repository.
4. Implement the first meaningful milestone immediately; do not stop at a plan.
5. Work in small, independently testable changes.
6. Run the relevant tests and fix errors before moving forward.
7. Use current, compatible library APIs and verify them against installed versions.
8. Avoid unnecessary dependencies and speculative features.
9. Clearly distinguish implemented features from planned or incomplete ones.
10. Never claim tests passed unless they were actually executed.
11. Keep documentation, `.env.example`, and setup instructions synchronized with the code.
12. At the end of each stage, summarize files changed, tests executed, results, known limitations and the next stage.

**Start now:** inspect the existing repository, determine the current implementation state, and begin Stage 1. Do not generate another high-level proposal in place of implementation. If you encounter an environment limitation, explain it precisely and continue with the parts that can be completed and verified.