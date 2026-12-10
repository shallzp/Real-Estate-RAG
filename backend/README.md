# Real Estate Rental Listings RAG API

A modular FastAPI service for validating rental-listing CSV files, indexing their records in persistent ChromaDB, searching with Sentence Transformers, and producing cited answers through a configurable LLM provider (Groq by default).

## Dataset schema and interpretation

The supplied CSV columns are the source of truth. They are retained with normalized snake_case names; the backend does not map them to generic `city`, `state`, `area_sqft`, `bhk`, or sale-price fields.

| CSV field | Cleaned type | Meaning |
|---|---|---|
| `type` | nullable string/category | Listing/property type |
| `bedrooms` | nullable integer | Bedroom count |
| `bathrooms` | nullable integer | Bathroom count |
| `price` | nullable number | Rental listing price; currency and billing period are not inferred |
| `listing_update_date` | nullable timezone-aware datetime | Parsed and normalized to UTC |
| `property_type_full_description` | nullable string | Source description |
| `flood_risk` | nullable string/category | Source risk value; missing is unknown, not low |
| `is_new_home` | nullable boolean | New-home flag |
| `laua` | nullable string | Local Authority District code; never parsed as a number |
| `crime_score_weight` | nullable number | Source score; missing is unknown and does not imply safety |
| `address` | nullable string | Source location/area |

`type`, `price`, and `address` are required by default. Change `RENTAL_REQUIRED_COLUMNS` to configure the required set; other columns can remain missing. An available `property_id` CSV column is detected automatically. For a differently named source identifier, configure `PROPERTY_ID_COLUMN`. If there is no source identifier, an internal `rec_<sha256>` reference is generated from normalized record content; it is not an original CSV field or a globally durable listing identity. Its value changes when any source field changes. Exact duplicate identifiers or content are reported as invalid rather than silently indexed.

Column names are normalized to snake_case. Type/risk/address text is whitespace-normalized and title-cased, `laua` is uppercased, numeric fields are parsed (including thousands separators), booleans accept common true/false forms, and timestamps are parsed with UTC normalization. Naive timestamps are treated as UTC. Empty values and markers such as `NULL`, `None`, `NaN`, `NA`, and `N/A` become null. Invalid non-empty values are reported with row/column and rejection reason. Optional missing values do not invalidate a row.

## Technology

| Area | Technology |
|---|---|
| API and schemas | FastAPI, Pydantic |
| CSV processing | Pandas |
| Embeddings | Sentence Transformers (`sentence-transformers/all-MiniLM-L6-v2` by default) |
| Persistent vector store | ChromaDB |
| LLM | Groq API by default; provider/model configurable |
| Tests | Pytest, FastAPI TestClient |

No LangChain or LlamaIndex is used.

## Installation and run

From the repository root:

### Windows PowerShell

```powershell
cd backend
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
```

### macOS or Linux

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip install -r requirements-dev.txt
cp .env.example .env
```

Set `GROQ_API_KEY` in the local `.env` only if you want to use Groq. Never commit `.env` or put the key in frontend code. Start the server from `backend/`:

```bash
uvicorn app.main:app --reload
```

The API is available at `http://127.0.0.1:8000`; Swagger UI is at `/docs` and OpenAPI JSON at `/openapi.json`. The Sentence Transformer is loaded lazily and may download model weights on its first embedding request.

## Configuration

Copy `.env.example` to `.env`. Relative paths are resolved from the backend process working directory; production deployments should use explicit writable paths.

