"""Asistente interactivo de configuración, sin guardar claves en disco."""
import getpass
import os
import sys
from pathlib import Path
from urllib.parse import urlsplit

PROVIDERS={
    '1':('OpenRouter','https://openrouter.ai/api/v1'),
    '2':('Groq','https://api.groq.com/openai/v1'),
    '3':('Cerebras','https://api.cerebras.ai/v1'),
    '4':('Gemini compatible','https://generativelanguage.googleapis.com/v1beta/openai'),
    '5':('Ollama local','http://127.0.0.1:11434/v1'),
}

def main():
    print('\nInvestigador local · configuración de IA\n')
    for number,(name,_) in PROVIDERS.items(): print(f'  {number}. {name}')
    print('  6. Otro proveedor compatible\n  0. Continuar sin configurar modelo\n')
    print('Los modelos, cuotas y planes gratuitos dependen de cada proveedor; comprueba sus condiciones.')
    choice=input('Selecciona [0]: ').strip() or '0'
    if choice=='0':
        for name in ('INV_LLM_BASE','INV_LLM_MODEL','INV_LLM_KEY'): os.environ.pop(name,None)
    else:
        if choice=='6': base=input('URL base compatible con Chat Completions: ').strip().rstrip('/')
        elif choice in PROVIDERS: base=PROVIDERS[choice][1]
        else: raise ValueError('Opción no válida.')
        parsed=urlsplit(base)
        if parsed.scheme not in ('https','http') or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError('URL del proveedor inválida.')
        if parsed.scheme=='http' and parsed.hostname not in ('localhost','127.0.0.1','::1'):
            raise ValueError('Usa HTTPS para proveedores remotos; HTTP solo se permite en localhost.')
        model=input('ID exacto del modelo: ').strip()
        if not model: raise ValueError('El ID del modelo es obligatorio.')
        key=getpass.getpass('Clave API (vacía si no es necesaria): ')
        os.environ.update({'INV_LLM_BASE':base,'INV_LLM_MODEL':model,'INV_LLM_KEY':key})
    print('\nAbre http://127.0.0.1:'+os.environ.get('INV_PORT','8765')+' en el navegador. Ctrl+C para salir.\n',flush=True)
    os.execv(sys.executable,[sys.executable,str(Path(__file__).resolve().parent/'app.py')])

if __name__=='__main__':
    try: main()
    except (KeyboardInterrupt,EOFError): print('\nCancelado.'); sys.exit(1)
    except ValueError as exc: print('Error:',exc,file=sys.stderr); sys.exit(1)
