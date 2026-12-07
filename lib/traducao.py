"""Tradutor compartilhado do bot.

Usa o endpoint público do Google Translate (gtx) porque o endpoint do
deep_translator (/m) responde 429 (rate limit) com frequência.
"""
import asyncio
import threading
import time

import requests

GTX_URL = "https://translate.googleapis.com/translate_a/single"
_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0 Safari/537.36"
    )
}
_TIMEOUT = 15
_TENTATIVAS = 3
_INTERVALO_MINIMO = 0.25

FLAGS = {
    "🇧🇷": "pt", "🇵🇹": "pt",
    "🇺🇸": "en", "🇬🇧": "en", "🇺🇲": "en", "🇨🇦": "en", "🇦🇺": "en",
    "🇪🇸": "es", "🇲🇽": "es", "🇪🇦": "es", "🇦🇷": "es", "🇨🇴": "es",
    "🇫🇷": "fr", "🇧🇪": "fr", "🇩🇪": "de", "🇦🇹": "de", "🇨🇭": "de",
    "🇮🇹": "it", "🇯🇵": "ja", "🇰🇷": "ko", "🇨🇳": "zh-CN", "🇹🇼": "zh-TW",
    "🇸🇬": "en", "🇮🇳": "hi", "🇷🇺": "ru", "🇺🇦": "uk", "🇵🇱": "pl",
    "🇹🇷": "tr", "🇸🇦": "ar", "🇪🇬": "ar", "🇮🇱": "iw", "🇮🇷": "fa",
    "🇳🇱": "nl", "🇧🇪": "nl", "🇸🇪": "sv", "🇳🇴": "no", "🇩🇰": "da",
    "🇫🇮": "fi", "🇨🇿": "cs", "🇸🇰": "sk", "🇭🇺": "hu", "🇷🇴": "ro",
    "🇬🇷": "el", "🇧🇬": "bg", "🇷🇸": "sr", "🇭🇷": "hr", "🇸🇮": "sl",
    "🇹🇭": "th", "🇻🇳": "vi", "🇮🇩": "id", "🇲🇾": "ms", "🇵🇭": "tl",
    "🇲🇲": "my", "🇰🇭": "km", "🇱🇦": "lo", "🇲🇳": "mn", "🇬🇪": "ka",
    "🇦🇲": "hy", "🇦🇿": "az", "🇰🇿": "kk", "🇺🇿": "uz", "🇰🇬": "ky",
    "🇹🇯": "tg", "🇹🇲": "tk", "🇪🇹": "am", "🇰🇪": "sw", "🇹🇿": "sw",
    "🇿🇦": "af", "🇮🇸": "is", "🇱🇹": "lt", "🇱🇻": "lv", "🇪🇪": "et",
    "🇲🇰": "mk", "🇦🇱": "sq", "🇧🇦": "bs", "🇲🇹": "mt", "🇮🇪": "ga",
    "🇱🇺": "lb", "🇾🇪": "ar", "🇶🇦": "ar", "🇦🇪": "ar", "🇰🇼": "ar",
    "🇧🇭": "ar", "🇴🇲": "ar", "🇯🇴": "ar", "🇱🇧": "ar", "🇸🇾": "ar",
    "🇮🇶": "ar", "🇱🇾": "ar", "🇩🇿": "ar", "🇲🇦": "ar", "🇹🇳": "ar",
    "🇸🇩": "ar", "🇴🇲": "ar",
}

_ALIASES = {
    # regionais
    "pt-br": "pt", "pt-pt": "pt", "br": "pt", "ptb": "pt", "portugal": "pt",
    "en-us": "en", "en-gb": "en", "us": "en", "gb": "en", "usa": "en",
    "es-mx": "es", "es-es": "es", "es-ar": "es", "mx": "es",
    "zh": "zh-CN", "zh-cn": "zh-CN", "zh-hans": "zh-CN", "zh-hant": "zh-TW",
    "jp": "ja", "jap": "ja", "kr": "ko", "korea": "ko", "sk": "sk",
    "he": "iw", "iw": "iw",
    # nomes em português
    "portugues": "pt", "português": "pt", "portuguese": "pt", "brasileiro": "pt",
    "ingles": "en", "inglês": "en", "english": "en",
    "espanol": "es", "español": "es", "spanish": "es",
    "frances": "fr", "français": "fr", "french": "fr",
    "alemao": "de", "alemão": "de", "german": "de",
    "italiano": "it", "italian": "it",
    "japones": "ja", "japonês": "ja", "japanese": "ja",
    "coreano": "ko", "korean": "ko",
    "chines": "zh-CN", "chinês": "zh-CN", "chinese": "zh-CN",
    "russo": "ru", "russian": "ru",
    "arabe": "ar", "árabe": "ar", "arabic": "ar",
    "holandes": "nl", "holandês": "nl", "dutch": "nl",
    "turco": "tr", "turkish": "tr",
    "polones": "pl", "polish": "pl",
    "sueco": "sv", "swedish": "sv",
    "filipino": "tl", "tagalog": "tl",
    "ucraniano": "uk", "ukrainian": "uk",
    "grego": "el", "greek": "el",
    "húngaro": "hu", "hungarian": "hu",
    "romeno": "ro", "romanian": "ro",
    "tcheco": "cs", "czech": "cs",
    "vietnamita": "vi", "vietnamese": "vi",
    "indonesio": "id", "indonesian": "id",
    "tailandes": "th", "thai": "th",
    "hebreu": "iw", "hebrew": "iw",
    "persa": "fa", "farsi": "fa",
    "hindi": "hi",
}

