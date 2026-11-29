"""Exploración reproducible con selección separada de la evaluación.

La selección inicial utiliza solo descubrimiento y experiencia anterior; las decisiones
posteriores pueden usar resultados reservados con corrección sobre todo el catálogo.
"""
import csv
import io
import math
import random
import statistics


def pearson(x, y):
    if len(x) < 3:
        return None
    # Normalización previa evita overflow con magnitudes muy grandes.
    sx, sy = max(map(abs, x)), max(map(abs, y))
    if not sx or not sy:
        return None
    x = [v / sx for v in x]
    y = [v / sy for v in y]
    mx, my = statistics.mean(x), statistics.mean(y)
    a, b = [v-mx for v in x], [v-my for v in y]
    den = math.sqrt(sum(v*v for v in a)*sum(v*v for v in b))
    return max(-1., min(1., sum(i*j for i,j in zip(a,b))/den)) if den else None


def ranks(values):
    order = sorted(range(len(values)), key=values.__getitem__)
    result = [0.] * len(values)
    i = 0
    while i < len(order):
        j = i + 1
        while j < len(order) and values[order[j]] == values[order[i]]:
            j += 1
        for k in range(i,j):
            result[order[k]] = (i+j-1)/2
        i = j
    return result


def coefficient(pairs, method):
    x, y = zip(*pairs)
    if method == 'spearman':
        x, y = ranks(x), ranks(y)
    return pearson(x, y)


def parse(text):
    reader = csv.DictReader(io.StringIO(text.lstrip('\ufeff')))
    names = reader.fieldnames or []
    if not names or any(not name or not name.strip() for name in names):
        raise ValueError('El CSV debe tener encabezados no vacíos.')
    if len(names) != len(set(names)) or len(names) > 40:
        raise ValueError('El CSV tiene columnas duplicadas o más de 40 columnas.')
    rows = []
    for row in reader:
        if None in row:
            raise ValueError('El CSV contiene filas con más campos que encabezados.')
        rows.append(row)
        if len(rows) > 10000:
            raise ValueError('El CSV supera 10 000 filas; divide el archivo.')
    columns = {}
    for name in names:
        values = []
        for row in rows:
            try:
                n = float(row[name]); values.append(n if math.isfinite(n) else None)
            except (ValueError, TypeError):
                values.append(None)
        if sum(v is not None for v in values) >= 8:
            columns[name] = values
    return names, rows, columns