| Variable | Purpose | Default |
|---|---|---|
| `APP_NAME` | FastAPI title | `Real Estate Property Data RAG API` |
| `ENVIRONMENT` | `development`, `test`, or `production` | `development` |
| `API_V1_PREFIX` | Versioned API prefix | `/api/v1` |
| `FRONTEND_URL` | Allowed Next.js CORS origin | `http://localhost:3000` |
| `LOG_LEVEL` | Server log level | `INFO` |
| `MAX_UPLOAD_SIZE_MB` | Maximum upload size | `10` |
| `DATA_DIRECTORY` | Managed uploads and processed artifacts | `../data` |
| `RENTAL_REQUIRED_COLUMNS` | Comma-separated required CSV fields | `type,price,address` |
| `PROPERTY_ID_COLUMN` | Optional nonstandard source ID column | empty |
| `EMBEDDING_MODEL_NAME` | Shared document/query embedding model | `sentence-transformers/all-MiniLM-L6-v2` |
| `EMBEDDING_BATCH_SIZE` | Texts encoded per batch | `32` |
| `EMBEDDING_NORMALIZE_EMBEDDINGS` | Normalize vectors | `true` |
| `CHROMA_PERSIST_DIRECTORY` | Persistent ChromaDB path | `../data/chroma` |
| `CHROMA_COLLECTION_NAME` | Shared collection name | `real_estate_properties` |
| `CHROMA_BATCH_SIZE` | ChromaDB write batch size | `100` |
| `RETRIEVAL_DEFAULT_TOP_K` | Default result count | `5` |
| `RETRIEVAL_MAX_TOP_K` | Maximum allowed result count | `50` |
| `LLM_PROVIDER` | LLM provider | `groq` |
| `LLM_MODEL_NAME` | Provider model | `llama-3.3-70b-versatile` |
| `GROQ_API_KEY` | Private Groq credential | unset |
| `LLM_TIMEOUT_SECONDS` | LLM request timeout | `30` |
| `LLM_MAX_CONTEXT_CHARS` | Maximum serialized retrieval context | `12000` |
| `LLM_MAX_OUTPUT_TOKENS` | Response token limit | `800` |
| `LLM_TEMPERATURE` | Generation temperature | `0.2` |

## API

All endpoints are under `/api/v1`; use Swagger UI for interactive schemas and error response details.

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/health` | Health status |
| `POST` | `/ingestion/upload` | Validate and ingest a CSV file |
| `GET` | `/datasets?page=1&page_size=20` | Paginated dataset list |
| `GET` | `/datasets/{dataset_id}` | Dataset counts and vector statistics |
| `DELETE` | `/datasets/{dataset_id}` | Remove its vectors and managed files |
| `POST` | `/chat/query` | Dataset-scoped retrieval and cited RAG answer |
| `GET` | `/properties?dataset_id=...` | Paginated exact metadata search |
| `GET` | `/properties/{property_id}?dataset_id=...` | Retrieve one source record |

### Upload

Send `multipart/form-data` with a `file` field. Only UTF-8 `.csv` uploads are accepted. The response includes dataset ID, total/accepted/rejected/duplicate counts, validation issues, and status. Missing required columns return `422`; malformed rows are retained in the report, and valid rows can still be indexed.

Example:

```powershell
curl.exe -X POST http://127.0.0.1:8000/api/v1/ingestion/upload `
  -F "file=@rentals.csv"
