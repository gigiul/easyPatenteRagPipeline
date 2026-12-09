"""Controlled answer comparison using live retrieval results and the same local chat prompt.

This calls the configured model directly, not the authenticated Edge chat endpoint.
It never writes conversations, explanations, profiles, analytics or user progress.
"""
import json
import hashlib
import http.client
from datetime import datetime,timezone
import subprocess
import time
import urllib.error
import urllib.request
from corpus_io import APP,PARENT,PACKAGE,write_json,load_env

CASES=['private_theory','hours_2026','keywords','advice']


def system_prompt():
    script=r"""const fs=require('fs'),vm=require('vm');const s=fs.readFileSync(process.argv[1],'utf8');const marker='const systemPrompt = ';const pos=s.indexOf(marker+'`');if(pos<0)throw Error('Missing system prompt');const start=pos+marker.length;const end=s.indexOf('`;\n',start)+1;if(end<=start)throw Error('Unterminated system prompt');process.stdout.write(vm.runInNewContext(s.slice(start,end)));"""
    return subprocess.check_output(['node','-e',script,str(APP/'supabase/functions/chat/index.ts')],text=True)


def context(hits):
    result=[]
    for hit in hits:
        meta=[]
        if hit.get('chapter'):meta.append('Capitolo: '+hit['chapter'])
        if hit.get('section'):meta.append('Sezione: '+hit['section'])
        if hit.get('article_ref'):meta.append('Articoli: '+', '.join(hit['article_ref']))
        result.append(' — '.join(meta)+'\n'+hit['text'])
    return '\n\n---\n\n'.join(result)


def complete(env,prompt,message):
    url='https://generativelanguage.googleapis.com/v1beta/models/'+env['GEMINI_MODEL']+':generateContent'
    for budget in [4096,16384]:
        payload={'contents':[{'role':'user','parts':[{'text':message}]}],
                 'systemInstruction':{'parts':[{'text':prompt}]},'generationConfig':{'temperature':0,'maxOutputTokens':budget}}
        for attempt in range(3):
            try:
                request=urllib.request.Request(url,data=json.dumps(payload,ensure_ascii=False).encode(),headers={'Content-Type':'application/json','X-goog-api-key':env['GEMINI_API_KEY']},method='POST')
                with urllib.request.urlopen(request,timeout=180)as response:data=json.load(response)
                break
            except urllib.error.HTTPError as error:
                if error.code not in [429,500,502,503,504]or attempt==2:raise RuntimeError('Model request HTTP '+str(error.code)+'; response/key not logged')from None
                time.sleep(2**attempt)
            except (TimeoutError,urllib.error.URLError,http.client.RemoteDisconnected):
                if attempt==2:raise RuntimeError('Model transport unavailable after three attempts; key not logged')from None
                time.sleep(2**attempt)
        candidates=data.get('candidates',[])
        parts=candidates[0].get('content',{}).get('parts',[])if candidates else []
        answer=''.join(p.get('text','')for p in parts if not p.get('thought')).strip()
        if answer:return answer,data.get('modelVersion',env['GEMINI_MODEL'])
    raise RuntimeError('Model returned no user-facing answer')


def main():
    report=json.loads((PACKAGE/'retrieval_comparison.json').read_text());assert not report['failures']
    env=load_env(PARENT/'easyPatente/supabase/functions/.env.production',{'GEMINI_MODEL','GEMINI_API_KEY'})
    prompt=system_prompt();results=[]
    output=PACKAGE/'answer_comparison.json'
    prompt_hash=hashlib.sha256(prompt.encode()).hexdigest()
    retrieval_hash=hashlib.sha256((PACKAGE/'retrieval_comparison.json').read_bytes()).hexdigest()
    previous=json.loads(output.read_text())if output.exists()else {}
    if previous.get('system_prompt_sha256'):assert previous['system_prompt_sha256']==prompt_hash
    if previous.get('retrieval_sha256'):assert previous['retrieval_sha256']==retrieval_hash
    saved={item['id']:item for item in previous.get('cases',[])}
    for case in report['cases']:
        if case['id']not in CASES:continue
        if case['id']in saved:
            item=saved[case['id']]
            assert item['question']==case['question']
            for environment in ['prod','dev']:
                assert item[environment]['chunk_ids']==[h['chunk_id']for h in case[environment+'_hits']]
            results.append(item)
            print('Retained',case['id'],flush=True)
            continue
        item={'id':case['id'],'question':case['question']}
        for environment in ['prod','dev']:
            try:
                answer,model=complete(env,prompt,'Contesto dal manuale:\n'+context(case[environment+'_hits'])+'\n\nDomanda: '+case['question'])
            except RuntimeError as error:
                write_json(PACKAGE/'answer_replay_status.json',{'complete':False,'completed_pairs':len(results),
                    'planned_pairs':len(CASES),'failed_case':case['id'],'failed_environment':environment,
                    'last_error':str(error),'scope':'controlled replay only; no authenticated Edge call or database write',
                    'manual_app_comparison':'pending_user_review'})
                raise
            item[environment]={'answer':answer,'model':model,'chunk_ids':[h['chunk_id']for h in case[environment+'_hits']]}
            print('Generated',case['id'],environment,flush=True)
        results.append(item)
        write_json(output,{'mode':'controlled_replay_not_edge_e2e','temperature':0,'history':[],
            'system_prompt_sha256':prompt_hash,'retrieval_sha256':retrieval_hash,
            'system_prompt_source':'easyPatente/supabase/functions/chat/index.ts','checked_at':datetime.now(timezone.utc).isoformat(),'cases':results})
    write_json(PACKAGE/'answer_replay_status.json',{'complete':len(results)==len(CASES),'completed_pairs':len(results),
        'planned_pairs':len(CASES),'scope':'controlled replay only; no authenticated Edge call or database write',
        'manual_app_comparison':'pending_user_review'})


if __name__=='__main__':main()
