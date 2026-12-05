"""
Tadabbur RAG pipeline package, forked from myRAG.

Reads the ayaat from the Tadabbur content folder (corpus.py), embeds them with
a local Ollama model and stores them in Postgres with pgvector
(ingest_tadabbur.py). Questions run through hybrid search, reranking and a
cited answer (query.py).
"""