```

An exact repeat upload using the same filename, bytes, and relevant configuration has the same deterministic dataset ID and upserts the same vector IDs instead of duplicating them. Different bytes or filename produce a different dataset ID.

### Dataset listing and deletion

`GET /datasets` accepts `page` (default `1`) and `page_size` (default `20`, maximum `100`). Dataset details include validation counts and current vector count. Delete removes only the target dataset's ChromaDB records and its managed source/processed files.

### Chat

`POST /chat/query` accepts the original question, a UUID `dataset_id`, optional `top_k`, and optional metadata filters:

```json
{
  "question": "Find two-bedroom apartments in Guildford under 3000.",
  "dataset_id": "4c5265d7-1c0c-4911-9ed1-97b9de294375",
  "top_k": 5,
  "filters": {
    "type": "Apartment",
    "address": "Guildford",
    "min_bedrooms": 2,
    "max_bedrooms": 2,
    "max_price": 3000
  }
}
```

The JSON response contains `answer`, trusted `sources`, `retrieved_count`, and a status (`success`, `insufficient_information`, `insufficient_context`, or `invalid_citations`). Source metadata is attached by the backend from ChromaDB; the LLM cannot create source records or validate its own IDs. Prices are not labeled with a currency or billing period unless the source data explicitly establishes one.

### Property search

`GET /properties` requires `dataset_id`, supports `page` and `page_size`, and accepts:

| Query parameter | Meaning |
|---|---|
| `type` | Exact normalized property type |
| `min_bedrooms`, `max_bedrooms` | Inclusive bedroom range |
| `min_bathrooms`, `max_bathrooms` | Inclusive bathroom range |
| `min_price`, `max_price` | Inclusive source price range |
| `flood_risk` | Exact source category; no inferred risk |
| `is_new_home` | Exact boolean |
| `laua` | Exact local authority code |
| `min_crime_score_weight`, `max_crime_score_weight` | Inclusive numeric range |
| `address` | Exact normalized location/area |

Exact categorical and numeric filters are applied by ChromaDB metadata, separately from semantic ranking. Missing metadata is omitted from ChromaDB and does not match a range or category condition. Unsupported filters and invalid ranges return a validation error. Results include `property_id`, `dataset_id`, actual schema fields when available, original document content, and metadata. `property_id` may be a source identifier or the documented internal record hash.

`GET /properties/{property_id}` accepts an optional `dataset_id`. If the identifier appears in multiple datasets, omitting `dataset_id` returns `409`.

### API errors and frontend use

The API uses `422` for invalid input, `404` for missing datasets/properties, `409` for ambiguous property IDs, `413` for oversized files, `415` for unsupported uploads, `429` for provider rate limits, `502` for provider errors, `503` for unavailable dependencies, and `504` for timeouts. Error details use a JSON `detail` object with a stable `code` and user-safe `message`.

Set `FRONTEND_URL` to the frontend's exact origin. In Next.js, configure a public API base URL such as `NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000/api/v1`. Upload with `FormData`; send chat as JSON and property filters as query parameters. Use the returned `dataset_id` for all later calls. The browser never needs the Groq key.

## Ingestion and stable identifiers

The ingestion sequence is **CSV → header normalization → row validation/cleaning → document building → batched embeddings → ChromaDB upsert**. Source CSVs are saved below `DATA_DIRECTORY/uploads/<dataset_id>/`; normalized rows, validation status/reasons, JSONL documents, JSONL embeddings, and a dataset manifest are saved below `DATA_DIRECTORY/processed/`. Invalid rows are reported and not embedded; no record is silently dropped.

When there is no source ID, `property_id` is an internal SHA-256 hash of normalized source field names and values. It is deterministic for unchanged record content, but changes when content changes and cannot follow a listing across edits. It is not a row number and is not represented as a source CSV column. Chroma document IDs are `<dataset_id>:<property_id>`. Duplicate generated hashes or duplicate supplied IDs are explicitly reported.

## Property document, metadata, and vector storage

Each accepted input row produces one readable document. Example cleaned record:

```json
{
  "type": "Apartment",
  "bedrooms": 2,
  "bathrooms": 2,
  "price": 2500,
  "listing_update_date": "2025-09-04T12:51:36+00:00",
  "property_type_full_description": "2 bedroom apartment",
  "flood_risk": null,
  "is_new_home": false,
  "laua": "E07000209",
  "crime_score_weight": 1,
  "address": "Guildford"
}
```

Example document text:

```text
Property Type: Apartment
Bedrooms: 2
Bathrooms: 2
Rental Price: 2500
Last Listing Update: 2025-09-04 12:51:36 UTC
Property Description: 2 bedroom apartment
Flood Risk: Not available
New Home: No
Local Authority Code: E07000209
Crime Score Weight: 1
Location: Guildford
```

Example ChromaDB metadata (the internal record reference is illustrative):

```json
{
  "property_id": "rec_<sha256>",
  "dataset_id": "4c5265d7-1c0c-4911-9ed1-97b9de294375",
  "type": "Apartment",
  "bedrooms": 2,
  "bathrooms": 2,
  "price": 2500,
  "listing_update_date": "2025-09-04T12:51:36+00:00",
  "property_type_full_description": "2 bedroom apartment",
  "is_new_home": false,
  "laua": "E07000209",
  "crime_score_weight": 1,
  "address": "Guildford"
}
```

Missing fields appear as `Not available` in the text but are omitted from Chroma metadata because ChromaDB does not accept null metadata values. The same Sentence Transformer model and preprocessing are used for documents and queries. The vector store uses one shared persistent collection, with every query and deletion constrained by `dataset_id`. Reprocessing identical document IDs uses upsert. Vector distance ranks embedding similarity; it does not guarantee factual relevance.

## Retrieval, RAG, and citations

`app/retrieval/retriever.py` embeds a query and performs dataset-scoped semantic search; `app/retrieval/filters.py` independently builds exact metadata constraints. The RAG chain builds bounded context from retrieved documents and sends that context and the user's question to the configured LLM. If retrieval is empty, the LLM is not called and the response says no matching records were found.

The prompt directs the LLM to use only retrieved records, disclose unavailable fields, avoid inventing details or risk assessments, and cite sources. It returns one-based source positions rather than trusted source objects. `app/rag/response_formatter.py` validates citation positions and attaches actual property IDs and metadata from retrieval. Citation presence and vector similarity do not prove that every generated claim is entailed; the system does not promise complete listing coverage or perfect accuracy.

## Testing and evaluation

Run from `backend/`:

```bash
python -m pytest -q
python -m pytest tests/test_rag_evaluation.py -q -s
python -m compileall -q app tests
python -m pip check
```

Tests cover the supplied rental schema, null/value cleanup, date and numeric parsing, configurable required fields, stable IDs and duplicate handling, document/metadata creation, embeddings, persistent ChromaDB, exact filters, retrieval, prompt/context building, citation validation, API workflows, and error handling. The integration evaluation uses local embeddings and ChromaDB plus a deterministic LLM stub; it never sends the evaluation data to Groq.

`evaluation/cases.json` is a small synthetic dataset with predefined internal record IDs, answerable queries, expected facts, and an unsupported query. Evaluation metrics are limited to that small set and should not be read as production-quality evidence. Live Groq response quality and latency require separate testing with approved data and credentials.

Latest local evaluation run (2026-12-10, three answerable cases, `k=2`):

| Measure | Observed |
|---|---:|
| Precision@2 | 0.500 |
| Recall@2 | 1.000 |
| Hit rate@2 | 1.000 |
| MRR@2 | 1.000 |
| Expected-fact retrieval coverage | 1.000 |
| Citation validity in deterministic-stub workflow | 1.000 |
| Stub answer fact matches its cited source context | 1.000 |
| Unsupported query returned insufficient-information without LLM call | 1/1 |
| Fabricated citation rejected | 1/1 |

The local run's cold upload took about 23.5 seconds, including model initialization. Warm chat requests using the deterministic LLM stub took about 35–55 ms. These measurements are from a three-record local test, exclude real Groq/network latency, and are not production benchmarks. This synthetic evaluation does not establish live-model faithfulness or production retrieval quality.

## Architecture

```mermaid
flowchart LR
    FE[Next.js frontend] --> API[FastAPI v1]
    API --> ING[CSV validation and normalization]
    ING --> DOC[Property document builder]
    DOC --> EMB[Sentence Transformer]
    EMB --> VS[(Persistent ChromaDB)]
    API --> RET[Dataset-scoped retrieval]
    RET --> EMB
    RET --> VS
    RET --> CTX[Bounded prompt context]
    CTX --> LLM[Configured LLM provider]
    LLM --> CITE[Trusted citation formatting]
    CITE --> API
    API --> FE
