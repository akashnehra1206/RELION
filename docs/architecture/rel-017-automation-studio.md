# REL-017: Automation Studio

## Objective

Automation Studio helps QA engineers turn a natural-language test scenario into a framework-aware automation draft. It is an engineering assistant, not an autonomous repository writer or a generic code completion box.

## First vertical slice

The initial slice exposes `POST /api/v1/automation-studio/generate` for three framework targets:

- Playwright Test with TypeScript
- Selenium with Java
- Cypress with JavaScript

The request accepts a scenario, optional repository conventions supplied by the caller, and additional constraints. The response returns generated source, model identity, assumptions, dependencies, and review notes.

## Provider boundary

The first provider adapter uses the OpenAI Chat Completions API. The model and compatible base URL are configurable through `RELION_OPENAI_MODEL` and `RELION_OPENAI_BASE_URL`; the API key is read only from `OPENAI_API_KEY`. Tests use a fake provider response and never require a real key.

Framework guidance is kept separate from provider transport so additional models and framework profiles can be introduced without changing the API contract.

## Safety and repository boundaries

- Generated source is a draft and must be reviewed by an engineer.
- RELION does not execute generated code in this slice.
- RELION does not write or commit generated code to connected repositories.
- The service uses only scenario, constraints, and repository context explicitly supplied in the request.
- Unknown selectors, URLs, fixtures, page objects, and project-specific abstractions must be marked as TODOs or assumptions, not invented as repository facts.
- Provider output is treated as untrusted data and validated before it is returned.
- API credentials remain in environment configuration and are never included in prompts or responses.
- The generation endpoint requires the existing `RELION_GITHUB_INGESTION_KEY` header and fails closed when that key is not configured.

## Follow-on work

1. Add a Streamlit Automation Studio workspace with framework selection, scenario input, generated-code review, and download.
2. Add repository convention discovery using read-only GitHub access and explicit repository allowlists.
3. Add richer framework profiles and reusable project templates.
4. Add syntax/static validation that does not execute generated tests.
5. Add controlled export and, later, an explicit user-approved repository PR workflow.

## Out of scope

This slice does not execute generated tests, auto-commit files, change existing framework repositories, infer undocumented application locators, or claim that generated code is correct without running it in a controlled environment.
