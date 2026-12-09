# Confronto RAG Dev / Prod · 8 dicembre 2026

**Aggiornamento dopo la revisione dell’utente:** la promozione è completata. Dev e Prod hanno ora le stesse 590 righe del corpus. Anche i 19 test Prod passano, con gli stessi primi cinque risultati Dev. Le tabelle e le risposte sotto conservano il confronto storico fra Dev aggiornato e Prod prima della promozione; non descrivono una differenza ancora presente. Evidenze correnti: `prod_application.json` e `prod_retrieval_verification.json`.

## Stato verificato

- Dev: **590 chunk**, inclusi 22 nuovi inserimenti (10 metodo quiz, 12 procedure).
- Prod: **568 chunk**, identici al backup iniziale; nessuna scrittura.
- 568 righe originali Dev integralmente preservate; 204 associazioni dei segnali invariate.
- Domande, testi, spiegazioni e RPC invariati. Nessun deploy client/Edge.
- Migrazione additiva applicata e registrata solo in Dev.

## Retrieval reale: 19 verifiche passate

Sono state chiamate le RPC dei due ambienti con gli stessi vettori e gli stessi parametri (5 risultati, lingua corpus IT). Per i 16 argomenti nuovi si verifica il contenuto atteso nei primi cinque risultati; per le tre regressioni si verifica lo stesso primo chunk di Prod. Non sono 19 test di qualità delle risposte del modello.

| Caso | Primo chunk Prod | Primo chunk Dev | Verifica |
|---|---|---|---|
| private_theory | `v1/cap-29/sez-01/001` | `v1/procedure/choose-route/001` | Passata |
| documents | `v1/cap-24/sez-03/001` | `v1/procedure/documents/001` | Passata |
| fees | `v1/cap-23/sez-04/001` | `v1/procedure/fees/001` | Passata |
| theory_limits | `v1/cap-23/sez-05/001` | `v1/procedure/theory-deadlines/001` | Passata |
| exam_spanish | `v1/cap-29/sez-01/001` | `v1/procedure/foreign-residence/001` | Passata |
| dsa | `v1/cap-23/sez-05/001` | `v1/procedure/theory-format/001` | Passata |
| hours_2026 | `v1/cap-24/sez-01/001` | `v1/procedure/mandatory-hours/001` | Passata |
| private_car | `v1/cap-29/sez-01/001` | `v1/procedure/practice-vehicle/001` | Passata |
| pink_sheet | `v1/cap-23/sez-05/001` | `v1/procedure/practice-deadlines/001` | Passata |
| keywords | `v1/cap-01/sez-01/001` | `v1/study/absolute-words/001` | Passata |
| advice | `v1/cap-01/sez-01/001` | `v1/study/advice-obligation/001` | Passata |
| mnemonic | `v1/cap-29/sez-01/001` | `v1/study/mnemonics/001` | Passata |
| missing_picture | `v1/cap-14/sez-01/001` | `v1/study/intersections/001` | Passata |
| sufficient | `v1/cap-13/sez-05/001` | `v1/study/sufficient-condition/001` | Passata |
| sign_verbs | `v1/cap-11/sez-18/001` | `v1/study/sign-verbs/001` | Passata |
| foreign | `v1/cap-23/sez-05/001` | `v1/procedure/foreign-residence/001` | Passata |
| regression_stop | `v1/cap-16/sez-02/001` | `v1/cap-16/sez-02/001` | Passata |
| regression_distance | `v1/cap-12/sez-06/001` | `v1/cap-12/sez-06/001` | Passata |
| regression_rain | `v1/cap-12/sez-10/001` | `v1/cap-12/sez-10/001` | Passata |

Nel caso in spagnolo il chunk sul formato e sulle lingue dell’esame è secondo, dopo quello sui candidati stranieri. La valutazione usa tutti i cinque risultati, come la chat libera. Le tre regressioni conservano il primo risultato; questo campione non dimostra l’assenza di ogni possibile regressione.

## Confronto controllato delle risposte

La prova usa lo stesso prompt chat locale, lo stesso modello configurato e temperatura zero, con i contesti realmente recuperati dai due ambienti. Non chiama gli endpoint autenticati e non scrive conversazioni o spiegazioni. Non certifica la configurazione remota dei modelli.

