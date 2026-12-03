"""Conexión LLM multi-proveedor del MOTOR — clientes HTTP REALES.

Proveedores soportados (todos con tiers gratuitos):
  openrouter   https://openrouter.ai        (OpenAI-compatible, modelos :free)
  groq         https://api.groq.com         (OpenAI-compatible, muy rápido)
  gemini       https://generativelanguage.googleapis.com  (API nativa Google)
  cerebras     https://api.cerebras.ai      (OpenAI-compatible)
  together     https://api.together.xyz     (OpenAI-compatible)
  cloudflare   Workers AI (OpenAI-compatible, requiere account_id)
  huggingface  https://router.huggingface.co (OpenAI-compatible)
  ollama       http://127.0.0.1:11434       (local, sin clave)
  custom       cualquier endpoint OpenAI-compatible (LM Studio, etc.)

Solo urllib (stdlib): funciona en Termux sin pip. Reintentos con backoff
exponencial + jitter, caché de respuestas y registro de uso en SQLite.
"""

from __future__ import annotations

import json
import random
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass

USER_AGENT = "MOTOR-engine/1.0 (+https://github.com/alexsndersoto04-source/moon)"


class LLMError(RuntimeError):
    pass


@dataclass
class ProviderInfo:
    slug: str
    label: str
    kind: str            # "openai" | "gemini"
    base_url: str
    models: list[str]    # sugeridos (gratuitos cuando existen)
    key_url: str         # dónde conseguir la API key gratis
    needs_key: bool = True
    needs_account: bool = False


PROVIDERS: dict[str, ProviderInfo] = {
    "openrouter": ProviderInfo(
        "openrouter", "OpenRouter (modelos :free)", "openai",
        "https://openrouter.ai/api/v1",
        ["deepseek/deepseek-chat:free", "meta-llama/llama-3.3-70b-instruct:free",
         "google/gemini-2.0-flash-exp:free", "qwen/qwen-2.5-72b-instruct:free"],
        "https://openrouter.ai/keys"),
    "groq": ProviderInfo(
        "groq", "Groq (gratuito, ultrarrápido)", "openai",
        "https://api.groq.com/openai/v1",
        ["llama-3.3-70b-versatile", "openai/gpt-oss-120b", "deepseek-r1-distill-llama-70b"],
        "https://console.groq.com/keys"),
    "gemini": ProviderInfo(
        "gemini", "Google Gemini (tier gratuito)", "gemini",
        "https://generativelanguage.googleapis.com/v1beta",
        ["gemini-2.0-flash", "gemini-2.5-flash", "gemini-2.0-flash-lite"],
        "https://aistudio.google.com/apikey"),
    "cerebras": ProviderInfo(
        "cerebras", "Cerebras (gratuito, muy rápido)", "openai",
        "https://api.cerebras.ai/v1",
        ["llama3.3-70b", "deepseek-r1-distill-llama-70b"],
        "https://cloud.cerebras.ai"),
    "together": ProviderInfo(
        "together", "Together AI (modelos Free)", "openai",
        "https://api.together.xyz/v1",
        ["meta-llama/Llama-3.3-70B-Instruct-Turbo-Free", "Qwen/Qwen2.5-7B-Instruct-Turbo"],
        "https://api.together.xyz/settings/api-keys"),
    "cloudflare": ProviderInfo(
        "cloudflare", "Cloudflare Workers AI (free tier)", "openai",
        "https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/v1",
        ["@cf/meta/llama-3.3-70b-instruct-fp8-fast", "@cf/deepseek-ai/deepseek-r1-distill-qwen-32b"],
        "https://dash.cloudflare.com", needs_account=True),
    "huggingface": ProviderInfo(
        "huggingface", "Hugging Face Router", "openai",
        "https://router.huggingface.co/v1",
        ["meta-llama/Llama-3.1-8B-Instruct", "Qwen/Qwen2.5-7B-Instruct"],
        "https://huggingface.co/settings/tokens"),
    "ollama": ProviderInfo(
        "ollama", "Ollama local (sin clave, en tu dispositivo)", "openai",
        "http://127.0.0.1:11434/v1",
        ["llama3.2", "qwen2.5:7b", "mistral"],
        "", needs_key=False),
    "custom": ProviderInfo(
        "custom", "Personalizado (OpenAI-compatible)", "openai",
        "", ["(escribe base_url + modelo en config)"], "", needs_key=False),
}


# ---------------------------------------------------------------------- #
#  Utilidades JSON
# ---------------------------------------------------------------------- #

_FENCE_RE = re.compile(r"```(?:json|JSON)?\s*(.*?)```", re.DOTALL)


