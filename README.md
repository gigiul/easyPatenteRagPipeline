# ragPipeline — Pipeline RAG per il Manuale della Patente

Pipeline che converte il manuale della patente (PDF) in chunk strutturati per RAG.

## Architettura

```
PDF Manuale → PNG → OCR → MD → Chunk → Embedding → Supabase
```

## Directory

```
ragPipeline/
├── imageTranscribe/          # FASE 1: OCR
│   ├── transcribe_images.py
│   └── manualImages/         # Output: file MD
│
├── manualChunker/            # FASE 2: Chunking
│   ├── manual_chunker.py
│   └── output/
│       └── manual_chunks.json
│
├── manualEmbedder/           # FASE 3: Embedding
│   ├── embed_chunks.py
│   ├── reembed_chunks.py          # Re-embedding con nuovo modello
│   ├── create_single_chunk.py     # Crea ed embedda un chunk singolo
│   ├── test_search.py             # Test ricerca chunk
│   └── output/
│       └── manual_chunks_embedded.json
│
├── manualUploader/           # FASE 4: Upload
│   ├── upload_chunks.py
│   └── migrations/
│       └── 001_create_manual_chunks.sql
│
└── manualePatente/           # Sorgente
    ├── manual-page-*.png     # 128 pagine
    └── scuolaguida-manuale-teoria-A1-A-B.pdf
```

## Esecuzione

### Prerequisiti
- LM Studio in esecuzione su localhost:1234
- Modelli caricati: embedding (text-embedding-embeddinggemma-300m)
- Python 3.10+ con dipendenze installate

### Pipeline completa

```bash
# FASE 1: OCR (trasforma PNG in MD)
cd imageTranscribe
python3 transcribe_images.py

# FASE 2: Chunking (MD → JSON strutturato)
cd ../manualChunker
python3 manual_chunker.py --pages-dir ../imageTranscribe/manualImages/

# FASE 3: Embedding (JSON → JSON con vettori)
cd ../manualEmbedder
python3 embed_chunks.py

# FASE 4: Upload (JSON → Supabase)
cd ../manualUploader
SUPABASE_URL=... SUPABASE_KEY=... python3 upload_chunks.py

# RE-EMBEDDING (cambio modello)
cd ../manualEmbedder
SUPABASE_KEY=... EMBEDDING_MODEL=text-embedding-embeddinggemma-300m python3 reembed_chunks.py

# CHUNK SINGOLO (aggiunta manuale)
cd ../manualEmbedder
python3 create_single_chunk.py --text "Testo del chunk" --chunk-id "v1/custom/001"
```

## Tabella manual_chunks

| Campo | Tipo | Descrizione |
|-------|------|-------------|
| `chunk_id` | text | ID deterministico (es. `v1/cap-02/sez-03/001`) |
| `chapter` | text | Nome capitolo (es. "Segnali di Pericolo") |
| `section` | text | Nome sezione (es. "DOSSO") |
| `chunk_type` | text | definition, sign_description, rule, sanction_table |
| `text` | text | Testo del chunk |
| `embedding_text` | text | Testo usato per l'embedding |
| `llm_context` | text | Contesto formattato per il LLM |
| `embedding` | vector(768) | Vettore embeddinggemma-300m |
| `article_ref` | _text | Riferimenti al Codice della Strada |
| `keywords` | _text | Parole chiave estratte |

## create_single_chunk.py — Chunk Singolo Personalizzato

Script autonomo per creare ed embeddare un **singolo chunk** da inserire manualmente in Supabase.
Genera un file CSV e un file JSON pronti per l'importazione.

### Modalità di utilizzo

| Modalità | Descrizione |
|---|---|
| **Interattiva** | Avvio senza argomenti: chiede testo, chunk ID, capitolo, sezione e keyword via stdin |
| **Argomenti** | Tutto passato via flag `--text`, `--chunk-id`, ecc. |
| **Da file** | Usa `--file <percorso>` per leggere il testo da un file `.txt` |

### Argomenti principali

| Argomento | Default | Descrizione |
|---|---|---|
| `--text` | — | Testo principale del chunk |
| `--file` | — | Percorso a un file di testo da usare come contenuto |
| `--chunk-id` | `v1/custom/<timestamp>` | ID univoco del chunk |
| `--manual-version` | `09072026` | Versione del manuale |
| `--chapter` | — | Nome del capitolo |
| `--chapter-id` | — | ID del capitolo (es. `cap-ext`) |
| `--section` | — | Nome della sezione |
| `--section-id` | — | ID della sezione (es. `cap-ext-sez-01`) |
| `--chunk-type` | `custom_rule` | Tipo di chunk |
| `--keywords` | — | Keyword separate da virgola |
| `--endpoint` | `$LLM_ENDPOINT` | URL dell'API LLM |
| `--model` | `$EMBEDDING_MODEL` | Modello di embedding da usare |
| `--output-dir` | `./output` | Cartella di destinazione del CSV/JSON |

### Variabili d'ambiente

