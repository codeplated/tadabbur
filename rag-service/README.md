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

## How well the search works

`eval/questions.jsonl` has 75 questions: 40 English and 20 Urdu ones on a theme (relevant: the ayaat tagged with it), and 15 on a Quranic word (relevant: all ayaat with its lemma, from the generator's word table). Run `python -m rag_pipeline.evaluate`; add `--modes hybrid+rerank` for the reranker, which takes about two minutes.

Baseline, 2026-12-25, English ayaat only. Hit@5 / MRR@5 / precision@5:

| Search | English themes (40) | Urdu themes (20) | Words (15) | All (75) | Median s |
|---|---|---|---|---|---|
| vector | 0.97 / 0.87 / 0.63 | 0.80 / 0.72 / 0.60 | 0.47 / 0.32 / 0.15 | 0.83 / 0.72 / 0.53 | 0.20 |
| keyword | 0.75 / 0.56 / 0.36 | 0.00 / 0.00 / 0.00 | 0.20 / 0.10 / 0.09 | 0.44 / 0.32 / 0.21 | 0.01 |
| hybrid | 0.95 / 0.88 / 0.61 | 0.80 / 0.72 / 0.60 | 0.33 / 0.17 / 0.17 | 0.79 / 0.69 / 0.52 | 0.19 |
| hybrid + rerank (qwen3:8b) | 0.90 / 0.88 / 0.69 | 0.80 / 0.80 / 0.69 | 0.47 / 0.38 / 0.21 | 0.79 / 0.76 / 0.59 | 1.28 |

After the English changed to QuranEnc's edition, the same day (footnotes left out, accents folded):

| Search | English themes (40) | Urdu themes (20) | Words (15) | All (75) | Median s |
|---|---|---|---|---|---|
| vector | 0.97 / 0.91 / 0.65 | 0.95 / 0.82 / 0.65 | 0.33 / 0.28 / 0.12 | 0.84 / 0.76 / 0.54 | 0.20 |
| keyword | 0.75 / 0.61 / 0.38 | 0.00 / 0.00 / 0.00 | 0.20 / 0.10 / 0.09 | 0.44 / 0.34 / 0.22 | 0.02 |
| hybrid | 0.97 / 0.89 / 0.61 | 0.95 / 0.82 / 0.65 | 0.40 / 0.18 / 0.17 | 0.85 / 0.73 / 0.53 | 0.20 |
| hybrid + rerank (qwen3:8b) | 0.95 / 0.88 / 0.73 | 0.90 / 0.90 / 0.69 | 0.60 / 0.51 / 0.23 | 0.87 / 0.81 / 0.62 | 1.34 |

With 15 to 40 questions a group, one question moves hit@5 by 0.03 to 0.07: small differences mean nothing.

## Not done yet

- A search that finds ayaat by a Quranic term: see the word questions below.
- Urdu, Arabic and tafsir.
- Anything public. The live site has no link to this service.