def extract_json(text: str):
    """Extrae el primer objeto/arreglo JSON balanceado de la respuesta."""
    if not text:
        return None
    candidates = []
    for m in _FENCE_RE.finditer(text):
        candidates.append(m.group(1).strip())
    candidates.append(text.strip())
    for cand in candidates:
        for opener, closer in (("{", "}"), ("[", "]")):
            start = cand.find(opener)
            if start < 0:
                continue
            depth = 0
            in_str = False
            esc = False
            for i in range(start, len(cand)):
                ch = cand[i]
                if in_str:
                    if esc:
                        esc = False
                    elif ch == "\\":
                        esc = True
                    elif ch == '"':
                        in_str = False
                    continue
                if ch == '"':
                    in_str = True
                elif ch == opener:
                    depth += 1
                elif ch == closer:
                    depth -= 1
                    if depth == 0:
                        blob = cand[start:i + 1]
                        try:
                            return json.loads(blob)
                        except json.JSONDecodeError:
                            try:
                                cleaned = re.sub(r",\s*([}\]])", r"\1", blob)
                                return json.loads(cleaned)
                            except json.JSONDecodeError:
                                break
    return None


# ---------------------------------------------------------------------- #
#  Cliente LLM
# ---------------------------------------------------------------------- #

class LLM:
    def __init__(self, config, knowledge=None):
        self.config = config
        self.knowledge = knowledge

    # ------------------------- resolución ---------------------------- #
    def resolve(self, provider: str | None = None) -> tuple[str, dict, ProviderInfo]:
        name = (provider or self.config.active_provider() or "").strip().lower()
        if not name:
            # primer proveedor con clave configurada y habilitado
            for slug in self.config.providers():
                cfg = self.config.provider(slug)
                info = PROVIDERS.get(slug)
                if info and cfg.get("api_key") and cfg.get("enabled", True):
                    name = slug
                    break
        if not name:
            raise LLMError(
                "No hay proveedor LLM configurado. Abre la interfaz → Configuración "
                "→ Proveedores, pega tu API key gratuita y activa un proveedor.")
        info = PROVIDERS.get(name)
        cfg = dict(self.config.provider(name))
        if info is None:
            raise LLMError(f"Proveedor desconocido: {name}")
        if info.needs_key and not cfg.get("api_key"):
            raise LLMError(
                f"El proveedor '{name}' requiere API key. Configúralo en "
                f"Interfaz → Configuración (gratis en: {info.key_url}).")
        if info.needs_account and "{account_id}" in (cfg.get("base_url") or info.base_url):
            if not cfg.get("account_id"):
                raise LLMError(
                    "Cloudflare requiere 'account_id' (lo ves en el dashboard de Cloudflare).")
        return name, cfg, info

    # --------------------------- chat -------------------------------- #
    def chat(self, messages: list[dict], *, provider: str | None = None,
             model: str | None = None, temperature: float | None = None,
             max_tokens: int | None = None, role: str = "general",
             use_cache: bool | None = None, timeout: float | None = None) -> dict:
        name, cfg, info = self.resolve(provider)
        model = model or cfg.get("model") or (info.models[0] if info.models else "")
        if not model:
            raise LLMError(f"Proveedor '{name}': indica un modelo (cfg o UI).")
        temperature = float(temperature if temperature is not None
                            else cfg.get("temperature", self.config.get("engine.temperature", 0.7)))
        max_tokens = int(max_tokens or cfg.get("max_tokens",
                                               self.config.get("engine.max_tokens", 2048)))
        timeout = float(timeout or self.config.get("engine.timeout", 90))
        retries = int(self.config.get("engine.retries", 3))
        cache_on = self.config.get("engine.llm_cache", True) if use_cache is None else use_cache

        chars_in = sum(len(str(m.get("content", ""))) for m in messages)
        hkey = None
        if cache_on and self.knowledge is not None:
            hkey = self.knowledge.cache_key(name, model, temperature, messages)
            cached = self.knowledge.cache_get(hkey)
            if cached is not None:
                self.knowledge.usage_record(name, model, role, chars_in, len(cached), True, 0)
                return {"text": cached, "provider": name, "model": model,
                        "ms": 0, "cached": True, "chars_in": chars_in, "chars_out": len(cached)}

        t0 = time.time()
        last_err: Exception | None = None
        for attempt in range(retries + 1):
            try:
                if info.kind == "gemini":
                    text = self._gemini_call(cfg, info, model, messages, temperature,
                                             max_tokens, timeout)
                else:
                    text = self._openai_call(cfg, info, name, model, messages, temperature,
                                             max_tokens, timeout)
                ms = int((time.time() - t0) * 1000)
                if cache_on and self.knowledge is not None and hkey:
                    self.knowledge.cache_set(hkey, name, model, text)
                if self.knowledge is not None:
                    self.knowledge.usage_record(name, model, role, chars_in, len(text), False, ms)
                return {"text": text, "provider": name, "model": model, "ms": ms,
                        "cached": False, "chars_in": chars_in, "chars_out": len(text)}
            except LLMError as exc:
                last_err = exc
                if exc.args and str(exc.args[0]).startswith(("AUTH", "BADREQ", "NOTFOUND")):
                    break  # errores no transitorios
                if attempt < retries:
                    wait = min(8.0, 1.5 ** attempt) + random.uniform(0, 0.4)
                    retry_after = getattr(exc, "retry_after", None)
                    if retry_after:
                        try:
                            wait = max(wait, float(retry_after))
                        except (TypeError, ValueError):
                            pass
                    time.sleep(wait)
            except Exception as exc:  # noqa: BLE001
                last_err = LLMError(f"ERROR de red: {exc}")
                if attempt < retries:
                    time.sleep(min(8.0, 1.5 ** attempt) + random.uniform(0, 0.4))
        raise LLMError(f"LLM falló tras {retries + 1} intentos: {last_err}")

    # ----------------------- transportes ------------------------------ #
    def _base_url(self, cfg: dict, info: ProviderInfo, provider_name: str) -> str:
        base = (cfg.get("base_url") or info.base_url).rstrip("/")
        if "{account_id}" in base:
            base = base.replace("{account_id}", str(cfg.get("account_id", "")))
        if provider_name == "custom" and not base:
            raise LLMError("BADREQ: el proveedor 'custom' necesita base_url en la config")
        return base

    def _headers(self, cfg: dict, info: ProviderInfo) -> dict:
        h = {"Content-Type": "application/json", "User-Agent": USER_AGENT}
        key = cfg.get("api_key")
        if key:
            h["Authorization"] = f"Bearer {key}"
        return h

    def _post(self, url: str, headers: dict, body: dict, timeout: float) -> dict:
        data = json.dumps(body).encode("utf-8")
        req = urllib.request.Request(url, data=data, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                payload = resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = exc.read().decode("utf-8", errors="replace")[:400]
            except Exception:  # noqa: BLE001
                pass
            if exc.code in (401, 403):
                raise LLMError(f"AUTH: clave API rechazada por el proveedor ({exc.code}). {detail}") from exc
            if 400 <= exc.code < 500:
                err = LLMError(f"BADREQ: el proveedor respondió {exc.code}. {detail}")
                err.code = exc.code
                raise err
            err = LLMError(f"HTTP {exc.code}: {detail}")
            err.retry_after = exc.headers.get("Retry-After") if exc.headers else None
            raise err
        except urllib.error.URLError as exc:
            raise LLMError(f"ERROR de red: {exc.reason}") from exc
        except TimeoutError as exc:
            raise LLMError("ERROR de red: timeout") from exc
        try:
            return json.loads(payload)
        except json.JSONDecodeError as exc:
            raise LLMError(f"BADREQ: respuesta no-JSON del proveedor: {payload[:200]}") from exc

    def _openai_call(self, cfg, info, provider_name, model, messages,
                     temperature, max_tokens, timeout) -> str:
        base = self._base_url(cfg, info, provider_name)
        body = {"model": model, "messages": messages, "temperature": temperature,
                "max_tokens": max_tokens}
        out = self._post(f"{base}/chat/completions", self._headers(cfg, info), body, timeout)
        try:
            return out["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError(f"BADREQ: formato de respuesta inesperado: {str(out)[:200]}") from exc

    def _gemini_call(self, cfg, info, model, messages, temperature, max_tokens, timeout) -> str:
        base = self._base_url(cfg, info, "gemini")
        key = cfg.get("api_key", "")
        system_parts, contents = [], []
        for m in messages:
            role = m.get("role", "user")
            text = str(m.get("content", ""))
            if role == "system":
                system_parts.append({"text": text})
            else:
                contents.append({"role": "model" if role == "assistant" else "user",
                                 "parts": [{"text": text}]})
        body: dict = {"contents": contents,
                      "generationConfig": {"temperature": temperature,
                                           "maxOutputTokens": max_tokens}}
        if system_parts:
            body["systemInstruction"] = {"parts": system_parts}
        url = f"{base}/models/{model}:generateContent"
        sep = "&" if "?" in url else "?"
        url = f"{url}{sep}key={key}"
        headers = {"Content-Type": "application/json", "User-Agent": USER_AGENT}
        out = self._post(url, headers, body, timeout)
        try:
            parts = out["candidates"][0]["content"]["parts"]
            return "".join(p.get("text", "") for p in parts)
        except (KeyError, IndexError, TypeError) as exc:
            err_msg = out.get("error", {}).get("message", str(out)[:200]) if isinstance(out, dict) else str(out)[:200]
            code = out.get("error", {}).get("code", 400) if isinstance(out, dict) else 400
            if code in (401, 403) or "API key" in str(err_msg):
                raise LLMError(f"AUTH: {err_msg}") from exc
            raise LLMError(f"BADREQ: {err_msg}") from exc

    # ------------------------ diagnóstico ----------------------------- #
    def test(self, provider: str | None = None) -> tuple[bool, str]:
        try:
            out = self.chat(
                [{"role": "system", "content": "Responde exactamente: OK"},
                 {"role": "user", "content": "¿Listo?"}],
                provider=provider, max_tokens=16, temperature=0.0,
                role="test", use_cache=False, timeout=30)
            return True, f"{out['provider']}/{out['model']} respondió: {out['text'][:80]!r}"
        except LLMError as exc:
            return False, str(exc)


# ---------------------------------------------------------------------- #
#  Prompts por rol (salida JSON estricta cuando aplica)
# ---------------------------------------------------------------------- #

SYSTEM_BASE = (
    "Eres el núcleo de razonamiento del MOTOR, un sistema industrial de resolución "
    "de problemas matemáticos. Responde con precisión total, sin relleno. "
    "Cuando se pida JSON, devuelve SOLO JSON válido (sin markdown)."
)


def prompt_chat(question: str, context: str = "") -> list[dict]:
    msgs = [{"role": "system", "content": SYSTEM_BASE}]
    if context:
        msgs.append({"role": "system", "content": "Contexto del sistema:\n" + context})
    msgs.append({"role": "user", "content": question})
    return msgs


def prompt_problem_generator(domain: str, difficulty: float, n: int,
                             avoid: list[str] | None = None) -> list[dict]:
    avoid_txt = ""
    if avoid:
        avoid_txt = ("\nEvita variantes de estos problemas ya resueltos:\n- "
                     + "\n- ".join(avoid[:8]))
    return [
        {"role": "system", "content": SYSTEM_BASE + " Generas problemas NUEVOS e inéditos."},
        {"role": "user", "content": (
            f"Genera {n} problemas de matemáticas del dominio '{domain}' con dificultad "
            f"{difficulty:.2f}/1.0 (0=fácil escolar, 1=investigación competitiva). "
            "Cada problema debe: (a) tener respuesta exacta verificable, (b) ser diferente "
            "de los comunes de libro de texto, (c) incluir en el payload la respuesta exacta "
            "como fracción o entero cuando sea posible.\n"
            "Devuelve JSON: {\"problems\": [{\"statement\": \"...\", \"answer\": \"...\", "
            "\"solution_sketch\": \"...\", \"domain\": \"" + domain + "\"}]}." + avoid_txt)},
    ]


def prompt_formulator(text: str) -> list[dict]:
    return [
        {"role": "system", "content": SYSTEM_BASE + (
            " Traduces problemas en lenguaje natural a ecuaciones exactas. "
            "Nunca resuelvas: solo formulas.")},
        {"role": "user", "content": (
            "Convierte este problema a un sistema de ecuaciones resoluble.\n"
            f"Problema: {text}\n\n"
            "Devuelve SOLO JSON: {\"unknown\": \"x\", \"equations\": [\"2x+3y=12\", ...], "
            "\"notes\": \"supuestos hechos\"}. Usa variables simples (x, y, z, w, t). "
            "Escribe cada ecuación en forma canónica con '=' y coeficientes enteros o "
            "fracciones racionales exactas (a/b). Sin comentarios fuera del JSON.")},
    ]


def prompt_critic(problem: str, answer: str, verification: str) -> list[dict]:
    return [
        {"role": "system", "content": SYSTEM_BASE + (
            " Auditas soluciones. Eres escéptico y verificas paso a paso.")},
        {"role": "user", "content": (
            "Evalúa esta resolución.\n"
            f"Problema: {problem}\n"
            f"Respuesta propuesta: {answer}\n"
            f"Verificación automática: {verification}\n\n"
            "Devuelve SOLO JSON: {\"verdict\": \"correct\"|\"incorrect\"|\"uncertain\", "
            "\"reason\": \"...\", \"corrected_answer\": \"...|null\"}.")},
    ]


def prompt_distiller(examples_text: str) -> list[dict]:
    return [
        {"role": "system", "content": SYSTEM_BASE + (
            " Destilas heurísticas reutilizables a partir de casos resueltos.")},
        {"role": "user", "content": (
            "Analiza estos casos (problema → solución verificada) y extrae patrones y "
            "heurísticas reutilizables y accionables para resolver problemas similares en el futuro.\n\n"
            f"{examples_text}\n\n"
            "Devuelve SOLO JSON: {\"heuristics\": [{\"rule\": \"...\", \"domain\": \"...\", "
            "\"why\": \"...\"}]} (máximo 6, cada una ≤ 30 palabras).")},
    ]
