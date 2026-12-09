# Quiz e procedure patente B · revisione RAG dell’8 dicembre 2026

## Stato dopo l’approvazione dell’utente

Migrazione RAG applicata e registrata **anche in Prod**. Entrambi gli ambienti hanno 590 righe complete identiche, compresi ID, timestamp, testi e vettori: SHA-256 canonico `fb1f0ec60be7565e3b10f3a0a9c76ef1d47361afc958cc67c61aa504e6701731`. I 19 test di retrieval Prod passano e i primi cinque risultati coincidono con Dev. `prod_application.json` e `prod_retrieval_verification.json` documentano la promozione, il backup e la conservazione dei dati estranei al corpus. Il manifest corrente autorizza entrambi i ref; lo snapshot pubblicato è `data/releases/2026-12-08_quiz-exam/`.

Le sezioni seguenti documentano la preparazione iniziale **Dev-only** e i relativi controlli storici; non rappresentano più un blocco alla promozione, autorizzata successivamente dall’utente dopo la prova nell’app. `apply_dev.py` e `freeze.py` conservano le guardie per la fase iniziale con Prod a 568: non riutilizzarli per una revisione nuova dopo questa promozione. `promote_prod.py --apply` conserva la provenienza della promozione effettuata e rifiuta una base diversa; non è un uploader ordinario.

Su richiesta successiva sono state allineate anche le altre dieci migrazioni SQL dell’app: 28 versioni in entrambi gli ambienti, schema applicativo e configurazione dei flag e dei quattro job uguali. Report nel worktree easyPatente `easyPatente-alignment-20261208`, branch `codex/align-dev-prod`. L’istanza Dev è stata poi aggiornata a Postgres `17.12.0.002`: **pgvector è ora 0.8.2 sia in Dev sia in Prod**. Le 59 tabelle confrontate e il corpus sono invariati; i 19 test RAG passano anche dopo l’upgrade. Nessuna migrazione di pinning inefficace è stata registrata. Prod resta su Postgres 17.6, perché l’aggiornamento software autorizzato riguardava Dev.

Revisione additiva preparata sul branch `codex/rag-quiz-exam-2026` del repository canonico easyPatenteRagPipeline. Migrazione e runtime sono nel repository easyPatente; la migrazione è isolata nel worktree `../easyPatente-rag-quiz-exam-2026`, sul branch omonimo da development. Nessun commit o push richiesto per applicare la SQL in Dev; nessun deploy client o Edge è necessario per usare il corpus aggiornato.

## Ambito

22 nuovi chunk: dieci sul metodo di lettura dei quiz e dodici su iscrizione, teoria e pratica della patente B. Il contenuto include scelta fra privatista, autoscuola e assistenza di agenzia; documenti e PagoPA; prenotazione UMC; tentativi e termini; formato e lingue della teoria; foglio rosa, formazione obbligatoria e transizione al nuovo regime; veicolo ed esame pratico; residenza e documenti per cittadini stranieri.

Il pacchetto non riscrive il manuale esistente e non cambia schema, RPC, segnali, spiegazioni, quiz, cache o attività degli utenti. I nuovi UUID sono deterministici, gli ID dei 568 chunk precedenti rimangono intatti. `manual_version` resta `09072026`; la nuova revisione è identificata da chunk_id, fonti, data nel testo, manifest e migrazione. I chunk sono in italiano, come il corpus corrente: l’assistente mantiene la risposta nella lingua della domanda.

Stato applicativo e prove sono nei file `application.json`, `database_tests.json`, `retrieval_comparison.json` e `verification.json`. Il [confronto leggibile](COMPARISON.md) distingue i 19 test di retrieval passati dal replay delle risposte: ottenuta una coppia delle quattro previste, poi interruzione per timeout e HTTP 503 del provider. Gli altri casi non sono dichiarati passati; `answer_replay_status.json` registra il limite. La prova autenticata nell’app e la revisione dell’utente restano da fare. Una verifica incompleta non autorizza la promozione in Prod.

## Fonti e selezione editoriale

`sources.json` elenca URL, tipo di fonte, data di verifica e intervalli dei video effettivamente letti. Sei trascrizioni automatiche sono state lette: quattro video di Guidare Oggi, uno di Quiz Patente Subito e uno di App Quiz Patente. Le trascrizioni complete sono conservate fuori dal repository, nel backup locale; il catalogo registra gli SHA-256. I chunk sono sintesi originali brevi, non copie delle trascrizioni o delle filastrocche.

Le fonti amministrative comprendono MIT, Codice della strada e istruzioni UMC del settembre e novembre 2026. Data di consultazione e data di pubblicazione sono distinte. Una procedura locale non diventa nazionale: recapiti e calendari provinciali non sono generalizzati. Il DM 294/2025 è letto con le sue disposizioni di efficacia e transizione, senza inventare una data nazionale di partenza del nuovo regime. Riesaminare le procedure entro gennaio 2027 o prima di una promozione successiva.

Sono stati scartati i video promozionali privi di contenuto pertinente, una fonte senza trascrizione disponibile e le affermazioni mediche o tecniche non verificate. Le percentuali e le liste “parola uguale risposta certa” non vengono trasferite da un vecchio listato alle domande riformulate dell’app. I consigli diventano strumenti per leggere soggetto, azione, condizioni ed eccezioni; la norma prevale sempre sull’indizio linguistico. Le regole sui tram e sulle manovre sono state controllate sul Codice, evitando scorciatoie universali.

## Embedding e contenuti

