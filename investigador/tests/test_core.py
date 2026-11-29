import os, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import core

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); core.ROOT=Path(self.tmp.name); core.DB=core.ROOT/'test.sqlite3'
    def tearDown(self): self.tmp.cleanup()
    def test_real_pipeline_and_memory(self):
        csv='x,y\n'+'\n'.join(f'{i},{i*2}' for i in range(30))
        i=core.create('relacion de variables','estadistica',csv); core.run(i)
        obj=core.get(i); self.assertEqual(obj['status'],'completed')
        experiments=[r['data'] for r in obj['records'] if r['kind']=='experimento']
        self.assertEqual(len(experiments),2); self.assertAlmostEqual(experiments[0]['r_verificacion'],1); self.assertLessEqual(experiments[0]['p_permutacion'],.05)
        j=core.create('relacion de variables nueva','estadistica'); core.run(j)
        memory=next(r['data'] for r in core.get(j)['records'] if r['kind']=='memoria'); self.assertEqual(memory['experiencias_relacionadas'][0]['id'],i)
    def test_bad_csv_failure_resume(self):
        i=core.create('investigar',csv_text='x,x\n1,2'); core.run(i)
        self.assertEqual(core.get(i)['status'],'failed'); core.run(i); self.assertEqual(core.get(i)['status'],'failed')
    def test_no_variance_no_candidate(self):
        result=core.analyze('x,y\n'+'\n'.join(f'1,{i}' for i in range(20)))
        self.assertEqual(result['candidatos'],[])
    def test_empty_problem(self):
        with self.assertRaises(ValueError): core.create('   ')
if __name__=='__main__': unittest.main()

class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); core.ROOT=Path(self.tmp.name); core.DB=core.ROOT/'test.sqlite3'
    def tearDown(self): self.tmp.cleanup()
    def test_holdout_and_external_verification(self):
        original='x,y\n'+'\n'.join(f'{i},{2*i}' for i in range(60))
        external='x,y\n'+'\n'.join(f'{i},{3*i}' for i in range(60,120))
        iid=core.create('relación de variables',csv_text=original); core.run(iid)
        with self.assertRaises(ValueError): core.verify_external(iid,original)
        out=core.verify_external(iid,external)
        self.assertEqual(out['resultados'][0]['estado'],'compatible')
        self.assertEqual(core.metrics()['verificaciones_externas'],1)
        self.assertTrue(any(r['kind']=='verificacion_externa' for r in core.get(iid)['records']))
    def test_nonlinear_rank_and_invalid(self):
        import discovery
        data='x,y\n'+'\n'.join(f'{i},{i*i}' for i in range(40))
        result=discovery.analyze(data)
        self.assertIn('spearman',[c['metodo'] for c in result['candidatos']])
        with self.assertRaises(ValueError): discovery.analyze('x,y\n1,2,3')

class ProviderTests(unittest.TestCase):
    def test_compatible_provider_and_error_preserves_results(self):
        import json
        from unittest.mock import patch
        class Response:
            def __enter__(self): return self
            def __exit__(self,*args): pass
            def read(self,*args): return json.dumps({'choices':[{'message':{'content':'Hipótesis provisional'}}]}).encode()
        with patch.dict(os.environ,{'INV_LLM_BASE':'https://provider.example/v1','INV_LLM_MODEL':'test','INV_LLM_KEY':'secret'}), patch('urllib.request.urlopen',return_value=Response()) as request:
            self.assertEqual(core.llm('problema',None,[],[]),'Hipótesis provisional')
            sent=request.call_args.args[0]
            self.assertEqual(sent.full_url,'https://provider.example/v1/chat/completions')
            self.assertIn('Bearer secret',sent.headers['Authorization'])
        with tempfile.TemporaryDirectory() as temp:
            core.ROOT=Path(temp); core.DB=core.ROOT/'test.sqlite3'
            with patch('core.llm',side_effect=RuntimeError('fallo de conexión')):
                iid=core.create('problema',csv_text='x,y\n'+'\n'.join(f'{i},{i*2}' for i in range(40)))
                core.run(iid); result=core.get(iid)
            self.assertEqual(result['status'],'completed')
            self.assertTrue(any(r['kind']=='experimento' for r in result['records']))
            self.assertTrue(any('Falló el proveedor' in r['data'].get('mensaje','') for r in result['records'] if r['kind']=='evento'))

class ContinuityTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); core.ROOT=Path(self.tmp.name); core.DB=core.ROOT/'test.sqlite3'
    def tearDown(self): self.tmp.cleanup()
    def test_checkpoint_resume_keeps_experiments_and_does_not_recompute(self):
        from unittest.mock import patch
        csv='x,y\n'+'\n'.join(f'{i},{i*2}' for i in range(60))
        iid=core.create('problema',csv_text=csv)
        with patch('core.llm',side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt): core.run(iid)
        before=core.get(iid)
        self.assertEqual(before['stage'],'síntesis')
        experiment_ids=[r['id'] for r in before['records'] if r['kind']=='experimento']
        with core.connect() as db:
            db.execute("UPDATE investigations SET status='interrupted' WHERE id=?",(iid,))
        with patch('core.analyze',side_effect=AssertionError('No debe recalcular')):
            core.run(iid)
        after=core.get(iid)
        self.assertEqual(after['status'],'completed')
        self.assertEqual(experiment_ids,[r['id'] for r in after['records'] if r['kind']=='experimento'])
        self.assertFalse(any(r['kind'].startswith('_checkpoint') for r in after['records']))
    def test_experience_changes_priority_and_transfer_is_candidate(self):
        import discovery
        csv='x,y\n'+'\n'.join(f'{i},{i*2}' for i in range(60))
        result=discovery.analyze(csv,history={'pearson':{'experimentos':10,'apoyo_provisional':0},'spearman':{'experimentos':10,'apoyo_provisional':10}})
        self.assertEqual(result['candidatos'][0]['metodo'],'spearman')
        self.assertGreater(result['plan']['pesos_historicos']['spearman'],result['plan']['pesos_historicos']['pearson'])
        a=core.create('una pregunta','economía',csv); core.run(a)
        b=core.create('otra pregunta','biología',csv); core.run(b)
        transfer=next(r['data'] for r in core.get(b)['records'] if r['kind']=='transferencia')
        self.assertEqual(transfer['candidatas'][0]['investigacion_id'],a)
        self.assertIn('sin validar',transfer['candidatas'][0]['estado'])
    def test_correction_and_adaptive_decision(self):
        import discovery, random
        rng=random.Random(2026); idx=list(range(60)); rng.shuffle(idx)
        # Training correlation is positive; held-out correlation reverses.
        train=set(idx[:42]); csv='x,y\n'+'\n'.join(f'{i},{i if i in train else -i}' for i in range(60))
        result=discovery.analyze(csv)
        self.assertEqual(result['candidatos'][0]['estado'],'sin_apoyo_suficiente')
        self.assertIn('alternativo',result['plan']['decisiones'][0]['siguiente_decision'])
        c=result['candidatos'][0]
        self.assertAlmostEqual(c['p_bonferroni'],min(1,c['p_permutacion']*result['plan']['candidatos_seleccionados']))

class ProvenanceTests(unittest.TestCase):
    def test_duplicate_external_and_overlap(self):
        with tempfile.TemporaryDirectory() as temp:
            core.ROOT=Path(temp); core.DB=core.ROOT/'test.sqlite3'
            source='x,y\n'+'\n'.join(f'{i},{i*2}' for i in range(40))
            other='x,y\n'+'\n'.join(f'{i},{i*2}' for i in range(20,60))
            iid=core.create('variables',csv_text=source); core.run(iid)
            outcome=core.verify_external(iid,other)
            self.assertEqual(outcome['filas_identicas_al_original'],20)
            with self.assertRaises(ValueError): core.verify_external(iid,other)
            data=next(r['data'] for r in core.get(iid)['records'] if r['kind']=='datos')
            self.assertEqual(len(data['sha256_csv']),64)