_lock = threading.Lock()
_ultima_requisicao = 0.0
_catalogo_cache = None


class IdiomaInvalido(ValueError):
    """Código de idioma não suportado."""


class LimiteRequisicoes(RuntimeError):
    """O Google respondeu 429 (rate limit)."""


class ErroTraducao(RuntimeError):
    """Falha genérica na tradução."""


def _catalogo():
    """Retorna ({código_lower: código}, {nome_lower: código}) — sem rede."""
    global _catalogo_cache
    if _catalogo_cache is None:
        from deep_translator import GoogleTranslator
        dados = GoogleTranslator().get_supported_languages(as_dict=True)
        codigos = {c.lower(): c for c in dados.values()}
        nomes = {n.lower(): c for n, c in dados.items()}
        _catalogo_cache = (codigos, nomes)
    return _catalogo_cache


def codigos_suportados():
    """Lista ordenada de códigos válidos."""
    codigos, _ = _catalogo()
    return sorted(codigos.values(), key=str.lower)


def normalizar_idioma(lang):
    """Converte entrada do usuário em um código válido. Levanta IdiomaInvalido."""
    bruto = (lang or "").strip()
    if not bruto:
        raise IdiomaInvalido("idioma vazio")
    if bruto in FLAGS:
        return FLAGS[bruto]
    chave = bruto.lower().replace("_", "-")
    if chave in _ALIASES:
        return _ALIASES[chave]
    codigos, nomes = _catalogo()
    if chave in codigos:
        return codigos[chave]
    if chave in nomes:
        return nomes[chave]
    raise IdiomaInvalido(bruto)


def _aguardar_intervalo():
    """Reserva um slot mínimo entre requisições (evita 429 em rajada)."""
    global _ultima_requisicao
    with _lock:
        agora = time.time()
        espera = _ultima_requisicao + _INTERVALO_MINIMO - agora
        _ultima_requisicao = max(agora, _ultima_requisicao + _INTERVALO_MINIMO)
    if espera > 0:
        time.sleep(espera)


def traduzir(texto, alvo, origem="auto"):
    """Traduz texto de forma síncrona. Usa asyncio.to_thread no código async."""
    texto = (texto or "").strip()
    if not texto:
        return ""

    alvo_c = normalizar_idioma(alvo)
    origem_c = "auto"
    if origem and str(origem).strip().lower() not in ("auto", "", "detectar"):
        origem_c = normalizar_idioma(origem)
    if origem_c != "auto" and origem_c.lower() == alvo_c.lower():
        return texto

    ultimo_erro = None
    for tentativa in range(_TENTATIVAS):
        _aguardar_intervalo()
        try:
            resp = requests.get(
                GTX_URL,
                params={"client": "gtx", "sl": origem_c, "tl": alvo_c, "dt": "t", "q": texto},
                headers=_HEADERS,
                timeout=_TIMEOUT,
            )
        except requests.RequestException as e:
            ultimo_erro = ErroTraducao(f"falha de rede: {e}")
            time.sleep(1.0 * (tentativa + 1))
            continue

        if resp.status_code == 429:
            ultimo_erro = LimiteRequisicoes("rate limit do Google Translate")
            time.sleep(2.0 * (tentativa + 1))
            continue
        if resp.status_code != 200:
            ultimo_erro = ErroTraducao(f"HTTP {resp.status_code}")
            time.sleep(1.0 * (tentativa + 1))
            continue

        try:
            dados = resp.json()
            blocos = dados[0] or []
            partes = [b[0] for b in blocos if b and b[0]]
        except (ValueError, IndexError, TypeError) as e:
            ultimo_erro = ErroTraducao(f"resposta inválida do Google: {e}")
            time.sleep(1.0 * (tentativa + 1))
            continue

        resultado = "".join(partes).strip()
        return resultado if resultado else texto

    if isinstance(ultimo_erro, LimiteRequisicoes):
        raise ultimo_erro
    raise ultimo_erro if ultimo_erro else ErroTraducao("falha desconhecida")


async def traduzir_async(texto, alvo, origem="auto"):
    """Versão não bloqueante de traduzir."""
    return await asyncio.to_thread(traduzir, texto, alvo, origem)