- Provider già utilizzato: Cloudflare Workers AI, `@cf/google/embeddinggemma-300m`, 768 dimensioni.
- Preprocessing: testo embedding_text grezzo, nessun prefisso automatico. I campi di argomento sono parte esplicita dell’input.
- Compatibilità verificata con tre vettori preesistenti: coseno minimo superiore a 0,9997, contro soglia di arresto 0,98.
- `prepare.py` vincola i vettori ai testi e ai digest dei contenuti. Vettori nulli, vuoti, non finiti o con dimensione errata vengono respinti. I conteggi token sono stime come nella pipeline storica.
- La cache locale di generazione usa hash di modello e input; i riferimenti vengono riverificati dal provider. Le credenziali non sono incluse nel pacchetto o negli output.

`content.json` contiene i testi editabili. `patch.json` contiene le 22 righe finali, i vettori, i dati di compatibilità e l’impronta del corpus da preservare. La SQL è renderizzata soltanto in easyPatente/supabase/migrations, non duplicata in questo repository.

## Migrazione, backup e ripristino

La migrazione applica un solo blocco atomico, con lock sul corpus. Verifica prima di inserire che le 568 righe originali siano identiche al backup; verifica tutte le collisioni di UUID e chiavi; aggiunge soltanto le righe mancanti. Una riesecuzione non cambia contenuti né timestamp. Non usa upsert per sovrascrivere righe esistenti.

`rollback.sql` rimuove soltanto i 22 inserimenti se corrispondono ancora al pacchetto, non sono stati collegati ai segnali e non hanno dipendenze FK. Rifiuta di sovrascrivere interventi successivi. La scoperta delle FK usa lo schema effettivo, non vecchi nomi di tabelle. Dopo il rollback l’hash completo deve coincidere con il corpus iniziale. Il rollback è provato in transazioni annullate; non è il comando normale di rilascio.

Backup completo di Dev e Prod, testo e vettori, in `../_local_backups/rag-20261208/`. Prod è interrogato esclusivamente in lettura per snapshot e retrieval; lo strumento non espone metodi di scrittura su quell’ambiente. La configurazione SQL controlla esplicitamente il ref Dev `mvkxafzywzuohnbqjqmo`. Il connettore è disponibile per Dev; il confronto Prod usa l’accesso locale già configurato, con richieste GET e la RPC di ricerca esistente. Nessun utente, profilo o conversazione è stato esportato.

I comandi SQL selettivi e la registrazione della sola nuova versione evitano di distribuire altre migrazioni locali o i lavori SEO. Le altre voci dello storico non vengono riparate o rimosse.

## Verifiche e uso degli strumenti

Dalla root del repository pipeline:

```sh
python3 data/rag-quiz-exam-20261208/test_package.py
python3 data/rag-quiz-exam-20261208/verify_database.py
python3 manualUploader/upload_chunks.py --dry-run
```

Il test database usa BEGIN/ROLLBACK e verifica applicazione, riesecuzione, ripristino esatto, collisioni e deriva. Può essere eseguito prima o dopo la revisione Dev. Gli strumenti usano per default il checkout canonico `../easyPatente`, senza dipendere dai worktree temporanei della preparazione. Per usare un checkout diverso impostare `EASYPATENTE_APP_REPO`; quel checkout deve contenere la migrazione ed essere esplicitamente collegato a Dev.

Per modificare il contenuto: aggiornare fonti/testi, rigenerare embedding e SQL con `prepare.py --embed --migration <file-creato-con-la-CLI>`, rifare tutti i controlli, applicare soltanto la SQL verificata a Dev, ripetere il retrieval e congelare un nuovo snapshot. `apply_dev.py --apply` è vincolato a Dev e richiede prove con SHA-256 corrispondente alla migrazione. I retry di trasporto sono limitati e usati esclusivamente per letture, transazioni annullate o la patch idempotente. Gli errori SQL non vengono ritentati come errori di rete.

`evaluate.py before` conserva il confronto iniziale Prod e non lo sovrascrive. `evaluate.py after` richiama la vera RPC Dev con gli stessi 19 vettori di domanda. Sedici casi coprono i nuovi contenuti e tre controllano il recupero del materiale precedente. I risultati riportano chunk e similarità, non soltanto un esito sintetico.

`replay_answers.py` è una prova separata: passa i contesti recuperati da Prod e Dev allo stesso modello configurato localmente, con lo stesso prompt chat e temperatura zero. Non chiama gli endpoint autenticati chat e non salva conversazioni o spiegazioni. È un confronto controllato del corpus, non una certificazione end-to-end delle due app o dell’equivalenza di tutti i secret remoti. La qualità delle risposte va letta, non dedotta da un controllo regex.

## Confronto manuale e promozione

Aprire una nuova chat Dev e una Prod e inviare le stesse domande senza agganciarle a un quiz già dotato di spiegazione. Alcuni percorsi riutilizzano la spiegazione esistente o l’embedding della domanda: quel confronto non isola il nuovo contenuto generale.

Domande utili: come iscriversi alla teoria da privatista; se le otto ore siano già obbligatorie per tutti; se “mai” implichi sempre Falso; se “consigliabile” significhi Falso. Il recupero Prod può non contenere la procedura anche quando il modello conosce già una risposta: l’assenza di fonti nel vecchio corpus non dimostra che ogni risposta Prod sarà errata.

Il manifest corrente, una volta congelato dopo i controlli, approva il nuovo snapshot esclusivamente per Dev. L’uploader rifiuta il target Prod prima di creare il client di rete. Una futura promozione richiede revisione dell’utente, nuovo controllo delle fonti temporali, confronto con il backup Prod, migrazione selettiva e autorizzazione esplicita del target. Nessun merge Git importa dati automaticamente.