class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); core.ROOT=Path(self.tmp.name); core.DB=core.ROOT/'test.sqlite3'
    def tearDown(self): self.tmp.cleanup()
    def test_documents_retrieved_with_offsets_and_hash(self):
        text='Informe de campo. La lluvia se incrementó durante el invierno.'
        iid=core.create('¿Aumentó la lluvia?',documents=[{'title':'informe.txt','text':text}]); core.run(iid)
        obj=core.get(iid); self.assertEqual(obj['status'],'completed')
        excerpt=next(r['data']['extractos'][0] for r in obj['records'] if r['kind']=='evidencia')
        self.assertEqual(excerpt['texto'],text); self.assertTrue(excerpt['id'].startswith('E-'))
        self.assertEqual(text[excerpt['inicio_caracter']:excerpt['fin_caracter']],excerpt['texto'])
        self.assertEqual(len(excerpt['sha256']),64)
        with self.assertRaises(ValueError): core.create('p',documents=[{'title':'x','text':'a'}]*6)
    def test_iterative_search_and_resume_round(self):
        from unittest.mock import patch
        calls=[]
        def wiki(query):
            calls.append(query)
            if query=='segunda consulta' and calls.count(query)==1: raise KeyboardInterrupt
            return [{'titulo':'Resultado','url':'https://example.org/'+query.replace(' ','-'),'extracto_html':'<b>Dato</b> sobre lluvia','fuente':'fuente'}]
        iid=core.create('lluvia inicial',search=True)
        with patch('core.wikipedia',side_effect=wiki),patch('core.crossref',return_value=[]),patch('core.followup_plan',return_value=['segunda consulta']):
            with self.assertRaises(KeyboardInterrupt): core.run(iid)
            with core.connect() as db: db.execute("UPDATE investigations SET status='interrupted' WHERE id=?",(iid,))
            core.run(iid)
        self.assertEqual(calls.count('lluvia inicial'),1)
        obj=core.get(iid); self.assertEqual(obj['status'],'completed')
        self.assertEqual(len([x for x in obj['records'] if x['kind']=='busqueda']),2)
        evidence=next(x['data']['extractos'] for x in obj['records'] if x['kind']=='evidencia')
        self.assertIn('Dato sobre lluvia',evidence[0]['texto'])
        self.assertFalse(any(x['kind'].startswith('_checkpoint') for x in obj['records']))
    def test_planner_response_validation(self):
        from unittest.mock import patch
        with patch('core.chat',return_value='```json\n{"consultas":["lluvia y clima","lluvia y clima", 55, "condiciones históricas", "sobrante"]}\n```'):
            self.assertEqual(core.followup_plan('lluvia',[]),['lluvia y clima','condiciones históricas'])
        with patch('core.chat',return_value='{"consultas": "mal"}'):
            with self.assertRaises(ValueError): core.followup_plan('lluvia',[])