| Variabile | Default | Descrizione |
|---|---|---|
| `LLM_ENDPOINT` | `http://localhost:1234` | Endpoint LM Studio (o altro server LLM) |
| `EMBEDDING_MODEL` | `text-embedding-embeddinggemma-300m` | Modello di embedding da usare |

### Esempi

```bash
# Modalità interattiva (chiede testo, ID, capitolo, ecc.)
python3 create_single_chunk.py

# Testo inline con ID e keyword
python3 create_single_chunk.py \
  --text "Il conducente deve fermarsi al segnale STOP." \
  --chunk-id "v1/custom/stop-001" \
  --chapter "Segnaletica" \
  --keywords "stop, segnale, obbligo"

# Da file di testo
python3 create_single_chunk.py \
  --file singleChunk.txt \
  --chunk-id "v1/custom/regola-speciale"

# Endpoint e modello personalizzati
LLM_ENDPOINT=http://localhost:5678 EMBEDDING_MODEL=mio-modello \
  python3 create_single_chunk.py --text "Testo..." --chunk-id "v1/custom/test"
```

### Output

Per ogni chunk generato lo script produce nella cartella `output/`:
- `single_chunk_<slug>.csv` — riga CSV pronta per l'importazione su Supabase
- `single_chunk_<slug>.json` — oggetto JSON completo con tutti i campi e l'embedding

Il CSV viene anche stampato a terminale per un rapido copia/incolla.

---

## Note

- Le pagine 001-060 contengono le definizioni dei segnali con le immagini
- Gli embedding devono usare lo stesso modello di quelli nel resto del sistema
- L'identificazione segnali avviene nell'Edge Function con VL + few-shot

## Snapshot corrente — revisione Dev dell’8 dicembre 2026

Dev e Prod hanno **590 chunk** a 768 dimensioni e 204 associazioni dei segnali, con righe complete del corpus identiche. I 22 inserimenti dell’8 dicembre aggiungono tecniche di lettura dei quiz e procedure per iscrizione, teoria e pratica della patente B, con fonti e verifiche documentate in [data/rag-quiz-exam-20261208/README.md](data/rag-quiz-exam-20261208/README.md).

Lo snapshot corrente è in `data/releases/2026-12-08_quiz-exam/`, approvato dall’utente e verificato in **Dev e Prod**. Il precedente snapshot con suffisso `_dev` conserva la provenienza della fase di revisione. Non usare gli snapshot storici per sovrascrivere il corpus aggiornato.

`data/approved_release.json` fissa file, conteggio, dimensione degli embedding, SHA-256 e ambienti ammessi. L’uploader controlla il manifest e rifiuta destinazioni non autorizzate prima di aprire una connessione al database:

```sh
python3 manualUploader/upload_chunks.py --dry-run
```

Il parametro `--input` resta disponibile, ma non permette di aggirare il controllo: un input diverso dallo snapshot approvato viene rifiutato. Per una nuova revisione occorre prima aggiornare e verificare Dev, esportare un nuovo snapshot e approvare il nuovo manifest. La pipeline storica OCR/chunking non sovrascrive automaticamente i contenuti revisionati.

Il runtime Edge è gestito in `easyPatente/supabase/functions/`; questo repository è la fonte canonica degli strumenti e degli snapshot offline. Il processo di rilascio conserva separati utenti e cache runtime, e promuove i contenuti da Dev a Prod solo dopo i controlli.

La revisione dell’8 dicembre preserva integralmente le 568 righe v4, i relativi ID, embedding e metadati, e le 204 associazioni dei segnali. Dopo la revisione dell’utente, la migrazione additiva è stata applicata e registrata anche in Prod, con backup e rollback di prova. I 19 casi di retrieval Prod passano e restituiscono gli stessi primi cinque chunk di Dev. Nessun bundle Edge o client è stato distribuito per questo intervento. L’allineamento delle altre dieci migrazioni applicative è documentato separatamente nel branch easyPatente `codex/align-dev-prod`. Risultati e hash del corpus sono nel pacchetto della revisione.

L’upgrade successivo dell’istanza Dev a Postgres 17.12 ha allineato anche **pgvector a 0.8.2**, già presente in Prod. Dati e vettori sono rimasti intatti e i 19 casi di retrieval Dev conservano gli stessi primi cinque risultati dopo l’upgrade. L’operazione è infrastrutturale e non aggiunge una migrazione applicativa.

## Branch e ambienti

Questo repository usa `main` come riferimento stabile. I branch di lavoro sono
brevi (`feat/*`, `fix/*`) e vengono eliminati dopo il merge. Non serve un branch
permanente `development`: il repository non condivide branch o deploy con
`easyPatente`.

Gli ambienti Supabase Dev e Prod vengono scelti esplicitamente dagli strumenti
tramite configurazione e project ref. Un merge su `main` non importa dati né
carica immagini in Prod. La promozione dei contenuti resta un rilascio verificato
Dev → snapshot → Prod. Il flusso dei tre repository è documentato nel progetto
principale, `easyPatente/doc/REPOSITORY_WORKFLOW.md`.
