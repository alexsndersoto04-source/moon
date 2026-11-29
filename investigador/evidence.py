"""Extracción y recuperación léxica de evidencia, sin ejecutar documentos."""
import hashlib
import math
import re
from html.parser import HTMLParser

TOKEN=re.compile(r'[^\W_]{3,}',re.UNICODE)

class TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts=[]
    def handle_data(self,data): self.parts.append(data)


def plain(text):
    parser=TextExtractor()
    parser.feed(text or '')
    return ' '.join(' '.join(parser.parts).split())


def tokens(text):
    return set(TOKEN.findall(text.casefold()))


def document_source(title,text):
    return {'tipo':'documento_usuario','titulo':title,'texto':text,
            'sha256':hashlib.sha256(text.encode('utf-8')).hexdigest(),
            'procedencia':'Archivo proporcionado por el usuario; contenido no verificado.'}


def source_text(source):
    # Crossref abstracts and Wikipedia snippets can contain markup.
    return source.get('texto_plano') or plain(source.get('resumen') or source.get('extracto_html') or '')


def retrieve(problem, documents, sources, limit=12):
    entries=[]
    for doc in documents:
        text=doc['texto']
        for start in range(0,len(text),800):
            fragment=text[start:start+800]
            content=fragment.strip()
            if content:
                left=len(fragment)-len(fragment.lstrip())
                entries.append({'tipo':'documento_usuario','titulo':doc['titulo'],'sha256':doc['sha256'],
                                'inicio_caracter':start+left,'fin_caracter':start+left+len(content), 'texto':content,
                                'procedencia':doc['procedencia']})
    for source in sources:
        text=source_text(source)
        if text:
            digest=hashlib.sha256(text.encode('utf-8')).hexdigest()
            for start in range(0,len(text),800):
                fragment=text[start:start+800]
                content=fragment.strip()
                if not content: continue
                left=len(fragment)-len(fragment.lstrip())
                entries.append({'tipo':'fuente_externa','titulo':source.get('titulo','Sin título'),
                                'url':source.get('url'),'doi':source.get('doi'), 'sha256':digest,
                                'inicio_caracter':start+left,'fin_caracter':start+left+len(content), 'texto':content,
                                'procedencia':source.get('fuente','Fuente no verificada')})
    if not entries: return []
    termsets=[tokens(x['texto']+' '+x['titulo']) for x in entries]
    query=tokens(problem)
    counts={term:sum(term in terms for terms in termsets) for term in query}
    for entry,terms in zip(entries,termsets):
        score=sum(math.log((len(entries)+1)/(counts[t]+1))+1 for t in query if t in terms)
        key='|'.join((entry.get('sha256',''),str(entry.get('inicio_caracter','')),entry.get('url') or '',entry['texto']))
        entry['id']='E-'+hashlib.sha256(key.encode()).hexdigest()[:12]
        entry['relevancia_lexica']=round(score,4)
        entry['estado']='extracto; no verificado'
    entries.sort(key=lambda entry:entry['relevancia_lexica'],reverse=True)
    return entries[:limit]
