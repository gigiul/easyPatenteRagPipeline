"""
upload_chunks.py — Script per caricare i chunk su Supabase

Legge il file manual_chunks_embedded.json ed esegue l'upsert
nella tabella manual_chunks di Supabase.
"""

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path
from urllib.parse import urlparse

from tqdm import tqdm

def main():
    parser = argparse.ArgumentParser(description="Carica i chunk embedded su Supabase")
    pipeline_root = Path(__file__).resolve().parents[1]
    parser.add_argument("--manifest", default=str(pipeline_root / "data/approved_release.json"), help="Manifest dello snapshot approvato")
    parser.add_argument("--input", help="JSON da caricare: deve corrispondere al manifest approvato")
    parser.add_argument("--supabase-url", help="URL di Supabase (se non impostato usa SUPABASE_URL env var)")
    parser.add_argument("--supabase-key", help="Service Key di Supabase (se non impostato usa SUPABASE_SERVICE_KEY env var)")
    parser.add_argument("--dry-run", action="store_true", help="Simula l'inserimento senza scrivere nel DB")
    parser.add_argument("--batch-size", type=int, default=100, help="Dimensione dei batch per l'inserimento")
    args = parser.parse_args()

    manifest_path = Path(args.manifest)
    if not manifest_path.is_file():
        parser.error("Manifest approvato mancante: non caricare gli export storici.")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    expected = manifest["manual_chunks"]
    input_path = Path(args.input) if args.input else pipeline_root / expected["file"]
    if not input_path.exists():
        print(f"❌ File di input non trovato: {input_path}")
        sys.exit(1)

    url = args.supabase_url or os.environ.get("SUPABASE_URL")
    key = args.supabase_key or os.environ.get("SUPABASE_SERVICE_KEY")

    print(f"Caricamento dati da {input_path}...")
    with open(input_path, 'r', encoding='utf-8') as f:
        chunks = json.load(f)

    if hashlib.sha256(input_path.read_bytes()).hexdigest() != expected["sha256"] or len(chunks) != expected["count"]:
        parser.error("Snapshot diverso dalla release approvata: upload rifiutato prima di contattare il database.")
    dimensions = manifest["embedding_dimensions"]
    import math
    for row in chunks:
        vector = json.loads(row["embedding"]) if isinstance(row["embedding"], str) else row["embedding"]
        if len(vector) != dimensions or not all(math.isfinite(x) for x in vector):
            parser.error("Embedding non valido nello snapshot approvato.")

    if not chunks:
        print("Nessun chunk da caricare.")
        sys.exit(0)

    # Validazione base: controlliamo che ci sia l'embedding
    if "embedding" not in chunks[0]:
        print("⚠️ Attenzione: il primo chunk non ha un 'embedding'. Assicurati di usare il file generato da embed_chunks.py")

    print(f"Pronto a inserire {len(chunks)} chunk.")
    
    if args.dry_run:
        print("✅ Dry-run completato (nessuna operazione sul DB). Dati pronti per l'inserimento.")
        sys.exit(0)

    if not url or not key:
        parser.error("Supabase URL o Key mancanti.")

    allowed_targets = manifest.get("allowed_project_refs")
    if allowed_targets is not None:
        if not allowed_targets or urlparse(url).hostname not in {ref + ".supabase.co" for ref in allowed_targets}:
            parser.error("Ambiente non approvato per questa release: nessuna connessione al database. Verificare allowed_project_refs nel manifest.")

    from supabase import create_client, Client

    supabase: Client = create_client(url, key)
    
    # Per supabase-py è consigliato inviare batch per evitare timeout o payload troppo grandi
    batch_size = args.batch_size
    batches = [chunks[i:i + batch_size] for i in range(0, len(chunks), batch_size)]

    print(f"Inizio inserimento su Supabase (in {len(batches)} batch)...")
    
    success_count = 0
    try:
        for i, batch in enumerate(tqdm(batches, desc="Upserting")):
            # Rimuoviamo campi non nel DB se ce ne fossero, ma i nostri json combaciano col DB
            response = supabase.table("manual_chunks").upsert(
                batch, 
                on_conflict="chunk_id,manual_version"
            ).execute()
            
            # Con returning=minimal (default o no) supabase-py restituisce data. 
            # Per contare il successo:
            success_count += len(batch)
            
    except Exception as e:
        print(f"\n❌ Errore durante l'inserimento al batch {i+1}: {e}")
        sys.exit(1)

    print(f"\n✅ Upsert completato con successo: {success_count}/{len(chunks)} chunk elaborati.")

if __name__ == "__main__":
    main()
