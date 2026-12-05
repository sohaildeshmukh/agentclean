# LLM-assisted planning

The run workspace now offers Rule-based settings and LLM-assisted plan (OpenAI).

## Configure in VS Code

1. Open C:\ai agent clean 1.0.
2. Open the existing root .env file.
3. Add or update these entries using your own provider credentials and available model:

```dotenv
AGENTCLEAN_ENABLE_LLM_PLANNER=true
OPENAI_API_KEY=your_private_api_key
AGENTCLEAN_PLANNER_MODEL=your_model_identifier
```

Choose a Chat Completions model supporting JSON object output. OPENAI_MODEL is used if the planner model is blank. Leave AGENTCLEAN_PROVIDER=mock because column annotation continues to use deterministic rules.

Optional cost estimates use OPENAI_INPUT_COST_PER_MILLION and OPENAI_OUTPUT_COST_PER_MILLION. Set rates for the selected model. Missing prices or token metadata display as unavailable.

4. In PowerShell run .\stop.ps1 and then .\start.ps1.
5. Open http://127.0.0.1:3000/dashboard.
6. Upload a dataset and open Review & plan.
7. Select LLM-assisted plan (OpenAI).
8. Enter a request such as "Format joined as DD/MM/YYYY and flag unusual prices."
9. Acknowledge uncertain columns when using confirmation mode.
10. Select Review processing plan, inspect target columns, parameters, scope and review notes, then approve.
11. Inspect Results and Report. Open Analysis -> Distributions to review outliers.

## Behavior

The provider receives requirements, column names, types, missing/unique counts, selected settings and registry schemas. Uploaded cell values are omitted. Requirements and column names may themselves contain sensitive information, so review these before using the provider.

The server validates provider JSON against typed models and the function registry. Execution uses the stored approved operations. Changing settings or requirements requires a fresh plan. Approval is mandatory for model plans, including automatic workflow mode. A successful run consumes the proposal. An application restart or cache eviction requires regenerating an unexecuted proposal.

Saved reports include the approved operations, model, prompt version, planning duration, review notes and available usage/cost. Planning duration and execution duration are reported separately. Planning usage describes the proposal used for that run, not an account-wide billing ledger.

The model can misunderstand a valid request. Review the proposed scope, especially whole-dataset missing-value handling, duplicate removal and outlier capping. Column-specific missing imputation is currently unsupported by the registry and should be reported for review. Model annotation, narration and general chat execution remain future work.

## Validation and limits

Offline tests exercise provider response parsing, approval enforcement, streamed execution, exports, persistence and provider failures. The local .env had no OpenAI key or configured model during implementation, so no live provider request was performed.

The existing Next.js dependency advisory remains outstanding. This planner milestone does not include public deployment or persistent workflow resume.


Verification on 22 November 2026: 137 offline backend tests passed. Frontend TypeScript and production build passed. Live OpenAI verification awaits credentials.