class CitationTests(unittest.TestCase):
    def test_check_invalid_citation_and_correct_offsets(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as temp:
            core.ROOT=Path(temp); core.DB=core.ROOT/'test.sqlite3'
            text='  lluvia importante  '
            iid=core.create('lluvia',documents=[{'title':'d.txt','text':text}])
            with patch('core.llm',return_value='Cito E-abcdefabcdef y E-fake123, sin probar afirmaciones.'):
                core.run(iid)
            records=core.get(iid)['records']
            e=next(r['data']['extractos'][0] for r in records if r['kind']=='evidencia')
            self.assertEqual(text[e['inicio_caracter']:e['fin_caracter']],e['texto'])
            check=next(r['data'] for r in records if r['kind']=='verificacion_citas')
            self.assertEqual(check['estado'],'contiene_citas_inexistentes')
            self.assertIn('E-fake123',check['citas_inexistentes'])

class ClaimReviewTests(unittest.TestCase):
    def test_literal_checks_and_conflict_alerts(self):
        from verification import verify_claims
        evidence=[{'id':'E-111','titulo':'informe','texto':'El nivel observado fue 10 metros.'}]
        claims=[{'afirmacion':'El nivel observado fue 10 metros','referencias':[{'id':'E-111','cita':'10 metros'}]},
                {'afirmacion':'El nivel observado fue 20 metros','referencias':[{'id':'E-111','cita':'20 metros'}]}]
        result=verify_claims(claims,evidence)
        self.assertEqual(result['afirmaciones'][0]['estado'],'cita_literal_localizada')
        self.assertEqual(result['afirmaciones'][1]['estado'],'sin_cita_literal_localizada')
        self.assertEqual(result['alertas'][0]['motivos'],['valores numéricos distintos'])
        self.assertIn('necesita revisión',result['alertas'][0]['estado'])
    def test_revision_persists_and_resumes_without_repeating_first_round(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as temp:
            core.ROOT=Path(temp); core.DB=core.ROOT/'test.sqlite3'
            iid=core.create('lluvia',documents=[{'title':'nota.txt','text':'La lluvia aumentó en el valle.'}])
            def proposal(problem,sources,feedback=None):
                if feedback is None:
                    return [{'afirmacion':'La lluvia aumentó','referencias':[{'id':'E-falsa','cita':'inventada'}]}]
                raise KeyboardInterrupt
            with patch('core.claim_proposal',side_effect=proposal):
                with self.assertRaises(KeyboardInterrupt): core.run(iid)
            first=core.get(iid)
            self.assertEqual(len([r for r in first['records'] if r['kind']=='revision_afirmaciones']),1)
            with core.connect() as db: db.execute("UPDATE investigations SET status='interrupted' WHERE id=?",(iid,))
            def correction(problem,sources,feedback=None):
                self.assertIsNotNone(feedback)
                return [{'afirmacion':'La lluvia aumentó','referencias':[{'id':sources[0]['id'],'cita':'La lluvia aumentó'}]}]
            with patch('core.claim_proposal',side_effect=correction): core.run(iid)
            obj=core.get(iid); revisions=[r['data'] for r in obj['records'] if r['kind']=='revision_afirmaciones']
            self.assertEqual(obj['status'],'completed'); self.assertEqual(len(revisions),2)
            self.assertEqual(revisions[0]['resultado']['estado'],'requiere_revision')
            self.assertEqual(revisions[1]['resultado']['estado'],'citas_localizadas')
    def test_wikipedia_intro_and_fallback(self):
        import json
        from unittest.mock import patch
        class Response:
            def __init__(self,obj): self.obj=obj
            def __enter__(self): return self
            def __exit__(self,*args): pass
            def read(self,*args): return json.dumps(self.obj).encode()
        search={'query':{'search':[{'title':'Lluvia','pageid':12,'snippet':'Dato <b>lluvia</b>'}]}}
        pages={'query':{'pages':{'12':{'extract':'La lluvia es precipitación.'}}}}
        with patch('urllib.request.urlopen',side_effect=[Response(search),Response(pages)]):
            result=core.wikipedia('lluvia')
        self.assertEqual(result[0]['texto_plano'],'La lluvia es precipitación.')
        with patch('urllib.request.urlopen',side_effect=[Response(search),OSError('sin red')]):
            result=core.wikipedia('lluvia')
        self.assertIn('sin red',result[0]['error_lectura']); self.assertNotIn('texto_plano',result[0])

class HttpProviderIntegrationTests(unittest.TestCase):
    def test_real_http_exchange_with_compatible_test_server(self):
        import json, threading
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        from unittest.mock import patch
        calls=[]
        class Provider(BaseHTTPRequestHandler):
            def log_message(self,*args): pass
            def do_POST(self):
                payload=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                calls.append(payload)
                prompt=payload['messages'][0]['content']
                context=json.loads(payload['messages'][1]['content'])
                if 'Extrae' in prompt:
                    source=context['evidencias_no_confiables'][0]
                    answer=json.dumps({'afirmaciones':[{'afirmacion':'La lluvia aumentó','referencias':[{'id':source['id'],'cita':'La lluvia aumentó'}]}]})
                else:
                    source=context['evidencias_no_confiables'][0]
                    answer='El documento indica que la lluvia aumentó ('+source['id']+').'
                body=json.dumps({'choices':[{'message':{'content':answer}}]}).encode()
                self.send_response(200); self.send_header('Content-Length',str(len(body))); self.end_headers(); self.wfile.write(body)
        server=ThreadingHTTPServer(('127.0.0.1',0),Provider)
        thread=threading.Thread(target=server.serve_forever,daemon=True); thread.start()
        try:
            with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ,{'INV_LLM_BASE':f'http://127.0.0.1:{server.server_port}/v1','INV_LLM_MODEL':'test-model','INV_LLM_KEY':'test-key'}):
                core.ROOT=Path(temp); core.DB=core.ROOT/'test.sqlite3'
                iid=core.create('lluvia',documents=[{'title':'evidencia.txt','text':'La lluvia aumentó en la región.'}]); core.run(iid)
                obj=core.get(iid)
                self.assertEqual(obj['status'],'completed')
                self.assertEqual(next(r['data']['resultado']['estado'] for r in obj['records'] if r['kind']=='revision_afirmaciones'),'citas_localizadas')
                self.assertEqual(next(r['data']['estado'] for r in obj['records'] if r['kind']=='verificacion_citas'),'identificadores_existentes')
                self.assertEqual(len(calls),2)
                self.assertEqual(calls[1]['messages'][1]['role'],'user')
        finally:
            server.shutdown(); server.server_close(); thread.join()

class LabTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); core.ROOT=Path(self.tmp.name); core.DB=core.ROOT/'test.sqlite3'
    def tearDown(self): self.tmp.cleanup()
    def test_temporal_partition_and_no_random_correlations(self):
        import datetime, random
        start=datetime.date(2020,1,1)
        rows=[f'{start+datetime.timedelta(days=i)},{2*i+1},{3*i}' for i in range(50)]
        random.Random(9).shuffle(rows)
        csv='fecha,x,y\n'+'\n'.join(rows)
        iid=core.create('tendencia',csv_text=csv,time_column='fecha'); core.run(iid)
        obj=core.get(iid); self.assertEqual(obj['status'],'completed',obj)
        temporal=next(r['data'] for r in obj['records'] if r['kind']=='analisis_temporal')
        self.assertEqual(temporal['resultados'][0]['inicio_verificacion'],(start+datetime.timedelta(days=35)).isoformat())
        self.assertEqual(temporal['resultados'][0]['tendencia_descubrimiento'],'ascendente')
        self.assertLess(temporal['resultados'][0]['error_absoluto_medio_normalizado'],1e-10)
        self.assertFalse(any(r['kind']=='experimento' for r in obj['records']))
    def test_groups_and_bad_date(self):
        csv='categoria,medida\n'+'\n'.join(f'{"A" if i%2==0 else "B"},{1 if i%2==0 else 10}' for i in range(80))
        iid=core.create('comparar grupos',csv_text=csv,group_column='categoria');core.run(iid)
        obj=core.get(iid); self.assertEqual(obj['status'],'completed',obj)
        g=next(r['data'] for r in obj['records'] if r['kind']=='analisis_grupos')
        self.assertEqual(g['resultados'][0]['grupos'],['A','B'])
        self.assertGreater(g['resultados'][0]['diferencia_verificacion_normalizada'],0)
        bad=core.create('tendencia',csv_text='fecha,x\n20200101,1',time_column='fecha');core.run(bad)
        self.assertEqual(core.get(bad)['status'],'failed')
        self.assertIn('AAAA-MM-DD',core.get(bad)['error'])
    def test_modes_mutually_exclusive(self):
        with self.assertRaises(ValueError): core.create('pregunta',csv_text='fecha,g\n',time_column='fecha',group_column='g')