```

Key modules: `app/api/v1/` contains routes, `app/schemas/` request/response types, `app/services/` ingestion/dataset/property/chat logic, `app/ingestion/` cleaning and document building, `app/embeddings/` model reuse and encoding, `app/vectorstore/` persistence, `app/retrieval/` search/filtering, `app/llm/` provider client, and `app/rag/` prompt/chain/citation logic. `tests/` and `evaluation/` contain automated validation and the synthetic evaluation case.

## Security and deployment readiness

Uploads are size-limited, UTF-8 checked, constrained to `.csv`, and saved using a sanitized basename under dataset-specific managed paths. Dependency errors returned to clients do not expose internal paths. Environment files, caches, virtual environments, and runtime data are excluded from version control. The API has no built-in authentication or per-user authorization: dataset IDs provide data scoping, not access control. Do not expose it directly to the public internet; use an authenticated gateway and enforce user-level dataset permissions, quotas, and request rate limits.

For deployment, set `ENVIRONMENT=production`, configure exact CORS origins, provide secrets through the platform secret manager, use persistent writable storage for `DATA_DIRECTORY` and `CHROMA_PERSIST_DIRECTORY`, and serve behind HTTPS. Start with one Uvicorn worker because the embedding model and local ChromaDB are process-local. Health checks can use `/api/v1/health`. Multi-instance coordination/shared vector storage has not been implemented or evaluated.
