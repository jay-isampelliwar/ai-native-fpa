# Searchable Documents (RAG)

## Goal

- Policies and agreements are not rows. They are long text.
- We keep their text in chunks, with vectors, so chat can search them.
- Example: "What is the prepayment charge on my HDFC loan?"

## Routing

Fixed rules decide the flow. No model. Same file, same answer.

- Spreadsheets and CSV files always go to the normal import.
- Only pictures (photo, scanned PDF): not sure, so chat asks the user.
- Policy words like "borrower", "sum assured", "hereinafter" mean a policy.
- Statement words plus lines with a date and an amount mean a statement.
- Anything else: not sure, so chat asks the user.
- The user's answer is saved as `route_choice` and wins every time.

Code: `backend/app/features/documents/routing.py`

## Flow

1. Upload checks size, type and hash. Same file returns the old upload.
2. Rules pick the route. Not sure gives `needs_route`.
3. A policy needs the user's OK first (`needs_consent`), since text goes to OpenAI.
4. The API cuts text pages into chunks and sets `indexing`.
5. An outbox event goes to the `ai-native-fpa:documents` Redis stream.
6. The document worker reads picture pages with the model.
7. The model names the type and issuer, and copies key facts with pages.
8. Every chunk is embedded with `text-embedding-3-small`.
9. Same type and issuer as an older file? Chat asks: replace or keep both.
10. Status becomes `indexed`. Chat can search it.

## Chunking

- Split by headings first: "Section 7", "7.2 Prepayment", "SCHEDULE OF CHARGES".
- The heading path carries across pages.
- About 450 tokens per chunk, never over about 600.
- About 60 tokens of overlap inside one section.
- A table is its own chunk. A very long table repeats its header row.
- Each chunk starts with its heading path, so heading words are searchable.
- `section_type` is set by fixed words: fees, interest, exclusions, claims and so on.

## Tables

| Table | Holds |
|---|---|
| `documents` | New columns: `route`, `document_type`, `issuer`, `title`, `is_latest` |
| `document_chunks` | Chunk text, page range, heading, filters, `embedding vector(1536)`, `search_vector` |
| `document_facts` | Key facts: name, label, value as printed, number, unit, page |

Indexes on `document_chunks`:

- HNSW on `embedding` with cosine distance.
- GIN on `search_vector` for word search.
- B-tree on `(user_id, document_id)` and `(user_id, document_type)`.

Migration `0026`. It runs `CREATE EXTENSION vector`.

## Search

1. Filters first: `user_id` always, then document, type, issuer, section, latest only.
2. Meaning search: question vector against the HNSW index, top 20.
3. Word search: any word of the question, against `search_vector`, top 20.
4. Merge both lists with reciprocal rank fusion (k = 60). Keep top 5.
5. No chunk close enough in meaning means "not found in your document".
6. No re-ranking for now.

Code: `backend/app/features/knowledge/search.py`

## Chat tools

| Tool | Does |
|---|---|
| `list_saved_documents` | Searchable files with type, issuer and key facts |
| `search_documents` | Hybrid search with filters, returns passages with page and heading |
| `set_document_kind` | Saves the user's answer: records or policy |
| `answer_document_version` | Replace the older copy (approval card) or keep both |

## Running it

- Local Postgres must use the `pgvector/pgvector:pg17` image.
- Neon supports `CREATE EXTENSION vector`.
- The `document-worker` service runs `python -m app.features.knowledge.worker`.
- It needs the uploads folder, for picture pages.

## Code

- Backend: `backend/app/features/knowledge/`, `backend/app/features/documents/routing.py`
- Chat tools: `backend/app/agent/tools/knowledge.py`
- Frontend: `frontend/components/imports/ImportPanel.tsx`
- Tests: `backend/tests/knowledge/`
