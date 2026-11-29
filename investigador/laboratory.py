"""Experimentos descriptivos de series y grupos con partición separada."""
import datetime
import math
import random
import re
import statistics
from collections import Counter
from discovery import parse


def temporal(text, time_column):
    names, rows, columns = parse(text)
    if time_column not in names:
        raise ValueError('La columna de fecha indicada no existe en el CSV.')
    observations=[]
    missing_dates=0
    for i,row in enumerate(rows):
        raw=(row.get(time_column) or '').strip()
        if not raw:
            missing_dates+=1; continue
        try:
            # Explicitly require ISO calendar dates, avoiding ambiguous locale formats.
            if not re.fullmatch(r'\d{4}-\d{2}-\d{2}',raw): raise ValueError('Formato inválido')
            day=datetime.date.fromisoformat(raw)
        except ValueError:
            raise ValueError('La columna de fecha debe usar el formato AAAA-MM-DD.')
        observations.append((day.toordinal(),i))
    dates=sorted({d for d,_ in observations})
    if len(dates)<20: raise ValueError('El análisis temporal requiere al menos 20 fechas distintas.')
    split=dates[int(len(dates)*.7)]
    train=[(d,i) for d,i in observations if d<split]
    test=[(d,i) for d,i in observations if d>=split]
    results=[]
    for name,values in columns.items():
        if name==time_column: continue
        a=[(d,values[i]) for d,i in train if values[i] is not None]
        b=[(d,values[i]) for d,i in test if values[i] is not None]
        if len(a)<12 or len(b)<8: continue
        start=min(d for d,_ in a); span=max(d for d,_ in a)-start
        if not span: continue
        scale=max(abs(v) for _,v in a) or 1.0
        x=[(d-start)/span for d,_ in a]; y=[v/scale for _,v in a]
        mx=statistics.mean(x); my=statistics.mean(y)
        denom=sum((v-mx)**2 for v in x)
        if not denom: continue
        slope=sum((u-mx)*(v-my) for u,v in zip(x,y))/denom
        intercept=my-slope*mx
        try:
            errors=[]; baseline=[]
            for day,value in b:
                actual=value/scale
                expected=intercept+slope*(day-start)/span
                errors.append(abs(actual-expected)); baseline.append(abs(actual-my))
            mae=statistics.mean(errors); baseline_mae=statistics.mean(baseline)
            if not all(map(math.isfinite,(mae,baseline_mae,slope))): continue
        except (OverflowError,ValueError): continue
        results.append({'variable':name,'fecha_columna':time_column,'metodo':'regresión lineal cronológica',
                        'n_descubrimiento':len(a),'n_verificacion':len(b),
                        'inicio_verificacion':datetime.date.fromordinal(split).isoformat(),
                        'tendencia_descubrimiento':'ascendente' if slope>0 else 'descendente' if slope<0 else 'plana',
                        'error_absoluto_medio_normalizado':mae,'error_base_normalizado':baseline_mae,
                        'comparacion':'menor error que media de entrenamiento' if mae<baseline_mae else 'no supera la media de entrenamiento',
                        'estado':'evaluación descriptiva',
                        'limitaciones':'No demuestra causalidad ni significación; autocorrelación, estacionalidad y cambios externos pueden afectar la evaluación. Usar datos futuros adicionales.'})
    return {'columna_fecha':time_column,'fechas_distintas':len(dates),'filas_sin_fecha':missing_dates,
            'criterio':'División por fecha: primer 70% de fechas para ajustar; fechas posteriores para verificar. Fechas iguales nunca cruzan la división.',
            'resultados':results}


def groups(text, group_column):
    names,rows,columns=parse(text)
    if group_column not in names: raise ValueError('La columna de grupo indicada no existe en el CSV.')
    labels=[(r.get(group_column) or '').strip() for r in rows]
    counts=Counter(x for x in labels if x)
    if len(counts)<2 or len(counts)>20: raise ValueError('La columna de grupo requiere entre 2 y 20 categorías no vacías.')
    if any(len(x)>200 for x in counts): raise ValueError('Una etiqueta de grupo supera 200 caracteres.')
    indices=list(range(len(rows))); random.Random(2026).shuffle(indices)
    train,test=indices[:int(len(indices)*.7)],indices[int(len(indices)*.7):]
    results=[]
    for name,values in columns.items():
        if name==group_column: continue
        samples={label:[values[i] for i in train if labels[i]==label and values[i] is not None] for label in counts}
        eligible={label:vals for label,vals in samples.items() if len(vals)>=5}
        if len(eligible)<2: continue
        scale=max(abs(v) for vals in eligible.values() for v in vals) or 1.0
        means={label:statistics.mean(v/scale for v in vals) for label,vals in eligible.items()}
        low=min(means,key=means.get); high=max(means,key=means.get)
        ta=[values[i]/scale for i in test if labels[i]==low and values[i] is not None]
        tb=[values[i]/scale for i in test if labels[i]==high and values[i] is not None]
        if len(ta)<3 or len(tb)<3: continue
        try: delta=statistics.mean(tb)-statistics.mean(ta)
        except (OverflowError,ValueError): continue
        if not math.isfinite(delta): continue
        results.append({'variable':name,'grupo_columna':group_column,'grupos':[low,high],
                        'n_descubrimiento':[len(eligible[low]),len(eligible[high])],
                        'n_verificacion':[len(ta),len(tb)],'escala_descubrimiento':scale,
                        'diferencia_descubrimiento_normalizada':means[high]-means[low],
                        'diferencia_verificacion_normalizada':delta,
                        'estado':'evaluación descriptiva',
                        'limitaciones':'Los grupos se seleccionaron en descubrimiento; contraste descriptivo sin p-valor ni prueba causal. La división requiere observaciones independientes y no ajusta factores de confusión.'})
    return {'columna_grupo':group_column,'grupos':dict(counts),'criterio':'Seleccionar extremos de medias en descubrimiento; medir diferencia en datos reservados. Semilla 2026.', 'resultados':results}
