# Respostas sintéticas, só para o executável de testes de Swift.
import json,sys
def reply(kind,**kw): print(json.dumps(dict(kind=kind,**kw)),flush=True)
rows=[dict(id='falso'+str(n),disk='fake'+str(n),label='SD de teste',capacity='128 GB',
           bus='virtual',reader='Simulador',used='1 MB',detail='Apenas simulação') for n in range(4)]
listed=rows.copy()
omit_review_once=False
for line in sys.stdin:
    p=json.loads(line)
    if p['op']=='write' and p['source']=='/missing-readback':
        assert p['approved']=='APAGAR' and p['format']=='mister'
        assert p['eraseMode']=='quick' and p['verification']=='full'
        assert p['items']==[dict(cid='falso1',disk='fake1',receipt='')]
        # A legacy or truncated completion has a byte count, but no receipt.
        reply('done',job=p['job'],cid='falso1',phase='Simulação',fraction=1,bytes=99)
        continue
    if p['op']=='write' and p['source']=='/live-test':
        assert p['approved']=='APAGAR' and p['format']=='mister'
        assert p['eraseMode']=='quick' and p['verification']=='full'
        assert [i['disk'] for i in p['items']]==['fake0','fake1']
        live_job=p['job']
        live_changes=[('falso0',False),('falso0',True),('falso0',False)]
        for target in ('falso0','falso1'):
            reply('readback',job=live_job,cid=target,readbackStage='copy',readback=True,phase='')
            reply('progress',job=live_job,cid=target,phase='A copiar a MiSTer',fraction=.61)
        reply('readback',job='stale',cid='falso1',readbackStage='closed',readback=False)
        continue
    if p['op']=='setReadback':
        target,value=live_changes.pop(0)
        assert p==dict(op='setReadback',job=live_job,cid=target,enabled=value)
        if not live_changes:
            for target,verified in [('falso0',False),('falso1',True)]:
                reply('readback',job=live_job,cid=target,readbackStage='closed',readback=verified)
                reply('progress',job=live_job,cid=target,phase='A ejetar o cartão',fraction=.995)
                reply('done',job=live_job,cid=target,readback=verified,phase='Cartão preparado e ejetado',
                      fraction=1,detail='OK' if verified else 'Sem verificação do destino.',bytes=12345)
        else:
            reply('readback',job=live_job,cid=target,readbackStage='copy',readback=value)
            if value:
                for target in ('falso0','falso1'):
                    reply('readback',job=live_job,cid=target,readbackStage='verify',readback=True)
                    reply('progress',job=live_job,cid=target,phase='A verificar o cartão',fraction=.85)
        continue
    # The write options belong only to an explicitly approved request.
    if p['op'] in ('write','fullFormat','clone'):
        assert p['approved']=='APAGAR'
        actual=(p.pop('eraseMode'),p.pop('verification'))
        expected=('full','data') if p['op']=='fullFormat' else ('quick','data')
        if p['op']=='write':
            if p['format']=='image':
                assert p['source'].endswith('/MiSTer.img.gz') and len(p['items'])==1
                assert p['items'][0]['disk']=='fake3'
                expected=('quick','off')
            else:
                assert p['format']=='mister' and len(p['items'])==4
                expected=('quick','full')
        assert actual==expected,(p['op'],actual,expected)
    else:
        assert not {'eraseMode','verification','approved'}.intersection(p)
    if p['op']=='eject':
        assert set(p)=={'op','job','language','cid','disk'} and p['language']=='en'
        assert any(row['id']==p['cid'] and row['disk']==p['disk'] for row in listed)
        reply('ejected',job='stale',cid=p['cid'],state='done')
        reply('ejected',job=p['job'],cid='wrong',state='done')
        if p['disk']=='fake1':
            reply('ejected',job=p['job'],cid=p['cid'],state='error',detail='busy')
        elif p['disk']=='fake3':
            reply('rejected',job=p['job'],detail='busy')
        else:
            assert p['disk']=='fake2'
            listed=[row for row in listed if row['id']!=p['cid']]
            reply('ejected',job=p['job'],cid=p['cid'],state='done',detail='Cartão ejetado.')
        continue
    if p['op']=='validateSource':
        assert set(p)=={'op','job','source','format','language'} and p['source']=='/no-card.tar.gz'
        reply('sourceProgress',job='stale',phase='A extrair a cópia',fraction=.98,detail='Stale extraction filename')
        reply('sourceProgress',job=p['job'],phase='A extrair a cópia',fraction=.31,detail='partition-layout.txt')
        reply('sourceProgress',job=p['job'],phase='A verificar os ficheiros',fraction=.8)
        reply('sourceVerified',job=p['job'],phase='Origem verificada',fraction=1,detail='6 ficheiros · 8,4 MB')
        continue
    if p['op']=='list':
        # A list already begun while fake1 was occupied omits it, even if
        # verification happened to finish before the list reached the UI.
        reply('cards',cards=[r for r in listed if not omit_review_once or r['id']!='falso1'])
        omit_review_once=False
    elif p['op']=='fullFormat':
        assert p.pop('protectSource')=='/dummy/disc.img'
        assert set(p)=={'op','job','language','approved','items'} and p['language']=='en'
        assert p['items']==[dict(disk='fake0',cid='falso0')] and p['approved']=='APAGAR'
        reply('progress',job=p['job'],cid='falso0',fraction=.96,phase='A verificar o volume exFAT')
        reply('progress',job=p['job'],cid='falso0',fraction=.995,phase='A confirmar a montagem',detail='MISTER_SD · exFAT')
        listed[0]=dict(rows[0],id='mounted-same-reader',label='MISTER_SD')
        reply('done',job=p['job'],cid='falso0',fraction=1,phase='Cartão formatado e montado',mountedID=listed[0]['id'],
              detail='MISTER_SD · exFAT · Sem instalação MiSTer. · Usa Ejetar ou o Finder antes de retirar o cartão.',bytes=0)
    elif p['op']=='probeAccess':
        assert set(p)=={'op','language','items','job'} and len(p['items'])==1
        item=p['items'][0]
        assert item['disk'].startswith('fake')
        if item['cid'] in ('falso1','mounted-same-reader'):
            reply('accessPending',job=p['job'],cid=item['cid'])
        else:
            reply('verified',job=p['job'],cid=item['cid'],fraction=1,phase='Leitura autorizada',
                  detail='Primeiro setor lido. Nenhum dado foi gravado.')
    elif p['op']=='testAccess':
        assert set(p)=={'op','language','items','job'} and p['items']==[dict(disk='fake0',cid='falso0')]
        reply('verified',job=p['job'],cid='falso0',fraction=1,phase='Leitura autorizada',
              detail='Primeiro setor lido. Nenhum dado foi gravado.')
    elif p['op']=='listBackup':
        reply('backupCards',cards=[dict(rows[0],id='read-only-test')])
    elif p['op']=='listClone':
        reply('cloneCards',sources=[dict(rows[0],id='read-clone')],cards=rows)
    elif p['op'] in ('analyseClone','clone'):
        assert p['reader']==dict(disk='fake0',cid='read-clone')
        assert p['items']==[dict(disk='fake1',cid='falso1')]
        assert 'source' not in p and 'target' not in p
        if p['op']=='analyseClone':
            assert 'approved' not in p and 'receipt' not in p
            reply('verified',job=p['job'],cid='falso1',fraction=1,phase='Clonagem analisada',
                  detail='27 541 ficheiros · 8,8 GB',bytes=8807035218,receipt='c'*64)
        else:
            assert p['approved']=='APAGAR' and p['receipt']=='c'*64
            reply('done',job=p['job'],cid='falso1',fraction=1,readback=True,phase='Cartão preparado e ejetado',
                  detail='27 541 ficheiros verificados · 8,8 GB',bytes=8807035218)
    elif p['op']=='backup':
        assert set(p)=={'op','language','target','items','job'}
        assert p['items']==[dict(disk='fake0',cid='read-only-test')]
        assert p['target'].endswith('.img.gz')
        reply('progress',job=p['job'],cid='read-only-test',fraction=.45,phase='A ler o cartão',detail='128 GB')
        reply('progress',job=p['job'],cid='read-only-test',fraction=.72,phase='A verificar o backup',detail='128 GB')
        reply('done',job=p['job'],cid='read-only-test',fraction=1,phase='Backup verificado',detail='Cartão ejetado.',bytes=128000000000,receipt='f'*64)
    elif p['op']=='release':
        reply('released')
    elif p['op'] in ['validate','write']:
        assert all(x['disk'].startswith('fake') for x in p['items'])
        if p['op']=='validate' and p['source']=='/scan-race':
            assert len(p['items'])==1 and p['items'][0]['cid']=='falso1'
            omit_review_once=True
            reply('rejected',job='retired-probe',detail='stale refusal')
        for j in p['items']:
            reply('progress',job=p['job'],cid=j['cid'],fraction=.59,phase='Teste',detail='Apenas simulação',speed=1000000,eta=10)
        for j in reversed(p['items']):
            if p['op']=='validate':
                reply('verified',job=p['job'],cid=j['cid'],fraction=1,phase='Teste de origem',detail='OK',receipt='fake')
            else:
                assert p.get('approved')=='APAGAR' and j.get('receipt')=='fake'
                if actual==('quick','off'):
                    reply('done',job=p['job'],cid=j['cid'],fraction=1,readback=False,phase='Imagem gravada e ejetada',
                          detail='No readback',bytes=125829120)
                    continue
                good=j['disk']!='fake1'
                reply('done' if good else 'error',job=p['job'],cid=j['cid'],fraction=1,readback=good,phase='Simulação',detail='OK' if good else 'Falha simulada',bytes=8807035218 if good else 0)