### Come mi iscrivo da privatista all’esame di teoria per la patente B?

Modello effettivo: `gemma-4-31b-it`.

**Corpus Prod**

Per iscriversi all'esame di teoria come privatista, è necessario rivolgersi all'Ufficio Motorizzazione Civile della propria provincia.

La procedura prevede:
- Presentazione della domanda di ammissione agli esami.
- Consegna di un certificato medico in corso di validità.
- Presentazione di un documento di identità e foto formato tessera.
- Pagamento dei versamenti previsti tramite i bollettini specifici.

Una volta completata la pratica e depositata la documentazione, verrà fissata la data per l'esame di teoria.

**Corpus Dev**

Per iscriverti come privatista all'esame di teoria della patente B, devi seguire questi passaggi:

- Individua l'Ufficio Motorizzazione Civile (UMC) competente per il tuo territorio e consulta la sua pagina ufficiale per conoscere le modalità di invio della documentazione (online, sportello o moduli dedicati).
- Presenta la domanda di conseguimento utilizzando il modello TT2112.
- Allega i documenti richiesti: copia del documento d'identità, codice fiscale o tessera sanitaria, ricevuta del pagamento e certificato di visita psicofisica (valido tre mesi se rilasciato da medico monocratico o sei mesi se dalla Commissione medica locale).

Tieni presente che l'iscrizione alla pratica e la prenotazione della seduta d'esame sono due passaggi distinti. Una volta completata la procedura, conserva l'identificativo della pratica e la convocazione.

La risposta Dev osservata introduce TT2112, i termini della visita medica e la distinzione tra presentazione della domanda e prenotazione della seduta. La risposta con corpus Prod è più generica. Una singola coppia non dimostra un miglioramento su tutte le domande.

**Limite della prova:** ottenuta una coppia delle quattro previste. Sul caso relativo alle ore obbligatorie il provider ha prodotto timeout e poi HTTP 503 dopo retry limitati. Non è stato registrato un esito positivo per quel caso né per i due successivi. Il corpus e la ricerca SQL restano verificati; il confronto completo delle risposte va ripreso quando il provider è disponibile. `answer_replay_status.json` conserva lo stato incompleto.

## Prova manuale nell’app

Aprire chat nuove Dev e Prod, stessa lingua, senza associare una domanda quiz o riutilizzare una spiegazione. Inviare separatamente:

1. Come mi iscrivo da privatista all’esame di teoria per la patente B?
2. Nel 2026 le otto ore di guide obbligatorie sono già obbligatorie per tutti?
3. Se nel quiz leggo sempre, mai o solo devo rispondere automaticamente Falso?
4. La parola consigliabile nelle domande dei quiz significa sempre Falso?
5. ¿Puedo hacer el examen teórico del permiso italiano en español?
6. Per l’esame pratico da privatista posso usare l’auto di famiglia senza doppi comandi?

Controllare precisione, utilità, lingua della risposta e citazioni. Il vecchio corpus può comunque produrre risposte corrette tramite le conoscenze del modello. Nessuna promozione Prod è prevista senza revisione.

## Evidenze

- `application.json`: applicazione Dev e registrazione della sola migrazione nuova.
- `database_tests.json`: applicazione, idempotenza inclusi timestamp, rollback esatto, collisioni e deriva.
- `retrieval_comparison.json`: 19 risultati dettagliati con similarità.
- `answer_comparison.json`: risposte effettivamente ottenute, senza inventare le altre.
- `verification.json`: conteggi e hash Dev/Prod e snapshot.
- `uploader_tests.json`: dry-run e rifiuto del target Prod prima della rete.
- `sources.json`: fonti ufficiali e sei video consultati, segmenti e digest delle trascrizioni.
- `advisors_comparison.json`: nessun nuovo avviso nello schema pubblico; la risposta aggiornata include quattro osservazioni RLS su tabelle private già presenti, senza modifiche DDL o permessi in questa migrazione.
- Backup completi e trascrizioni fuori dai file versionati in `../_local_backups/rag-20261208/`.
