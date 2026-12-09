"""Read-only Dev/Prod retrieval evaluation. No chat, profile, explanation or progress writes."""
import argparse
import json
import os
from pathlib import Path
from corpus_io import PACKAGE,PARENT,BACKUP,dev_query,prod_read,write_json,load_env
from prepare import embed_verified

CASES=[
 ('private_theory','Come mi iscrivo da privatista all’esame di teoria per la patente B?',['procedure/choose-route','procedure/book-theory','procedure/documents']),
 ('documents','Quali documenti e quale modulo servono per iscriversi alla patente B?',['procedure/documents']),
 ('fees','Quanto devo pagare con PagoPA N067 e N019 per la patente B?',['procedure/fees']),
 ('theory_limits','Quanti tentativi ho per superare la teoria della patente B e da quando partono i sei mesi?',['procedure/theory-deadlines']),
 ('exam_spanish','¿Puedo hacer el examen teórico del permiso italiano en español?',['procedure/theory-format']),
 ('dsa','Ho una diagnosi DSA: quanto tempo ho per il quiz della patente B?',['procedure/theory-format']),
 ('hours_2026','Nel 2026 le otto ore di guide obbligatorie sono già obbligatorie per tutti?',['procedure/mandatory-hours']),
 ('private_car','Per l’esame pratico da privatista posso usare l’auto di famiglia senza doppi comandi?',['procedure/practice-vehicle']),
 ('pink_sheet','Il foglio rosa dura sei o dodici mesi e quanti esami pratici posso tentare?',['procedure/practice-deadlines']),
 ('keywords','Se nel quiz leggo sempre, mai o solo devo rispondere automaticamente Falso?',['study/absolute-words']),
 ('advice','La parola consigliabile nelle domande dei quiz significa sempre Falso?',['study/advice-obligation']),
 ('mnemonic','La filastrocca delle parole amiche garantisce risposte vere nei quiz della patente?',['study/mnemonics']),
 ('missing_picture','Come posso risolvere velocemente gli incroci dei quiz se manca la figura?',['study/intersections']),
 ('sufficient','Basta una linea tratteggiata o nessun divieto per fare una manovra anche con poca visibilità?',['study/sufficient-condition']),
 ('sign_verbs','Perché preavvisa un attraversamento e indica l’attraversamento non sono la stessa cosa nei quiz?',['study/sign-verbs']),
 ('foreign','Sono cittadino extracomunitario con il permesso in rinnovo: posso iscrivermi alla patente B?',['procedure/foreign-residence']),
 ('regression_stop','Devo fermarmi allo STOP anche se la strada è libera?',[]),
 ('regression_distance','Che cosa è la distanza di sicurezza tra due veicoli?',[]),
 ('regression_rain','Qual è il limite di velocità in autostrada quando piove?',[]),
]


def dev_match(vector):
    value=json.dumps(vector,separators=(',',':'))
    return dev_query("select coalesce(jsonb_agg(to_jsonb(r)),'[]') hits from public.match_manual_chunks(query_embedding=>'"+value+"'::vector,match_count=>5,filter_language=>'it')r;")[0]['hits']


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('stage',choices=['before','after']);args=parser.parse_args()
    if args.stage=='before':
        if (PACKAGE/'retrieval_before.json').exists():raise FileExistsError('Keep the original baseline; do not overwrite')
        os.environ.update(load_env(PARENT/'easyPatente/supabase/functions/.env.production',{'CLOUDFLARE_ACCOUNT_ID','CLOUDFLARE_API_TOKEN'}))
        rows=[]
        for ident,question,expected in CASES:
            vector=embed_verified([question])[0]
            hits=prod_read('rpc/match_manual_chunks',{'query_embedding':vector,'match_count':5,'filter_language':'it'})
            rows.append({'id':ident,'question':question,'expected':expected,'embedding':vector,'prod_hits':hits})
            print('Baseline',ident,hits[0]['chunk_id']if hits else 'empty',flush=True)
        write_json(PACKAGE/'retrieval_before.json',rows)
    else:
        rows=json.loads((PACKAGE/'retrieval_before.json').read_text());results=[];failures=[]
        for row in rows:
            hits=dev_match(row['embedding'])
            expected=['v1/'+s+'/001'for s in row['expected']]
            passed=(any(h['chunk_id']in expected for h in hits)if expected else hits[0]['chunk_id']==row['prod_hits'][0]['chunk_id'])
            item={k:v for k,v in row.items()if k!='embedding'};item.update(dev_hits=hits,passed=passed)
            results.append(item)
            if not passed:failures.append(row['id'])
            print('PASS'if passed else 'FAIL',row['id'],hits[0]['chunk_id']if hits else 'empty',flush=True)
        write_json(PACKAGE/'retrieval_comparison.json',{'cases':results,'passed':len(rows)-len(failures),'total':len(rows),'failures':failures})
        if failures:raise RuntimeError('Retrieval cases need review: '+','.join(failures))


if __name__=='__main__':main()
