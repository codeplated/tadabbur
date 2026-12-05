# Tadabbur RAG service

Ask a question about the Quran in English and get an answer that cites the ayaat it comes from. Every citation opens the ayah's page on the Tadabbur site.

This folder is a copy of [myRAG](https://github.com/codeplated/myRAG), adapted to the Tadabbur corpus. myRAG itself is unchanged. What changed in the copy:

- **Corpus.** It reads the ayah notes in `../content/The Quran/` instead of PDFs. There is no upload.
- **Chunk.** One chunk is one ayah: its English translation (Sahih International), with the surah's name in front for the embedding and the keyword index. Arabic, Urdu and tafsir are not loaded yet.
- **Theme tags stay out of the searched text.** The test set will be built from them, and searchable tags would let keyword search find the answers by their labels.
- **Citations.** A source is an ayah reference (2:255) with a link to its page on the site. The ayah text shown under the answer comes from the database, never from the model.
- **Ingest is incremental.** Each row stores a hash of its text and of the embedding model. A second run embeds only ayaat that changed and deletes ayaat that are gone.
- **Schema.** One `chunks` table with `source`, `lang`, `surah`, `ayah` and `part`, so other translations, Urdu and tafsir fit later without a new table.
- **Its own database.** Container `tadabbur-rag-db` on port 5433, database `tadabbur_rag`. myRAG's database on 5432 is not touched.

Search, reranking, prompting, streaming and the three model providers are myRAG's code.

## How it fits the site

```mermaid
flowchart LR
    subgraph Quartz["Quartz site (static)"]
        MENU["Menu link: Ask a question"]
        AYAH["Ayah page /the-quran/2---the-cow/2_255"]
    end
    subgraph Service["rag-service (FastAPI)"]
        PAGE["Question page"]
        API["/query/stream"]
    end
    CONTENT[("content/The Quran/*.md")] -- ingest --> DB[("Postgres + pgvector")]
    OLLAMA["Ollama: bge-m3, qwen3:8b"]
    MENU -- new tab --> PAGE
    PAGE --> API
    API --> DB
    API --> OLLAMA
    PAGE -- citation, new tab --> AYAH
```

The site and the service share the content folder and nothing else. The site stays a static build; the service is a separate process with its own database.

## Run it locally

You need Docker, [Ollama](https://ollama.com) with `bge-m3` and `qwen3:8b`, and Python 3.10 or newer.

```bash
cd rag-service
python -m venv .venv && source .venv/bin/activate
make install                  # app and development tools
make db                       # Postgres with pgvector on port 5433
make ingest                   # embeds the 6,236 ayaat once
make run                      # http://localhost:8000
```

In a second terminal, from the Quartz folder:

```bash
npm run dev:ask               # the site on http://localhost:8080, with the "Ask a question" link in the menu
```

`npm run dev` builds the site without the link, as the deploy does.

Run `make help` to see all commands.

## Tests

```bash
make test        # unit tests: no database, no network
make lint
docker compose exec db createdb -U postgres rag_test
RAG_TEST_DATABASE=1 PGPORT=5433 pytest -m integration    # against the real database
```

## Configuration

All settings are environment variables with working defaults. The full list with comments is in [.env.example](.env.example). The ones specific to Tadabbur:

| Setting | Default | Meaning |
|---|---|---|
| `CONTENT_DIR` | `../content` | The Quartz content folder |
| `SITE_URL` | `http://localhost:8080` | Where the site runs; sources link to it |
| `PGPORT` / `PGDATABASE` | `5433` / `tadabbur_rag` | The service's own database |

## Not done yet

- A test set from the theme tags, and measured hit rate and MRR.
- Urdu, Arabic and tafsir.
- Anything public. The live site has no link to this service.