def analyze(text, max_experiments=12, permutations=499, history=None, explore_associations=True):
    names, rows, columns = parse(text)
    summary = []
    for name, values in columns.items():
        a = [v for v in values if v is not None]
        # Scaled statistics keep valid finite inputs from overflowing.
        scale = max(map(abs,a)) or 1
        normalized = [v/scale for v in a]
        avg = statistics.mean(normalized)
        norm_sd = statistics.stdev(normalized)
        mean = avg*scale
        sd = norm_sd*scale
        summary.append({'variable':name,'n':len(a),'ausentes_o_no_numericos':len(values)-len(a),
                        'media':mean,'desviacion':sd if math.isfinite(sd) else None,
                        'min':min(a),'max':max(a),
                        'atipicos_3sd':sum(abs(v/scale-avg) > 3*norm_sd for v in a) if sd and math.isfinite(sd) else 0})
    # Same row split for all variables; missing values never move between sets.
    indices = list(range(len(rows)))
    random.Random(2026).shuffle(indices)
    cut = int(len(indices)*.7)
    train_indices, test_indices = indices[:cut], indices[cut:]
    candidates = []
    for i, name in enumerate(columns if explore_associations else []):
        for other in list(columns)[i+1:]:
            pairs = [(columns[name][j], columns[other][j]) for j in train_indices
                     if columns[name][j] is not None and columns[other][j] is not None]
            if len(pairs) < 12:
                continue
            for method in ('pearson','spearman'):
                value = coefficient(pairs,method)
                if value is not None and abs(value) >= .5:
                    candidates.append({'variables':[name,other], 'metodo':method,
                                       'r_descubrimiento':value, 'n_descubrimiento':len(pairs)})
    # Bayesian-smoothed descriptive success rate; ordering only, not a validity claim.
    history = history or {}
    weights = {}
    for method in ('pearson','spearman'):
        item=history.get(method,{})
        n=item.get('experimentos',0); successes=item.get('apoyo_provisional',0)
        weights[method]=(successes+1)/(n+2)
    candidates.sort(key=lambda c: abs(c['r_descubrimiento'])*(.85+.3*weights[c['metodo']]), reverse=True)
    pending = candidates[:]
    tested = []
    decisions = []
    universe = len(candidates)
    while pending and len(tested)<max_experiments:
        c=pending.pop(0)
        index=len(tested)
        a,b = c['variables']
        pairs = [(columns[a][j],columns[b][j]) for j in test_indices
                 if columns[a][j] is not None and columns[b][j] is not None]
        value = coefficient(pairs,c['metodo']) if len(pairs)>=8 else None
        pvalue = None
        if value is not None:
            x,y = zip(*pairs)
            if c['metodo'] == 'spearman': x,y = ranks(x),ranks(y)
            rng=random.Random(2026+index); extreme=0
            for _ in range(permutations):
                shuffled=list(y); rng.shuffle(shuffled)
                rp=pearson(x,shuffled)
                if rp is not None and abs(rp)>=abs(value)-1e-12: extreme+=1
            pvalue=(extreme+1)/(permutations+1)
        adjusted = min(1., pvalue*universe) if pvalue is not None else None
        consistent = value is not None and value*c['r_descubrimiento']>0 and abs(value)>=.3
        c.update({'n_total':c['n_descubrimiento']+len(pairs), 'n_verificacion':len(pairs),
                  'r_verificacion':value, 'p_permutacion':pvalue, 'p_bonferroni':adjusted,
                  'permutaciones':permutations,'semilla_particion':2026,
                  'estado':'apoyo_provisional' if consistent and adjusted is not None and adjusted<=.05 else ('inconcluso' if value is None else 'sin_apoyo_suficiente'),
                  'limitaciones':'Asociación no implica causalidad. La partición aleatoria presupone observaciones independientes; replicar con datos externos. No se prueba novedad.'})
        tested.append(c)
        # If the result fails, compare the same relationship under the alternative
        # method when that candidate passed discovery criteria. All alternatives
        # count in the multiplicity correction, including those not executed.
        alternative = next((item for item in pending if item['variables']==c['variables'] and item['metodo']!=c['metodo']),None)
        if c['estado'] != 'apoyo_provisional' and alternative is not None:
            pending.remove(alternative); pending.insert(0,alternative)
            decision='Priorizar el método alternativo para la misma pareja tras resultado no concluyente o sin apoyo.'
        else:
            decision='Continuar con el candidato de mayor prioridad disponible.'
        decisions.append({'iteracion':index+1,'variables':c['variables'],'metodo':c['metodo'],
                          'resultado':c['estado'],'siguiente_decision':decision})
    return {'filas':len(rows),'columnas':names,'resumen':summary,'candidatos':tested,
            'plan':{'particion':'70% descubrimiento / 30% verificación, por fila', 'semilla':2026,
                    'metodos':['pearson','spearman'], 'candidatos_seleccionados':len(candidates),
                    'experimentos_ejecutados':len(tested),'max_experimentos':max_experiments,
                    'correccion':'Bonferroni sobre todo el catálogo candidato, incluidas alternativas no ejecutadas',
                    'pesos_historicos':weights,'decisiones':decisions,
                    'seleccion':'Asociación en descubrimiento ponderada por experiencia histórica; se prioriza alternativa tras resultado sin apoyo. Mínimo 12 pares y 0,5',
                    'limitaciones':'No usar partición aleatoria para series temporales, observaciones repetidas o agrupadas.' if explore_associations else 'Asociaciones aleatorias desactivadas en modo temporal.'}}
