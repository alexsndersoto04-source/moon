"""Comprobación determinista de citas y alertas de posible conflicto.

La coincidencia literal establece trazabilidad, no verdad ni implicación semántica.
"""
import re
from evidence import tokens

STOP={'para','sobre','entre','desde','hasta','este','esta','estos','estas','como','pero','más','menos','según','cual','donde','cuando','cada','datos','fuente','estudio','porque','sería','son','una','unos','unas','del','las','los','con','por','que','the','and','for','with','from','were','was','that','this'}
NUMBER=re.compile(r'(?<![\w])[-+]?\d+(?:[.,]\d+)?%?(?![\w])')
NEGATION={'no','nunca','ningún','ninguna','without','not','never'}


def verify_claims(claims, evidence):
    if not isinstance(claims,list): raise ValueError('Las afirmaciones deben ser una lista.')
    if len(claims)>8: raise ValueError('Se admiten hasta ocho afirmaciones por revisión.')
    catalog={x['id']:x for x in evidence if isinstance(x,dict) and 'id' in x}
    checked=[]
    for claim in claims:
        if not isinstance(claim,dict) or not isinstance(claim.get('afirmacion'),str): raise ValueError('Afirmación inválida.')
        statement=claim['afirmacion'].strip()
        refs=claim.get('referencias',[])
        if not statement or len(statement)>600 or not isinstance(refs,list) or len(refs)>5: raise ValueError('Afirmación o referencias inválidas.')
        checks=[]
        for ref in refs:
            if not isinstance(ref,dict) or not isinstance(ref.get('id'),str) or not isinstance(ref.get('cita'),str): raise ValueError('Referencia inválida.')
            eid=ref['id']; quote=ref['cita']
            if len(eid)>80 or len(quote)>500: raise ValueError('Referencia demasiado larga.')
            entry=catalog.get(eid)
            pos=entry['texto'].find(quote) if entry and quote else -1
            status='id_desconocido' if not entry else ('cita_vacía' if not quote.strip() else ('cita_no_encontrada' if pos<0 else 'coincidencia_literal'))
            checks.append({'id':eid,'cita':quote,'estado':status,'inicio_en_fragmento':pos if status=='coincidencia_literal' else None,
                           'url':entry.get('url') if entry else None,'titulo':entry.get('titulo') if entry else None})
        valid=any(c['estado']=='coincidencia_literal' for c in checks)
        checked.append({'afirmacion':statement,'referencias':checks,'estado':'cita_literal_localizada' if valid else 'sin_cita_literal_localizada',
                        'advertencia':'Coincidencia literal no demuestra que la cita implique la afirmación ni que la fuente sea correcta.'})
    alerts=[]
    for i,a in enumerate(checked):
        for j in range(i+1,len(checked)):
            b=checked[j]
            words_a=tokens(a['afirmacion'])-STOP; words_b=tokens(b['afirmacion'])-STOP
            overlap=words_a & words_b
            if len(overlap)<2: continue
            nums_a=set(NUMBER.findall(a['afirmacion'])); nums_b=set(NUMBER.findall(b['afirmacion']))
            neg_a=bool(set(re.findall(r'\w+',a['afirmacion'].casefold())) & NEGATION)
            neg_b=bool(set(re.findall(r'\w+',b['afirmacion'].casefold())) & NEGATION)
            reasons=[]
            if nums_a and nums_b and nums_a!=nums_b: reasons.append('valores numéricos distintos')
            if neg_a!=neg_b: reasons.append('diferencia de negación')
            if reasons:
                alerts.append({'afirmaciones':[i+1,j+1],'terminos_comunes':sorted(overlap),'motivos':reasons,
                               'estado':'posible conflicto; necesita revisión humana',
                               'limitaciones':'Los valores pueden referirse a períodos, poblaciones, unidades o contextos diferentes.'})
    invalid=sum(c['estado']!='cita_literal_localizada' or any(ref['estado']!='coincidencia_literal' for ref in c['referencias']) for c in checked)
    return {'afirmaciones':checked,'alertas':alerts,'afirmaciones_con_problemas':invalid,
            'estado':'sin_afirmaciones' if not checked else ('requiere_revision' if invalid else 'citas_localizadas'),
            'limites':'Comprueba citas literalmente y detecta señales simples; no verifica implicación semántica, independencia, contexto ni verdad.'}