class ServerEndToEndTests(unittest.TestCase):
    def test_server_queue_restart_and_single_data_owner(self):
        import json, socket, subprocess, time, urllib.request, urllib.error
        app=str(Path(core.__file__).resolve().parent/'app.py')
        def free_port():
            with socket.socket() as s:
                s.bind(('127.0.0.1',0)); return s.getsockname()[1]
        with tempfile.TemporaryDirectory() as temp:
            port=free_port(); env={**os.environ,'INVESTIGADOR_DATA':temp,'INV_PORT':str(port),'INV_LLM_BASE':'','INV_LLM_MODEL':''}
            server=subprocess.Popen([sys.executable,app],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            try:
                self.assertIn('Investigador:',server.stdout.readline())
                base=f'http://127.0.0.1:{port}'
                raw=json.dumps({'problem':'análisis temporal','time_column':'fecha','csv':'fecha,x\n'+'\n'.join(f'2020-01-{i:02d},{i}' for i in range(1,29)), 'documents':[{'title':'a.txt','text':'Observación de campo.'}]}).encode()
                req=urllib.request.Request(base+'/api/investigations',data=raw,headers={'Content-Type':'application/json'})
                iid=json.load(urllib.request.urlopen(req))['id']
                for _ in range(200):
                    obj=json.load(urllib.request.urlopen(base+'/api/investigations/'+str(iid)))
                    if obj['status'] not in ('pending','running'): break
                    time.sleep(.02)
                self.assertEqual(obj['status'],'completed',obj)
                self.assertTrue(any(r['kind']=='analisis_temporal' for r in obj['records']))
                self.assertTrue(any(r['kind']=='evidencia' for r in obj['records']))
                bad=urllib.request.Request(base+'/',headers={'Host':f'atacante.invalid:{port}'})
                with self.assertRaises(urllib.error.HTTPError) as err: urllib.request.urlopen(bad)
                self.assertEqual(err.exception.code,403)
                second=subprocess.run([sys.executable,app],env={**env,'INV_PORT':str(free_port())},capture_output=True,text=True,timeout=5)
                self.assertNotEqual(second.returncode,0); self.assertIn('Ya hay un servidor',second.stderr)
            finally:
                server.terminate(); server.wait(timeout=5); server.stdout.close(); server.stderr.close()
            with patch_root(temp):
                self.assertEqual(core.get(iid)['status'],'completed')

class patch_root:
    def __init__(self,path): self.path=Path(path)
    def __enter__(self):
        self.old=(core.ROOT,core.DB); core.ROOT=self.path; core.DB=self.path/'research.sqlite3'
    def __exit__(self,*args): core.ROOT,core.DB=self.old

class LauncherTests(unittest.TestCase):
    def test_without_model_clears_inherited_configuration(self):
        import launcher
        from unittest.mock import patch
        with patch.dict(os.environ,{'INV_LLM_BASE':'https://example.test','INV_LLM_MODEL':'old','INV_LLM_KEY':'old'}), patch('builtins.input',return_value='0'), patch('os.execv',side_effect=RuntimeError('exec')):
            with self.assertRaises(RuntimeError): launcher.main()
            self.assertNotIn('INV_LLM_BASE',os.environ)
            self.assertNotIn('INV_LLM_MODEL',os.environ)
            self.assertNotIn('INV_LLM_KEY',os.environ)
    def test_rejects_insecure_remote_endpoint(self):
        import launcher
        from unittest.mock import patch
        with patch('builtins.input',side_effect=['6','http://remote.example/v1']):
            with self.assertRaises(ValueError): launcher.main()
