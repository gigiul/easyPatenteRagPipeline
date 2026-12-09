select jsonb_build_object(
 'sign_mappings',(select count(*)from public.sign_to_chunk),
 'sign_hash',(select md5(string_agg(to_jsonb(s)::text,'' order by sign_name,chunk_id))from public.sign_to_chunk s),
 'questions',(select count(*)from public.questions),
 'translations',(select count(*)from public.question_translations),
 'translation_hash',(select md5(string_agg(md5(to_jsonb(t)::text),'' order by id))from public.question_translations t),
 'explanations',(select count(*)from public.question_translations where nullif(btrim(explanation),'')is not null),
 'retrieval_rpc_hash',(select md5(pg_get_functiondef(oid))from pg_proc where pronamespace='public'::regnamespace and proname='match_manual_chunks')
)metrics;
