"""Geração de apresentações por SLM sobre a SlideDSL Alto.

Etapas (cada chamada do modelo é pequena, o que favorece modelos de 1–8B):

1. Pesquisa opcional (`research.py`) → dossiê com fatos F1..Fn e trechos literais.
2. Roteiro: uma chamada escolhe, para cada slide, o tipo, a mensagem (tese) e os fatos
   que a sustentam. O schema só oferece IDs de fatos reais e esconde tipos que exigem
   dados (`numeros`, `grafico`, `citacao`) quando não há fatos.
3. Conteúdo: uma chamada por slide, com contrato editorial (mensagem → evidência →
   exemplo → ressalva nas notas). Três modos:
   - `json`: JSON Schema por tipo de slide (Ollama, llama.cpp, OpenAI);
   - `gramatica`: o SLM escreve SlideDSL Alto restrito pela GLC convertida em GBNF
     (llama.cpp) — a saída é sintaticamente válida por construção;
   - `direto`: SlideDSL Alto livre, validada pelo parser e reparada com diagnósticos.
4. Validação A0xx + verificação de layout (A010) e reparo localizado (até N vezes).
5. Best-of-N: gera N candidatos por slide e escolhe pela pontuação de qualidade.
6. Compilação: SlideDSL Alto → SlideDSL 1.1 → regras de design → PPTX editável.
"""

from collections import Counter
from dataclasses import dataclass, field
import json
import re
from pathlib import Path
from typing import Callable

from .alto import (
    DESCRIPTIONS,
    LIMITS,
    SLIDE_KINDS,
    AltoDeck,
    AltoSlide,
    Bar,
    Item,
    Milestone,
    Side,
    Value,
    parse_alto,
    print_alto,
    print_slide,
    validate_alto,
)
from .alto_layout import alto_to_ast
from .diagnostics import Diagnostic, DSLException
from .models.base import generate_text
from .repetition import alto_blocks, repetition_pairs, sibling_repetitions, tokens
from .editorial import capitalize_visible, normalized, proper_words, sentence_case

DATA_KINDS = {"numeros", "grafico", "citacao", "linha_do_tempo"}
# Tipos que o roteiro pode escolher: os da Alto e "ciclo" (etapas com cycle; o compilador desenha em círculo).
GEN_KINDS = (*SLIDE_KINDS, "ciclo")
CICLO_LIMITS = ("items", 3, 5)
PATH_WORDS = {
    "items": "itens",
    "label": "rotulo",
    "detail": "detalhe",
    "values": "valores",
    "value": "valor",
    "sides": "lados",
    "name": "nome",
    "milestones": "marcos",
    "date": "data",
    "bars": "barras",
    "title": "titulo",
    "subtitle": "subtitulo",
    "text": "texto",
    "author": "autor",
    "caption": "legenda",
    "unit": "unidade",
    "sources": "fontes",
    "notes": "notas",
    "image_query": "busca_imagem",
    "image": "busca_imagem",
}
# Caminhos de truncamento já vêm com as chaves do JSON em português.
PATH_WORDS.update({v: v for v in list(PATH_WORDS.values())})

# ---------------------------------------------------------------------------
# Prompts

OUTLINE_SYSTEM = """Você é um roteirista de apresentações. Planeje o deck slide a slide.
Em decks com menos de 8 slides, evite secao: prefira conteúdo que avance a mensagem.
Para cada slide escolha o TIPO que melhor comunica a mensagem:
{kinds}
Regras:
- O primeiro slide é capa e o último é conclusao.
- "mensagem" é uma AFIRMAÇÃO específica que o slide prova (não um tema): uma frase com
  verbo sobre o assunto do pedido, que diz o que acontece, quando ou por quê; nunca só o nome de um tema.
- "objetivo" diz que evidência, exemplo ou comparação sustenta a mensagem.
- "fatos" lista os IDs de fatos da pesquisa que sustentam o slide; não repita o mesmo
  fato em muitos slides. Prefira slides com números, datas e exemplos reais.
- Varie os tipos; não use o mesmo tipo em dois slides seguidos (exceto se inevitável).
- "mensagem" com até 45 caracteres, em caixa de frase: ela vira o título do slide.
- Cada slide responde a uma PERGUNTA distinta; escreva essa pergunta no objetivo.
  Não volte a explicar um mecanismo já coberto; conclusão sintetiza decisões.
- Escolha composição pelo conteúdo: etapas só para ações realmente sequenciais,
  linha_do_tempo só para cronologia datada. Ideias paralelas são tópicos/comparação.
  Comparação só quando o slide contrasta duas alternativas do mesmo tipo.
- Assuma público brasileiro, salvo indicação contrária. Afirmações sobre orientação
  solar, clima ou legislação exigem contexto geográfico; não universalize.
- Se houver TÓPICOS OBRIGATÓRIOS, cada um deve aparecer em "topicos" de pelo menos um
  slide do meio (nem capa, nem só na conclusão).
- Os fatos só sustentam o que dizem: não use uma estatística de mercado para justificar
  uma decisão técnica, nem um caso de uma empresa como regra geral.
- TODO slide responde à pergunta do pedido. Fato que não trata do assunto central fica
  de fora; nunca crie um slide só porque há um fato sobre outro tema.
- Com documentos, use somente fatos fornecidos sobre o projeto: não invente nomes,
  números, resultados ou funcionalidades. Documento tem prioridade sobre internet.
  Cada afirmação do roteiro deve apontar, em "fatos", os IDs dos fatos que a sustentam.
Responda só JSON, em português do Brasil."""

# Os exemplos deste prompt não têm assunto copiável (09/12/2026: "a plataforma cresceu 30%" apareceu num deck de vulcões
# do 0.6B). A regra do sujeito/número/período continua com exemplo entre aspas, com "X" e "Y" no lugar do sujeito: a
# versão só com proibições ("não troque quem fez a ação, não arredonde…") fez o 4B estragar palavras ao copiar a resposta
# no reparo ("vacina-ção", "essencia-ais", "-8 horas") em 9 de 61 reparos repetidos; com "X"/"Y", 0 de 61 (09/12/2026).
CONTENT_SYSTEM = """Você escreve o conteúdo de UM slide de uma apresentação profissional.
Contrato editorial:
- O título é a mensagem do slide: uma afirmação completa, com até 45 caracteres,
  em caixa de frase (preserve siglas e nomes próprios). Para imagem, até 32 caracteres.
- Cada item tem "rotulo" (2 a 5 palavras em português natural, preserve artigos e preposições,
  sem repetir o título nem o cabeçalho da coluna) e "detalhe": UMA frase
  completa, com sujeito e verbo, de 8 a 22 palavras, que explica o rótulo com algo
  concreto (número, nome, data, exemplo ou condição). Não escreva cenário solto como
  "uma casa com telhado inclinado"; escreva o que acontece nele e por quê.
- Ao usar um fato, mantenha o mesmo sujeito, número e período do fato: "X cresceu
  30%" não vira "Y cresceu 30%"; "nos anos 1970" não vira "em 1970".
- Proibido detalhe genérico como "facilita a manutenção" ou "melhora o desempenho"
  sem dizer quanto, onde, para quem ou em que condição.
- Use SOMENTE números e datas presentes nos fatos fornecidos e cite seus IDs em
  "fontes". Sem fato numérico, use exemplos qualitativos nomeados — nunca invente dados.
- "notas" são 2 a 4 frases para o apresentador: o raciocínio, o exemplo e a ressalva.
- Nunca invente empresas, pessoas, produtos, datas ou estatísticas. Nomes próprios e
  números só podem vir dos fatos. Sem fatos, use exemplos do próprio assunto do pedido,
  descritos de forma genérica (sem nome de empresa ou pessoa), e as condições em que valem.
- Dados de projeto devem vir dos fatos documentais, que têm prioridade sobre a web.
  Liste em "fontes" o ID do fato de toda afirmação factual, inclusive qualitativa.
- Não escreva IDs de fatos (F1, F2...) no texto visível; eles vão só em "fontes".
- Escreva em português do Brasil, com acentos corretos."""

CONTENT_SYSTEM += """
- Público brasileiro salvo pedido contrário. Afirmações que dependem de lugar (clima,
  orientação geográfica, leis, preços) devem dizer o contexto; evite regras universais.
- Responda somente à pergunta deste slide, sem explicar novamente o já coberto.
- Nunca use gráfico ou números como decoração. Etapas exigem sequência real.
- Em slide imagem: no máximo 2 itens, detalhes até 70 caracteres, foto pertinente.
  Os itens explicam o conceito do slide; não descreva a imagem ("o desenho mostra",
  "as setas indicam"), pois ela é escolhida depois e pode não ter esses elementos.
- Rótulos nomeiam o mecanismo, a condição ou o exemplo concreto, com inicial maiúscula.
  Evite rótulos genéricos como "Função de...", "Importância de...", "Definição de...".
- Os tópicos pedidos orientam o assunto; não os copie como rótulo nem como nome de lado.
- Título e detalhes devem ser tecnicamente corretos para o público; na dúvida, simplifique
  sem atribuir a uma parte o que é feito por outra.
- Uma foto deve mostrar objeto/cena identificável. Na busca use o nome concreto em
  inglês, preferencialmente 2 palavras; não peça "diagram", "workflow" ou "steps".
"""

CONTENT_SYSTEM += """
- Capa: autor SOMENTE se explicitamente informado no pedido; senão autor vazio.
  Não invente autoria, organização ou data na capa ou no subtítulo.
- Não repita itens já escritos: avance a explicação com outro exemplo ou ação.
- Cada descrição traz um fato diferente, sem repetir o rótulo nem o início das irmãs.
- Conclusão: proponha uma decisão ou próxima atividade; não liste novamente mecanismos
  nem exemplos explicados nos slides anteriores.
- Respeite o espaço do layout: prefira 2 ou 3 itens, rótulos até 30 caracteres e
  detalhes até 110; em comparação, até 70. Ponha explicações longas nas notas.
"""

KIND_RULES = {
    "capa": "titulo do deck (até 60 caracteres), subtitulo com a promessa da apresentação "
    "(até 110), autor opcional.",
    "secao": "titulo curto da parte e subtitulo opcional.",
    "topicos": "2 a 5 itens paralelos (3 é o ideal).",
    "etapas": "2 a 5 passos em ordem; rotulo começa com verbo no infinitivo.",
    "ciclo": "3 a 5 fases que se repetem (a última volta à primeira), como ciclo da água ou "
    "de melhoria; rotulo curto com a fase, detalhe com o que acontece nela.",
    "conclusao": "2 a 4 conclusões acionáveis; rotulo é a recomendação, detalhe é o porquê.",
    "numeros": '1 a 3 valores; valor é o número curto exatamente como no fato (ex.: "90%", '
    '"7 anos"), legenda explica o que ele mede (até 110 caracteres).',
    "comparacao": "exatamente 2 lados, cada um com 1 ou 2 itens (1 quando o lado tem uma só "
    "ideia; nunca repita um item para completar); detalhe até 70 caracteres; "
    "os lados são duas alternativas do mesmo tipo, e o nome de cada lado é a própria "
    'alternativa (ex.: "Antes" e "Depois"), nunca uma letra; '
    "itens na mesma ordem comparam o mesmo aspecto.",
    "linha_do_tempo": '2 a 6 marcos em ordem cronológica; data curta ("2014"), rotulo até 30 '
    "caracteres, detalhe até 80.",
    "citacao": "texto é uma frase LITERAL de um fato do tipo citacao; autor é quem disse.",
    "grafico": "2 a 7 barras com valores numéricos dos fatos (mesma unidade); unidade "
    "descreve a medida; rotulo da barra até 18 caracteres.",
    "imagem": "busca_imagem com 2 a 5 palavras em inglês para encontrar uma foto ilustrativa, "
    "legenda e no máximo 2 itens, detalhes até 70 caracteres, título até 32 caracteres.",
}

EXAMPLES = {
    "topicos": 'topicos {\n  titulo "Microsserviços escalam só o que está sob carga"\n'
    '  item "Escala seletiva" "Na Black Friday, só o serviço de pagamentos ganha réplicas."\n'
    '  item "Falhas isoladas" "Um erro no catálogo não derruba o carrinho de compras."\n'
    "  fontes F2\n"
    '  notas "Explique que a vantagem depende de fronteiras bem definidas."\n}',
}


def kinds_text(kinds) -> str:
    return "\n".join(f"- {k}: {DESCRIPTIONS[k]}" for k in kinds)


# ---------------------------------------------------------------------------
# Schemas JSON


def _str(max_length, min_length=1):
    return {"type": "string", "minLength": min_length, "maxLength": max_length}


# Limites do schema são FOLGADOS de propósito: o decoder restrito corta o texto ao atingir
# maxLength (era a causa dos títulos terminando em "mais esf"). O tamanho certo é pedido no
# prompt e cobrado pela validação A005, que devolve o campo ao modelo para encurtar.


def outline_schema(
    n_slides: int, kinds: list[str], fact_ids: list[str], topics: list[str] | None = None,
    images: bool = False,
) -> dict:
    slide = {
        "type": "object",
        "properties": {
            "tipo": {"type": "string", "enum": kinds},
            "mensagem": _str(160, 8),
            "objetivo": _str(300, 8),
        },
        "required": ["tipo", "mensagem", "objetivo"],
    }
    if fact_ids:
        slide["properties"]["fatos"] = {
            "type": "array",
            "maxItems": 6,  # 4 deixava de fora o fato que fecha a ideia (ex.: "não há diferença, p = 0,98")
            "items": {"type": "string", "enum": fact_ids},
        }
        slide["required"].append("fatos")
    if topics:
        slide["properties"]["topicos"] = {
            "type": "array",
            "maxItems": 4,
            "items": {"type": "string", "enum": topics},
        }
        slide["required"].append("topicos")
    if images:
        slide["properties"]["busca_imagem"] = _str(120, 0)
        slide["required"].append("busca_imagem")
    return {
        "type": "object",
        "properties": {
            "titulo": _str(140, 4),  # título do deck
            "slides": {"type": "array", "minItems": n_slides, "maxItems": n_slides, "items": slide},
        },
        "required": ["titulo", "slides"],
    }


def _items_schema(low, high, detail=360):
    return {
        "type": "array",
        "minItems": low,
        "maxItems": high,
        "items": {
            "type": "object",
            "properties": {"rotulo": _str(120, 2), "detalhe": _str(detail, 8)},
            "required": ["rotulo", "detalhe"],
        },
    }


def slide_schema(kind: str, fact_ids: list[str]) -> dict:
    props: dict = {}
    if kind == "citacao":
        props.update(texto=_str(500, 10), autor=_str(160, 2))
    else:
        props["titulo"] = _str(160, 4)
    if kind in ("capa", "secao"):
        props["subtitulo"] = _str(300, 0)
    if kind == "capa":
        props["autor"] = _str(160, 0)
    if kind in ("topicos", "etapas", "conclusao", "ciclo"):
        _, low, high = CICLO_LIMITS if kind == "ciclo" else LIMITS[kind]
        props["itens"] = _items_schema(low, high)
    if kind == "imagem":
        props.update(busca_imagem=_str(120, 3), legenda=_str(300, 0), itens=_items_schema(0, 2))
    if kind == "numeros":
        props["valores"] = {
            "type": "array",
            "minItems": 1,
            "maxItems": 3,
            "items": {
                "type": "object",
                "properties": {"valor": _str(40), "legenda": _str(300, 6)},
                "required": ["valor", "legenda"],
            },
        }
    if kind == "comparacao":
        props["lados"] = {
            "type": "array",
            "minItems": 2,
            "maxItems": 2,
            "items": {
                "type": "object",
                "properties": {"nome": _str(80), "itens": _items_schema(1, 4, 240)},
                "required": ["nome", "itens"],
            },
        }
    if kind == "linha_do_tempo":
        props["marcos"] = {
            "type": "array",
            "minItems": 2,
            "maxItems": 6,
            "items": {
                "type": "object",
                "properties": {"data": _str(40), "rotulo": _str(100), "detalhe": _str(240, 0)},
                "required": ["data", "rotulo", "detalhe"],
            },
        }
    if kind == "grafico":
        props["unidade"] = _str(100, 0)
        props["barras"] = {
            "type": "array",
            "minItems": 2,
            "maxItems": 7,
            "items": {
                "type": "object",
                "properties": {"rotulo": _str(60), "valor": {"type": "number", "minimum": 0}},
                "required": ["rotulo", "valor"],
            },
        }
    if kind not in ("capa", "secao"):
        props["fontes"] = (
            {"type": "array", "maxItems": 6, "items": {"type": "string", "enum": fact_ids}}
            if fact_ids
            else {"type": "array", "maxItems": 0}
        )
    props["notas"] = _str(2000, 0)
    return {"type": "object", "properties": props, "required": list(props)}


def _items(values) -> list[Item]:
    return [
        Item(label=v["rotulo"].strip(), detail=(v.get("detalhe") or "").strip() or None)
        for v in values or []
    ]


def json_to_slide(kind: str, data: dict) -> AltoSlide:
    s = AltoSlide(kind="etapas", cycle=True) if kind == "ciclo" else AltoSlide(kind=kind)
    s.title = (data.get("titulo") or "").strip() or None
    s.subtitle = (data.get("subtitulo") or "").strip() or None
    s.author = (data.get("autor") or "").strip() or None
    s.text = (data.get("texto") or "").strip() or None
    s.caption = (data.get("legenda") or "").strip() or None
    s.unit = (data.get("unidade") or "").strip() or None
    s.image_query = (data.get("busca_imagem") or "").strip() or None
    s.notes = (data.get("notas") or "").strip() or None
    s.items = _items(data.get("itens"))
    s.values = [
        Value(value=v["valor"].strip(), label=v["legenda"].strip())
        for v in data.get("valores") or []
    ]
    s.sides = [
        Side(name=v["nome"].strip(), items=_items(v.get("itens"))) for v in data.get("lados") or []
    ]
    s.milestones = [
        Milestone(
            date=v["data"].strip(),
            label=v["rotulo"].strip(),
            detail=(v.get("detalhe") or "").strip() or None,
        )
        for v in data.get("marcos") or []
    ]
    s.bars = [
        Bar(label=v["rotulo"].strip(), value=float(v["valor"])) for v in data.get("barras") or []
    ]
    s.sources = list(dict.fromkeys(data.get("fontes") or []))
    return s


# ---------------------------------------------------------------------------
# Validação, reparo e pontuação


def translate_path(path: str | None) -> str:
    if not path:
        return "slide"
    parts = path.split(".")[2:]  # remove "slides.N"
    out = []
    for part in parts:
        out.append(f"[{part}]" if part.isdigit() else "." + PATH_WORDS.get(part, part))
    return "".join(out).lstrip(".") or "slide"


def check_slide(
    slide: AltoSlide,
    facts: dict,
    theme="claro",
    topics: list[dict] | None = None,
    truncated: list[str] | None = None,
    photo_cover: bool = False,
) -> list[Diagnostic]:
    from .alto_quality import coverage_diagnostics

    deck = AltoDeck(title="candidato", theme=theme, slides=[slide])
    ds = [
        Diagnostic(
            code="A013",
            severity="ERRO",
            message="Texto cortado no limite de tamanho (frase incompleta).",
            evidence={"path": "slides.0." + re.sub(r"\[(\d+)\]", r".\1", path)},
            suggestion="Reescreva a frase completa e mais curta.",
        )
        for path in truncated or []
    ]
    ds += validate_alto(deck, facts)
    if facts and any(f.get("url", "").startswith("documento:") for f in facts.values()) and (
        slide.kind not in {"capa", "secao"} and not slide.sources
    ):
        ds.append(Diagnostic(code="A032", severity="AVISO", message="Slide sem fato documental citado.",
                             suggestion="Cite o ID do fato em fontes para sustentar as afirmações."))
    for group_path, items, headings in [
        ("items", slide.items, [slide.title]),
        *[(f"sides.{k}.items", side.items, [slide.title, side.name]) for k, side in enumerate(slide.sides)],
    ]:
        for pair in sibling_repetitions(items):
            ds.append(Diagnostic(code="A020", severity="AVISO", message=pair["reason"],
                evidence={**pair, "path": f"slides.0.{group_path}.{pair['item']}.detail"},
                suggestion="Escreva um fato distinto, sem repetir o rótulo nem o início dos irmãos."))
        for k, item in enumerate(items):
            words = normalized(item.label).split()
            telegraphic = (len(words) >= 3 and words[0] in {
                "problema", "cuidados", "papel", "funcao", "risco", "avaliacao", "fluxo"}
                and not set(words[1:]) & {"a", "o", "as", "os", "de", "da", "do", "das", "dos", "e", "na", "no", "para", "com"})
            if telegraphic or any(tokens(item.label) == tokens(h or "") and
                   normalized(item.label) != normalized(h) and
                   len((h or "").split()) > len(item.label.split()) for h in headings):
                ds.append(Diagnostic(code="A022", severity="AVISO", message="Rótulo parece título sem preposições/artigos.",
                    evidence={"path": f"slides.0.{group_path}.{k}.label"},
                    suggestion="Use 2–5 palavras em português natural, preservando artigos e preposições."))
    title_words = (slide.title or "").split()
    title_limit = 32 if slide.kind == "imagem" else 45
    title_case = len(title_words) >= 5 and sum(w[:1].isupper() for w in title_words) / len(title_words) > 0.7
    if len(slide.title or "") > title_limit or title_case:
        ds.append(Diagnostic(code="A018", severity="AVISO",
                             message="Título longo ou em Title Case.",
                             evidence={"path": "slides.0.title", "limit": title_limit},
                             suggestion=f"Use caixa de frase e até {title_limit} caracteres; preserve siglas."))
    if topics and slide.kind not in ("capa", "secao"):
        ds += coverage_diagnostics(slide, topics, 1)
    if not any(d.severity == "ERRO" for d in ds):
        try:
            # Valide o espaço realmente reservado à foto antes da busca/download.
            probe = deck
            if slide.kind == "imagem" and slide.image_query and not slide.image_file:
                probe = deck.model_copy(update={"slides": [slide.model_copy(
                    update={"image_file": "assets/imagem_demo.png"})]})
            if photo_cover and slide.kind == "capa" and not slide.image_file:
                probe = deck.model_copy(update={"slides": [slide.model_copy(
                    update={"image_file": "assets/imagem_demo.png"})]})
            _, _, layout = alto_to_ast(probe, facts)
            # A resolução é tratada na mídia/compilação. Reescrever texto não
            # corrige A031; o asset de prova também não é a imagem a baixar.
            ds += [d for d in layout if d.code != "A031"]
        except Exception as exc:  # layout inesperado vira diagnóstico, não exceção
            ds.append(Diagnostic(code="A010", severity="ERRO", message=f"Layout falhou: {exc}"))
    return ds


def diagnostics_feedback(ds: list[Diagnostic]) -> str:
    lines = []
    for d in ds:
        if d.severity == "INFORMAÇÃO":
            continue
        path = translate_path((d.evidence or {}).get("path"))
        hint = d.suggestion or ""
        needed, available = (d.evidence or {}).get("needed"), (d.evidence or {}).get("available")
        if d.code == "A010" and needed and available and needed > available:
            # O modelo não mede pixels: converter o excesso em proporção de palavras.
            cut = min(60, int((1 - available / needed) * 100) + 12)
            hint = f"Reescreva com cerca de {cut}% menos palavras (ocupa {needed}, cabem {available})."
        lines.append(f"- {d.code} {d.severity} em {path}: {d.message} {hint}".strip())
    return "\n".join(lines)


def score_slide(slide: AltoSlide, ds: list[Diagnostic], facts: dict) -> float:
    weights = {"A023": 30, "A007": 15, "A012": 8, "A008": 5, "A009": 4, "A011": 3}
    score = 0.0
    for d in ds:
        if d.severity == "ERRO":
            score -= 100
        elif d.severity == "AVISO":
            score -= weights.get(d.code, 2)
    cited = [r for r in slide.sources if r in facts]
    score += 5 * min(3, len(cited))
    details = [i.detail for i in slide.items if i.detail]
    details += [i.detail for side in slide.sides for i in side.items if i.detail]
    details += [m.detail for m in slide.milestones if m.detail]
    for detail in details:
        words = len(detail.split())
        score += 1 if 8 <= words <= 24 else -1
        if re.search(r"\d", detail):
            score += 2
        cited_text = " ".join(
            facts[r].get("claim", "") + " " + facts[r].get("quote", "") for r in cited
        ).casefold()
        for name in re.findall(r"(?<=\s)[A-ZÁÉÍÓÚÂÊÔÃÕ][\wáéíóúâêôãõç]{2,}", detail):
            # Nome próprio sustentado por fato = exemplo concreto; sem fato, pode ser inventado.
            score += 1 if name.casefold() in cited_text else -2
    if slide.notes and len(slide.notes.split()) >= 15:
        score += 2
    if slide.title and len(slide.title) <= 60:
        score += 1
    return score


# ---------------------------------------------------------------------------
# Execução


@dataclass
class Call:
    stage: str
    slide: int | None
    candidate: int | None
    attempt: int
    system: str
    user: str
    constraint: str
    raw: str | None = None
    error: str | None = None
    # Tokens e tempos no formato único de RecordedModel.last_usage (Fase 0 do TCC).
    usage: dict | None = None


@dataclass
class GenerationResult:
    request: str
    outline: dict | None = None
    deck: AltoDeck | None = None
    calls: list[Call] = field(default_factory=list)
    candidates: list[dict] = field(default_factory=list)
    diagnostics: list[Diagnostic] = field(default_factory=list)
    topics: list[dict] = field(default_factory=list)
    coverage: list[dict] = field(default_factory=list)
    support: list[dict] = field(default_factory=list)
    image_results: list[dict] = field(default_factory=list)

    @property
    def source(self) -> str | None:
        return print_alto(self.deck) if self.deck else None


def _call(
    model,
    result,
    *,
    stage,
    slide,
    candidate,
    attempt,
    system,
    user,
    schema=None,
    grammar=None,
    temperature=0.2,
    seed=None,
):
    constraint = "grammar" if grammar else "json_schema" if schema else "none"
    call = Call(stage, slide, candidate, attempt, system, user, constraint)
    result.calls.append(call)
    kwargs = {"temperature": temperature, "seed": seed}
    if grammar is not None:
        kwargs["grammar"] = grammar
    elif schema is not None:
        kwargs["response_schema"] = schema
    try:
        call.raw = generate_text(
            model,
            system,
            user,
            **kwargs,
            context={"stage": stage, "slide": slide, "candidate": candidate, "attempt": attempt},
        )
    except Exception as exc:
        call.error = str(exc)
        raise
    finally:
        last_usage = getattr(model, "last_usage", None)
        if callable(last_usage):
            call.usage = last_usage()
    return call.raw


def _load_json(raw: str) -> dict:
    match = re.search(r"\{.*\}", raw or "", re.S)
    return json.loads(match.group(0) if match else raw)


def _parse_slide_text(raw: str, kind: str, theme: str) -> AltoSlide:
    text = re.sub(r"^```\w*|```$", "", (raw or "").strip(), flags=re.M).strip()
    start = text.find(kind)
    if start < 0:
        raise DSLException(
            [
                Diagnostic(
                    code="P001",
                    severity="ERRO",
                    message=f"Bloco {kind} não encontrado na resposta.",
                )
            ]
        )
    depth, end = 0, None
    in_string, escape = False, False
    for k in range(start, len(text)):
        c = text[k]
        if in_string:
            escape = c == "\\" and not escape
            if c == '"' and not escape:
                in_string = False
            continue
        if c == '"':
            in_string = True
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                end = k + 1
                break
    block = text[start:end] if end else text[start:]
    deck = parse_alto(f'deck "x" {{\n  tema {theme}\n{block}\n}}\n')
    if len(deck.slides) != 1 or deck.slides[0].kind != ("etapas" if kind == "ciclo" else kind):
        raise DSLException(
            [Diagnostic(code="A003", severity="ERRO", message=f"Esperado um único slide {kind}.")]
        )
    return deck.slides[0]


# Exportado para o app (prompts.json, image_outline_hint): o mesmo pedido de slide imagem no roteiro.
IMAGE_OUTLINE_HINT = (
    "\n\nInclua ao menos um slide imagem no meio do deck, com busca_imagem "
    "concreta de 2 a 5 palavras em inglês (objeto/cena que explica a mensagem). "
    "Proponha também uma busca para a capa e os outros slides do meio, caso seja necessário "
    "ilustrá-los. Não use imagem decorativa genérica."
)


def fix_outline(outline: dict, kinds: list[str], images=False) -> dict:
    slides = outline.get("slides", [])
    if slides and slides[0].get("tipo") != "capa" and "capa" in kinds:
        slides[0]["tipo"] = "capa"
    if len(slides) > 1 and slides[-1].get("tipo") != "conclusao":
        slides[-1]["tipo"] = "conclusao"
    for s in slides[1:-1]:
        if s.get("tipo") == "capa":
            s["tipo"] = "topicos"
    if images and len(slides) >= 4 and not any(s.get("tipo") == "imagem" for s in slides):
        slides[1]["tipo"] = "imagem"
    return outline


# Assuntos dos exemplos do prompt (os de antes de 09/12/2026 e os que ficaram) e do treino do modelo pequeno. Medido em
# 09/12/2026: o 0.6B escreveu "Microsserviços são plataformas…" em 4 de 5 slides de "A Independência do Brasil".
LEAK_STRONG = ("microsserv", "microserv", "monolit")
LEAK_WEAK = ("plataforma", "loja online", "aplicativo de entregas", "telhado inclinado")
_STOP = {"para", "como", "mais", "quando", "sobre", "entre", "pela", "pelo", "esta", "este", "isso", "essa", "esse",
         "seus", "suas", "cada", "muito", "onde", "quem", "qual", "quais", "porque", "apresente", "explique",
         "apresentacao", "slides", "slide", "funciona"}


def _stems(text: str) -> set[str]:
    return {w[:4] for w in re.findall(r"[a-z]{4,}", normalized(text)) if w not in _STOP}


def outline_leak(message: str, context: str) -> bool:
    """A mensagem do roteiro traz o assunto de um exemplo do prompt, e não o do pedido?

    Termo forte (microsserviços, monolito) fora do pedido e dos fatos é sempre vazamento; termo comum ("plataforma")
    só quando a mensagem não tem nenhuma palavra de conteúdo em comum com o pedido e os fatos."""
    m, ctx = normalized(message), normalized(context)
    if any(t in m and t not in ctx for t in LEAK_STRONG):
        return True
    return any(t in m and t not in ctx for t in LEAK_WEAK) and not (_stems(m) & _stems(ctx))


_REQUEST_ENDINGS = {"capa": "", "conclusao": ": o que levar daqui", "etapas": ": como acontece", "ciclo": ": como acontece",
                    "comparacao": ": dois lados"}


def request_message(request: str, kind: str) -> str:
    base = re.sub(r"\s+", " ", request).strip().rstrip(".!?:;,")
    base = base if len(base) <= 60 else base[:60].rsplit(" ", 1)[0]
    return (base[:1].upper() + base[1:]) + _REQUEST_ENDINGS.get(kind, ": pontos principais")


def fix_outline_leaks(outline: dict, request: str, facts: dict | None = None) -> list[int]:
    """Troca a mensagem vazada pela mensagem baseada no pedido, sem nova chamada (refazer o roteiro custa 10–30 s no
    0.6B e, com a mesma semente, devolve o mesmo texto). Devolve os slides trocados (1 = primeiro)."""
    context = request + " " + " ".join(f"{f.get('claim', '')} {f.get('quote', '')}" for f in (facts or {}).values())
    changed = []
    if outline_leak(outline.get("titulo", ""), context):
        outline["titulo"] = request_message(request, "capa")
    for k, slide in enumerate(outline.get("slides", []), 1):
        if outline_leak(f"{slide.get('mensagem', '')} {slide.get('objetivo', '')}", context):
            slide["mensagem"] = request_message(request, slide.get("tipo", ""))
            slide["objetivo"] = f"O que a plateia precisa saber sobre: {request.strip()}"
            changed.append(k)
    return changed


ANGLES = ("o que é", "como funciona", "exemplos", "por que importa")


def dedupe_outline_messages(outline: dict, request: str) -> list[int]:
    """Mensagem igual à de um slide anterior vira "<pedido>: <ângulo>" (o que é, como funciona, exemplos, por que
    importa; na conclusão, "o que levar daqui"). No 0.6B, 1 de 11 roteiros veio com a mesma mensagem nos 5 slides
    (09/12/2026). Sem chamada ao modelo; devolve os slides trocados (1 = primeiro)."""
    seen, changed, base, low = set(), [], request_message(request, "capa"), normalized(request)
    angles = [a for a in ANGLES if normalized(a) not in low] or list(ANGLES)
    for k, slide in enumerate(outline.get("slides", []), 1):
        key = normalized(slide.get("mensagem", ""))
        if key not in seen:
            seen.add(key)
            continue
        slide["mensagem"] = (request_message(request, "conclusao") if slide.get("tipo") == "conclusao"
                             else f"{base}: {angles[len(changed) % len(angles)]}")
        seen.add(normalized(slide["mensagem"]))
        changed.append(k)
    return changed


SHORT_REQUEST_HINT = ("Tema amplo: cubra o que é, como funciona ou se forma, tipos ou exemplos e por que importa; "
                      "não troque nem restrinja o tema.")


def short_request_hint(request: str, facts: dict | None = None) -> str:
    """Pedido de até 3 palavras, sem fatos: o roteiro restringia o tema ("vulcões" virou "Vulcões e Energia
    Geotérmica" no 4B) ou fugia dele (0.6B), 09/12/2026. Com fatos, quem delimita o tema são eles."""
    return f"\n{SHORT_REQUEST_HINT}" if not facts and 0 < len(request.split()) <= 3 else ""


RESULT_RE = re.compile(
    r"\d+\s+de\s+\d+|\bp\s*[=<]|\d\s*%|\bteve\b|\btiveram\b|superou|levou|levaram|caiu|subiu|"
    r"aument|reduz|n[aã]o h[aá] diferen|sem diferen|contra \d|resultado", re.I)


def fact_weight(fact: dict) -> int:
    """2 = resultado (\"1 de 24\", \"p = 0,98\", \"levou 63 minutos\", \"não há diferença\"); 1 = outro número; 0 = sem número.

    O tipo \"numero\" do fato não separa método de resultado: \"6 slides\" e \"1 de 24\" vêm iguais (26/11).
    """
    text = f"{fact.get('claim', '')} {fact.get('quote', '')}"
    if RESULT_RE.search(text):
        return 2
    return 1 if re.search(r"\d", fact.get("claim", "")) else 0


def outline_from_sections(outline: dict, sections, n_slides: int, facts: dict | None = None) -> dict:
    """Roteiro que segue as seções do documento, uma por slide, quando o modelo deixa seções de fora.

    Só se aplica quando as seções cabem: capa + uma seção por slide (a última vira a conclusão). O tipo de
    cada slide vem do roteiro do modelo na mesma posição, se for um tipo de conteúdo; os fatos e a mensagem
    vêm da seção. Caso real (25/11): um .md com 7 seções para 8 slides, e o modelo gastava 2 slides em cada
    um dos primeiros testes e não chegava às limitações.
    """
    slides = outline.get("slides", [])
    if not (2 <= len(sections) == n_slides - 1) or not slides:
        return outline
    content = [s for s in slides[1:] if s.get("tipo") not in ("capa", "secao")]
    facts = facts or {}

    def ranked(ids):
        # Os resultados costumam fechar a seção; com o teto de 6 fatos, eles vêm primeiro.
        ids = list(ids)
        return sorted(ids, key=lambda i: (-fact_weight(facts.get(i, {})), ids.index(i)))

    new = [slides[0]]
    for k, (heading, ids) in enumerate(sections):
        model_slide = content[k] if k < len(content) else {}
        kind = model_slide.get("tipo", "topicos")
        if k == len(sections) - 1:
            kind = "conclusao"
        elif kind == "conclusao":
            kind = "topicos"
        new.append({"tipo": kind, "mensagem": heading, "objetivo": heading, "fatos": ranked(ids)[:6],
                    "topicos": [heading]})
    return {**outline, "slides": new}


TRAILING = {"e", "de", "do", "da", "dos", "das", "o", "a", "os", "as", "em", "no", "na", "nos", "nas", "com",
            "para", "por", "que", "um", "uma", "ao", "aos", "à", "às", "sobre", "entre", "até", "sob", "ou", "se"}


def trim_at_limit(text: str | None, limit: int) -> str | None:
    """Texto que a gramática cortou no limite termina na última pausa da frase, ou numa palavra inteira.

    Porte de trimTruncated (mobile/app/src/pipeline/generate.ts). Só age quando o texto chegou ao limite e
    não termina em pontuação: aí o corte foi da gramática, não do modelo.
    """
    if not text or len(text) < limit or text.rstrip()[-1:] in ".!?)\"”":
        return text
    pause = max(text.rfind(p) for p in (", ", "; ", ": ", " — ", " - "))
    if pause >= limit // 2:
        cut = text[:pause]
    else:
        cut = text[:text.rfind(" ")] if " " in text else text
    words = cut.split()
    while len(words) > 1 and words[-1].casefold().strip(",;:") in TRAILING:
        words.pop()
    return " ".join(words).rstrip(",;:— -")


def shorten_over_limit(slide, kind: str) -> list[str]:
    """Campos acima do limite são cortados no limite e aparados na última pausa (salvamento depois dos reparos)."""
    from .alto import TEXT_LIMITS as L

    def cut(obj, attr, limit):
        value = getattr(obj, attr, None)
        if value and len(value) > limit:
            setattr(obj, attr, value[:limit])

    for attr, key in (("title", "title"), ("subtitle", "subtitle"), ("author", "author"), ("text", "text"),
                      ("caption", "caption"), ("unit", "unit")):
        cut(slide, attr, L[key])
    detail = 80 if kind == "comparacao" else L["detail"]
    for i in slide.items:
        cut(i, "label", L["label"]); cut(i, "detail", detail)
    for v in slide.values:
        cut(v, "label", L["detail"])
    for side in slide.sides:
        cut(side, "name", L["side"])
        for i in side.items:
            cut(i, "label", L["label"]); cut(i, "detail", 80)
    for m in slide.milestones:
        cut(m, "label", 36); cut(m, "detail", 90)
    for b in slide.bars:
        cut(b, "label", 24)
    return trim_slide_limits(slide, kind)


def trim_slide_limits(slide, kind: str) -> list[str]:
    """Apara os campos que bateram no limite da gramática limitada; devolve os caminhos aparados."""
    from .alto import TEXT_LIMITS as L

    trimmed = []

    def fix(obj, attr, limit, path):
        old = getattr(obj, attr, None)
        new = trim_at_limit(old, limit)
        if new != old:
            setattr(obj, attr, new)
            trimmed.append(path)

    for attr, key in (("title", "title"), ("subtitle", "subtitle"), ("author", "author"), ("text", "text"),
                      ("caption", "caption"), ("unit", "unit")):
        fix(slide, attr, L[key], attr)
    detail = 80 if kind == "comparacao" else L["detail"]
    for k, i in enumerate(slide.items):
        fix(i, "label", L["label"], f"items.{k}.label")
        fix(i, "detail", detail, f"items.{k}.detail")
    for k, v in enumerate(slide.values):
        fix(v, "label", L["detail"], f"values.{k}.label")
    for k, side in enumerate(slide.sides):
        fix(side, "name", L["side"], f"sides.{k}.name")
        for j, i in enumerate(side.items):
            fix(i, "label", L["label"], f"sides.{k}.items.{j}.label")
            fix(i, "detail", 80, f"sides.{k}.items.{j}.detail")
    for k, m in enumerate(slide.milestones):
        fix(m, "label", 36, f"milestones.{k}.label")
        fix(m, "detail", 90, f"milestones.{k}.detail")
    for k, b in enumerate(slide.bars):
        fix(b, "label", 24, f"bars.{k}.label")
    return trimmed


def ensure_section_results(outline: dict, sections, facts: dict, cap: int = 6) -> dict:
    """Cada slide que trata de uma seção do documento leva os fatos com números dessa seção.

    O modelo tende a escolher os primeiros fatos da seção (a pergunta, o método) e deixar de fora os que
    a fecham (os resultados), e o slide sai sem o número que dá sentido a ele. A seção do slide é a que
    tem mais fatos dele; os fatos numéricos que faltam entram no lugar dos sem número, até o teto.
    """
    section_of = {i: h for h, ids in sections for i in ids}
    weight = {i: fact_weight(facts.get(i, {})) for i in section_of}
    for slide in outline.get("slides", [])[1:]:
        ids = list(slide.get("fatos", []))
        counts = Counter(section_of[i] for i in ids if i in section_of)
        if not counts:
            continue
        heading = counts.most_common(1)[0][0]
        for level in (2, 1):  # resultados primeiro, depois os outros números
            wanted = [i for h, sec in sections if h == heading for i in sec if weight.get(i) == level and i not in ids]
            for i in wanted:
                if len(ids) < cap:
                    ids.append(i)
                    continue
                weaker = [j for j in reversed(ids) if weight.get(j, 0) < level]
                if not weaker:
                    break
                ids[ids.index(min(weaker, key=lambda j: weight.get(j, 0)))] = i
        # O slide é escrito a partir dos primeiros fatos da lista: os resultados vão na frente.
        slide["fatos"] = sorted(ids, key=lambda j: (-weight.get(j, 0), ids.index(j)))
    return outline


def data_kind_supported(kind: str, facts: dict) -> bool:
    """Slides de dados só existem quando há fatos com o tipo de dado que eles exibem."""
    from .alto import number_tokens

    texts = [f.get("claim", "") + " " + f.get("quote", "") for f in facts.values()]
    numeric = sum(1 for t in texts if number_tokens(t))
    dated = sum(1 for t in texts if re.search(r"\b(1[5-9]\d\d|20\d\d)\b", t))
    return {
        "numeros": numeric >= 1,
        "grafico": numeric >= 2,
        "linha_do_tempo": dated >= 2,
    }.get(kind, True)


_CITE = (r"(?:conforme|segundo|de acordo com|com base em|como (?:mostra|previsto|mostrado|destacado|indicado|visto) em|"
         r"como em|ver|vide|fonte:?)")
_PART = r"(?:destacado|afirmado|citado|descrito|relatado|apontado|mostrado|indicado|evidenciado|definido|registrado|mencionado|documentado)"
_IDS = r"F\d+(?:\s*(?:e|,)\s*F\d+)*"


def _fact_ref(ids) -> str:
    ids = sorted({i for i in ids if re.fullmatch(r"F\d+", i)}, key=len, reverse=True)
    # "F#" e "F#1" são o marcador copiado do prompt ("…como em ações de 2023 (F#)", 0.6B, 09/12/2026): saem sempre,
    # com ou sem fatos. IDs reais (F1, F2…) só saem se existem no dossiê, para não apagar "F1" (Fórmula 1).
    return r"(?<![\w#])(?:F#\d*" + ("|(?:" + "|".join(ids) + r")\b" if ids else "") + ")"


def _fact_ref_pattern(ids) -> re.Pattern:
    ref = _fact_ref(ids)
    return re.compile(
        r"\s*[,;(]?\s*(?:\b" + _CITE + r"\s+(?:(?:o|a|os|as)\s+)?(?:(?:registros?|dados|fatos?)\s+(?:de|do|da|em)\s+)?)?"
        # "conforme afirmado em F3" deixava "conforme afirmado em." no texto (deck do 4B, 24/11/2026)
        rf"(?:{_PART}\s+(?:em|no|na)\s+)?"
        rf"{ref}(?:\s*(?:e|,)\s*{ref})*\)?"
        rf"(?:\s*\({_IDS}\))?",  # "conforme evidenciado em F# (F1)"
        re.IGNORECASE,
    )


# ID que não existe no dossiê só sai em contexto de citação: entre parênteses no fim da oração ou depois de "conforme"
# ("…com 1000 habitantes, conforme registrado em F1.", 0.6B sem fatos, 09/12/2026).
_UNKNOWN_REF = re.compile(
    rf"\s*\(\s*{_IDS}\s*\)(?=\s*(?:[.,;:!?]|$))|\s*,?\s*\b(?:conforme|de acordo com)\s+(?:{_PART}\s+(?:em|no|na)\s+)?(?:o\s+fato\s+)?{_IDS}\b", re.IGNORECASE)
# Expressão de citação que ficou pendurada: "…de forma contínua, conforme em." (4B) e "…nas plantas, conforme o, garantindo" (0.6B).
_DANGLING = re.compile(
    rf"\s*,?\s*\b(?:(?:conforme|de acordo com|com base em)(?:\s+{_PART})?(?:\s+(?:o|a|os|as|em|no|na|nos|nas|de|do|da))?"
    r"(?:\s+fatos?(?:\s+fornecidos?)?)?|segundo\s+(?:o|a|os|as)(?:\s+fatos?)?)\s*(?=[.,;:!?)]|$)", re.IGNORECASE)
_REF_SAYS = r"\s+(?:indica|indicam|mostra|mostram|afirma|diz|confirma|aponta|revela)\s+que\s+"


def strip_fact_ids(text: str | None, ids=()) -> str | None:
    """Remove menções a IDs de fatos do dossiê ("conforme F3") e restos de citação do texto visível e das notas.

    Só remove IDs que existem no dossiê, para não apagar nomes como "F1" (Fórmula 1); "F#" sai sempre."""
    if not text:
        return text
    # "F# indica que o sono…" → "O sono…"
    cleaned = re.sub(rf"(?:^|(?<=[.!?]\s)){_fact_ref(ids)}{_REF_SAYS}", "", text, flags=re.IGNORECASE)
    # "O fato F1 confirma que o sono é essencial." → "O sono é essencial." (0.6B, 09/12/2026). "O fato F1" só pode ser
    # citação do dossiê, então vale também para ID que não existe (pedido sem fatos).
    cleaned = re.sub(rf"(?:^|(?<=[.!?]\s))os?\s+fatos?\s+{_IDS}{_REF_SAYS}(\w)", lambda m: m.group(1).upper(), cleaned, flags=re.IGNORECASE)
    cleaned = _fact_ref_pattern(ids).sub("", cleaned)
    cleaned = _UNKNOWN_REF.sub("", cleaned)
    cleaned = _DANGLING.sub("", cleaned)
    cleaned = re.sub(r"\(\s*\)", "", cleaned)
    # O espaço antes da pontuação sai, menos quando ela começa uma palavra: "Gerar o .pptx" virava "Gerar o.pptx".
    cleaned = re.sub(r"\s+([.,;:!?])(?![^\W_])", r"\1", cleaned)
    cleaned = re.sub(r",([.;:!?])", r"\1", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
    # Palavra repetida pelo modelo ("…com base em dados reais e reais.", emulador, 09/12/2026) fica uma vez só.
    cleaned = re.sub(r"(?<![^\W_])(?!(?:mais|menos|pouco)\s)([^\W\d_]{3,}) (?:e|ou) \1(?![^\W_])", r"\1", cleaned,
                     flags=re.IGNORECASE)
    cleaned = re.sub(r"^[,;:.]\s*", "", cleaned)  # "Segundo F3, o uso..." → "o uso..."
    if cleaned and cleaned[0].islower() and text[:1].isupper():
        cleaned = cleaned[0].upper() + cleaned[1:]
    return cleaned or text


def end_sentence(text: str | None) -> str | None:
    """Objetivo do roteiro usado como nota termina com ponto ("Mostrar a data e o início da horta" → "….")."""
    text = (text or "").strip()
    return text + "." if text and not re.search(r"[.!?…\"”)]$", text) else (text or None)


def clean_notes(notes: str | None, ids=()) -> str | None:
    """Notas do apresentador sem conversa sobre os IDs: a frase que cita um fato pelo ID ("O valor 9 é mencionado
    em F2.", 4B, 09/12/2026) sai inteira se sobrar outra frase; o resto passa por strip_fact_ids."""
    if not notes:
        return notes
    meta = re.compile(_fact_ref(ids), re.IGNORECASE)
    parts = re.split(r"(?<=[.!?…])\s+", notes.strip())
    kept = [p for p in parts if not meta.search(p)]
    return strip_fact_ids(" ".join(kept) if kept else notes, ids)


def clean_visible(slide: AltoSlide, ids) -> AltoSlide:
    for name in ("title", "subtitle", "caption", "unit"):
        setattr(slide, name, strip_fact_ids(getattr(slide, name), ids))
    for item in slide.items + [i for side in slide.sides for i in side.items]:
        item.label = strip_fact_ids(item.label, ids)
        item.detail = strip_fact_ids(item.detail, ids)
    for v in slide.values:
        v.label = strip_fact_ids(v.label, ids)
    for m in slide.milestones:
        m.label, m.detail = strip_fact_ids(m.label, ids), strip_fact_ids(m.detail, ids)
    slide.notes = clean_notes(slide.notes, ids)
    if isinstance(ids, dict) and ids:
        slide.notes = supported_notes(slide.notes, list(ids) if slide.kind == "capa" else slide.sources, ids)
    return slide


def supported_notes(notes: str | None, sources, facts: dict) -> str | None:
    """Frases das notas com número que não está nos fatos citados saem (o A012 nas notas era só aviso:
    "…relatórios de 2022 com 1000+ participantes", emulador, 09/12/2026). A capa não tem fontes: valem todos os
    fatos. None se nenhuma frase sobra. Mesma regra de supportedNotes (mobile/app/src/pipeline/generate.ts)."""
    from .alto import number_tokens

    text = (notes or "").strip()
    if not text or not re.search(r"\d", text):
        return notes
    cited = number_tokens(" ".join(f"{facts[r].get('quote', '')} {facts[r].get('claim', '')}" for r in sources if r in facts))
    kept = [p for p in re.split(r"(?<=[.!?…])\s+", text) if not {t for t in number_tokens(p) if t} - cited]
    return " ".join(kept) or None


def facts_block(ids: list[str], facts: dict, all_facts: bool = False) -> str:
    chosen = list(facts) if all_facts else [i for i in ids if i in facts]
    if all_facts and len(chosen) > 32:
        # Muitos fatos (documento lido inteiro): todos, compactos, sem o trecho. Mostrar só os 32 primeiros com
        # trecho fazia o roteiro nunca ver os fatos do fim do documento (resultados, limitações), como o app via
        # antes do outlineFacts (mobile/app/src/pipeline/generate.ts).
        return "\n".join(
            f'{fid} ({facts[fid]["kind"]})' + (f" [valor: {facts[fid]['value']}]" if facts[fid].get("value") else "")
            + f': {facts[fid]["claim"][:220]}' for fid in chosen[:80])
    lines = []
    for fid in chosen[:32 if all_facts else 8]:
        f = facts[fid]
        value = f" [valor: {f['value']}]" if f.get("value") else ""
        lines.append(f'{fid} ({f["kind"]}){value}: {f["claim"]}\n   fonte: '
                     f'{f.get("source_title", "")}\n   trecho: "{f["quote"][:500]}"')
    return "\n".join(lines) or "(nenhum fato: não use números; use exemplos qualitativos)"


def title_budget(message: str, kind: str) -> str:
    """Contagem explícita evita o reparo A018 quando a mensagem do roteiro é longa."""
    limit = 32 if kind == "imagem" else 45
    if kind == "capa" or len(message) <= limit:
        return ""
    return (f"\nA mensagem tem {len(message)} caracteres; o título deve ter no máximo "
            f"{limit}: encurte mantendo a ideia.")


BATCH_SYSTEM = CONTENT_SYSTEM.replace(
    "Você escreve o conteúdo de UM slide", "Você escreve o conteúdo de TODOS os slides"
) + """
- Escreva cada slide conforme seu tipo, mensagem e objetivo no roteiro.
- Os slides formam uma sequência: nenhum item repete outro slide; a conclusão sintetiza."""


def batch_content(call, request, outline, summary, kinds, fact_ids, facts, topics, images,
                  temperature, say=lambda m: None) -> dict[int, str]:
    """Uma chamada para o conteúdo do deck; devolve o JSON de cada slide por índice.

    Falha da chamada ou resposta incompleta não interrompe: os slides ausentes seguem
    para a geração individual, já existente."""
    planned = {
        k: (plan["tipo"] if plan["tipo"] in kinds else "topicos")
        for k, plan in enumerate(outline["slides"])
    }
    planned = {k: kind for k, kind in planned.items() if kind != "citacao"}
    if not planned:
        return {}
    schema = {
        "type": "object",
        "properties": {f"slide_{k + 1}": slide_schema(kind, fact_ids) for k, kind in planned.items()},
        "required": [f"slide_{k + 1}" for k in planned],
    }
    parts = []
    for k, kind in planned.items():
        plan = outline["slides"][k]
        part = (f"slide_{k + 1} (tipo {kind})\nMensagem: {plan['mensagem']}\n"
                f"Objetivo: {plan['objetivo']}\nRegras do tipo: {KIND_RULES[kind]}"
                + title_budget(plan["mensagem"], kind))
        ids = [i for i in plan.get("fatos", []) if i in facts]
        if ids:
            part += "\nFatos: " + ", ".join(ids)
        names = [t for t in topics if t["nome"] in plan.get("topicos", [])]
        if names:
            part += "\nDeve tratar, no texto visível, de: " + "; ".join(
                f"{t['nome']} (palavras: {', '.join(t['termos'][:3])})" for t in names)
        if images and kind == "imagem":
            part += f"\nBusca sugerida pelo roteiro: {plan.get('busca_imagem', '')}"
        parts.append(part)
    user = (
        f"Pedido original: {request}\nApresentação: {outline['titulo']}\n"
        f"Roteiro:\n{summary}\n\nFatos da pesquisa:\n"
        f"{facts_block(fact_ids, facts, all_facts=True)}\n\n" + "\n\n".join(parts)
    )
    say("Escrevendo todos os slides em lote")
    from .models.base import GenerationLimitError, ModelError

    try:
        data = _load_json(call("lote", None, BATCH_SYSTEM, user, schema, temp=temperature))
    except GenerationLimitError:
        raise  # limite de chamadas/gasto nunca é contornado
    except (ValueError, KeyError, TypeError, DSLException, ModelError) as exc:
        say(f"Lote indisponível ({exc}); gerando slide a slide")
        return {}
    return {
        k: json.dumps(data[f"slide_{k + 1}"], ensure_ascii=False)
        for k in planned
        if isinstance(data.get(f"slide_{k + 1}"), dict)
    }


def generate_alto(
    request: str,
    model,
    *,
    facts: dict | None = None,
    n_slides: int = 6,
    theme: str = "claro",
    mode: str = "json",
    candidates: int = 1,
    repair_max: int = 2,
    images: bool = False,
    seed: int = 42,
    temperature: float = 0.2,
    progress: Callable[[str], None] | None = None,
    result: GenerationResult | None = None,
    verify_support: bool = True,
    coverage: bool = True,
    batch: bool = False,
    image_source: str = "livres",
    ai_profile: str = "economica",
    sections: list[tuple[str, list[str]]] | None = None,
) -> GenerationResult:
    from .alto_quality import (
        apply_corrections,
        check_support,
        coverage_report,
        extract_topics,
        quote_candidates,
        quote_slide,
        support_diagnostics,
        truncated_paths,
    )

    say = progress or (lambda message: None)
    facts = facts or {}
    if mode not in ("json", "gramatica", "direto"):
        raise ValueError("Modo deve ser json, gramatica ou direto.")
    if mode == "gramatica" and not getattr(model, "supports_grammar", False):
        raise ValueError("Modo gramatica exige provedor com GBNF (use --provider llamacpp).")
    result = result or GenerationResult(request=request)
    kinds = [
        k
        for k in GEN_KINDS
        if (facts or k not in DATA_KINDS)
        and (images or k != "imagem")
        and data_kind_supported(k, facts)
        and (k != "citacao" or quote_candidates(facts))
    ]
    fact_ids = list(facts)

    def call(stage, slide, system, user, schema, attempt=0, candidate=None, temp=0.0, s=None):
        return _call(
            model,
            result,
            stage=stage,
            slide=slide,
            candidate=candidate,
            attempt=attempt,
            system=system,
            user=user,
            schema=schema,
            temperature=temp,
            seed=seed if s is None else s,
        )

    # 0. Tópicos obrigatórios do pedido (só para pedidos detalhados)
    topics = []
    if coverage:
        try:
            topics = extract_topics(call, request)
        except (ValueError, KeyError, TypeError) as exc:
            say(f"Não foi possível extrair os tópicos do pedido: {exc}")
        if topics:
            say("Tópicos pedidos: " + ", ".join(t["nome"] for t in topics))
    # Seções do documento enviado viram tópicos obrigatórios, na ordem do documento: o pedido
    # resumido pelo modelo perdia seções inteiras (ex.: o competidor no seminário 3).
    sections = [(h, ids) for h, ids in (sections or []) if h]
    if len(sections) >= 2:
        known = {t["nome"].casefold() for t in topics}
        topics = topics + [
            {"nome": h, "termos": [w for w in re.findall(r"\w+", h.casefold()) if len(w) > 3][:4]
             or [h.casefold()]}
            for h, _ in sections if h.casefold() not in known
        ]
        say("Seções do documento: " + "; ".join(h for h, _ in sections))
    result.topics = topics
    topic_names = [t["nome"] for t in topics]

    # 1. Roteiro (com uma correção se faltar tópico obrigatório)
    say("Planejando o roteiro")
    user = (
        f"Pedido: {request}{short_request_hint(request, facts)}\nNúmero de slides: {n_slides}\n\n"
        f"Fatos da pesquisa:\n{facts_block(fact_ids, facts, all_facts=True)}"
    )
    if topics:
        user += "\n\nTÓPICOS OBRIGATÓRIOS (cada um em algum slide):\n" + "\n".join(
            f"- {t}" for t in topic_names
        )
    if len(sections) >= 2:
        user += (
            "\n\nSEÇÕES DO DOCUMENTO DO USUÁRIO, na ordem (siga esta ordem; cada seção vira um "
            "slide, ou divide um slide com a seção vizinha se faltar espaço; use os fatos dela):\n"
            + "\n".join(f"- {h}: {', '.join(ids)}" for h, ids in sections)
        )
    if images and n_slides >= 4:
        user += IMAGE_OUTLINE_HINT
    schema = outline_schema(n_slides, kinds, fact_ids, topic_names, images=images)
    outline = None
    for attempt in range(2):
        raw = call(
            "roteiro",
            None,
            OUTLINE_SYSTEM.format(kinds=kinds_text(kinds)),
            user,
            schema,
            attempt=attempt,
            temp=temperature,
        )
        outline = fix_outline(_load_json(raw), kinds, images=images)
        leaked = fix_outline_leaks(outline, request, facts)
        if leaked:
            say(f"Roteiro: slide(s) {', '.join(map(str, leaked))} com assunto de exemplo do prompt; mensagem trocada pelo pedido")
        repeated = dedupe_outline_messages(outline, request)
        if repeated:
            say(f"Roteiro: slide(s) {', '.join(map(str, repeated))} com mensagem repetida; mensagem trocada por um ângulo do pedido")
        assigned = {t for sl in outline["slides"][1:] for t in sl.get("topicos", [])}
        # A primeira seção do documento (a introdução) pode abrir o deck na capa.
        if len(sections) >= 2 and outline["slides"]:
            assigned |= {t for t in outline["slides"][0].get("topicos", []) if t == sections[0][0]}
        missing = [t for t in topic_names if t not in assigned]
        if not missing:
            break
        user += (
            f"\n\nSua resposta anterior:\n{json.dumps(outline, ensure_ascii=False)}\n"
            f"Faltaram os tópicos obrigatórios: {', '.join(missing)}. Refaça o roteiro "
            "cobrindo todos, juntando tópicos afins no mesmo slide se precisar."
        )
    if missing and len(sections) >= 2:
        outline = outline_from_sections(outline, sections, n_slides, facts)
    if len(sections) >= 2:
        outline = ensure_section_results(outline, sections, facts)
    result.outline = outline
    summary = "\n".join(
        f"{k + 1}. {sl['tipo']}: {sl['mensagem']} — {sl['objetivo']}"
        for k, sl in enumerate(outline["slides"])
    )

    # 1b. Lote: o conteúdo de todos os slides numa só chamada estruturada. Instruções,
    # pedido, roteiro e fatos são enviados uma vez, em vez de uma vez por slide.
    batch_raw: dict[int, str] = {}
    if batch and mode == "json":
        batch_raw = batch_content(call, request, outline, summary, kinds, fact_ids, facts,
                                  topics, images, temperature, say)

    def produce(kind, base_user, k, c, slide_topics, extra=None, initial=None):
        """Gera (com reparos) um candidato. Retorna (slide, diagnósticos, tentativas)."""
        user, attempt, slide, ds, raw, last_raw = base_user + (extra or ""), 0, None, [], "", None
        while True:
            temp = temperature if c == 0 else min(1.0, temperature + 0.5)
            s_seed = seed + 100 * (k + 1) + 10 * c + attempt
            truncated = []
            try:
                if mode == "json":
                    schema = slide_schema(kind, fact_ids)
                    if initial is not None and attempt == 0:
                        raw = initial  # já produzido pela chamada em lote
                    else:
                        raw = call(
                            "slide", k + 1, CONTENT_SYSTEM, user, schema, attempt, c, temp, s_seed
                        )
                    data = _load_json(raw)
                    truncated = truncated_paths(data, schema)
                    slide = json_to_slide(kind, data)
                else:
                    grammar = None
                    if mode == "gramatica":
                        # Limites do compilador na gramática (como o app): o texto acima do limite (A005)
                        # deixa de ser gerável; o que bate no limite é aparado na última pausa abaixo.
                        from .gbnf import alto_gbnf_limitada

                        grammar = alto_gbnf_limitada(kind)
                    raw = _call(
                        model,
                        result,
                        stage="slide",
                        slide=k + 1,
                        candidate=c,
                        attempt=attempt,
                        system=CONTENT_SYSTEM,
                        user=user,
                        grammar=grammar,
                        temperature=temp,
                        seed=s_seed,
                    )
                    slide = _parse_slide_text(raw, kind, theme)
                    if mode == "gramatica":
                        trim_slide_limits(slide, kind)
                clean_visible(slide, facts)  # "conforme F2" não aparece para a plateia
                capitalize_visible(slide)
                if slide.title:
                    slide.title = sentence_case(slide.title, proper_words(request))
                for side in slide.sides:
                    side.name = sentence_case(side.name, proper_words(request))
                if slide.kind == "capa" and slide.author:
                    # Exige a sequência literal de palavras, não apenas nomes parecidos.
                    author_words = re.findall(r"\w+", slide.author.casefold())
                    request_words = " " + " ".join(re.findall(r"\w+", request.casefold())) + " "
                    if not author_words or " " + " ".join(author_words) + " " not in request_words:
                        slide.author = None
                # IDs de fatos inexistentes são descartados (o modelo não cria fontes).
                slide.sources = [
                    r for r in slide.sources if r in facts or not re.fullmatch(r"F\d+", r)
                ]
                ds = check_slide(slide, facts, theme, slide_topics, truncated, photo_cover=images)
                repeated = [p for p in repetition_pairs(
                    [alto_blocks(s) for s in slides] + [alto_blocks(slide)]
                ) if p["slide"] == len(slides) + 1]
                for pair in repeated:
                    ds.append(Diagnostic(
                        code="A017", severity="AVISO",
                        message=f"Item repete o slide {pair['previous_slide']}: {pair['text']}",
                        evidence=pair,
                        suggestion="Substitua esse item por conteúdo novo previsto no roteiro.",
                    ))
                if slide.kind == "conclusao":
                    previous_labels = {normalized(i.label) for old in slides
                        for i in old.items + [i for side in old.sides for i in side.items]
                        if len(tokens(i.label)) >= 2}
                    for j, item in enumerate(slide.items):
                        if normalized(item.label) in previous_labels:
                            ds.append(Diagnostic(code="A017", severity="AVISO",
                                message="Conclusão repete um rótulo já explicado.",
                                evidence={"path": f"slides.0.items.{j}.label"},
                                suggestion="Proponha uma nova ação ou síntese; não repita a avaliação anterior."))
            except DSLException as exc:
                slide, ds = None, exc.diagnostics
            except (ValueError, KeyError, TypeError) as exc:
                slide = None
                ds = [
                    Diagnostic(
                        code="P002", severity="ERRO", message=f"Resposta fora do formato: {exc}"
                    )
                ]
            errors = [d for d in ds if d.severity == "ERRO"]
            warnings = [d for d in ds if d.severity == "AVISO"]
            # O download ocorre depois da escrita: reescrever não resolve A011.
            if images and slide is not None and slide.kind == "imagem" and slide.image_query:
                warnings = [d for d in warnings if d.code != "A011"]
            if errors and slide is not None and attempt >= repair_max and all(d.code == "A005" for d in errors):
                # Depois dos reparos, sobrou só texto acima do limite: o compilador apara na última pausa da
                # frase em vez de recusar o deck inteiro (no JSON a gramática limitada não se aplica; caso real
                # de 26/11: dois detalhes de comparação com 85 e 86 caracteres, limite 80).
                shorten_over_limit(slide, slide.kind)
                ds = check_slide(slide, facts, theme, slide_topics, truncated, photo_cover=images)
                ds.append(Diagnostic(code="F002", severity="INFORMAÇÃO",
                                     message="Texto acima do limite encurtado pelo compilador na última pausa da frase."))
                errors = [d for d in ds if d.severity == "ERRO"]
            # A012 (número sem fato citado) não vai ao reparo quando o deck não tem fatos nem na capa (que não tem
            # "fontes"): não há o que citar, e o reparo apagava o número ("Adolescentes precisam de pelo menos 8 horas
            # de sono" virou "…precisam de sono por noite") e gastava chamadas (09/12/2026). O aviso continua no relatório.
            if slide is not None and (not facts or slide.kind == "capa"):
                warnings = [d for d in warnings if d.code != "A012"]
            if (not errors and not warnings) or attempt >= repair_max:
                return slide, ds, attempt + 1, raw
            # O modelo devolveu no reparo o mesmo texto da tentativa anterior: outra chamada devolve o mesmo de novo
            # (horta, 09/12/2026: 10 respostas repetidas em 46 chamadas). Vale para slide sem erro; com erro, insiste.
            if not errors and slide is not None and attempt > 0 and raw == last_raw:
                return slide, ds, attempt + 1, raw
            last_raw = raw
            if not errors and slide is not None and all(d.code == "A009" for d in warnings):
                return slide, ds, attempt + 1, raw  # avisos leves não justificam nova chamada
            attempt += 1
            previous = (
                json.dumps(_load_json(raw), ensure_ascii=False)
                if mode == "json" and slide is not None
                else (raw or "")[:3000]
            )
            # Só o que vai ao reparo entra no pedido: o aviso filtrado acima (A011; A012 da capa ou sem fatos) não
            # volta ao modelo junto com outro aviso (capa da horta, 09/12/2026: "2026" apagado por causa do A018).
            user = (
                f"{base_user}\n\nSua resposta anterior:\n{previous}\n\n"
                f"Problemas encontrados:\n{diagnostics_feedback(errors + warnings)}\n"
                "Corrija SOMENTE os campos indicados e mantenha o restante."
            )

    # 2. Conteúdo por slide: candidatos, reparo, verificação de sustentação
    slides = []
    for k, plan in enumerate(outline["slides"]):
        kind = plan["tipo"] if plan["tipo"] in kinds else "topicos"
        ids = [i for i in plan.get("fatos", []) if i in facts]
        slide_topics = [t for t in topics if t["nome"] in plan.get("topicos", [])]
        say(f"Slide {k + 1}/{len(outline['slides'])}: {kind}")
        if kind == "citacao":
            quoted = quote_slide(facts, ids, notes=plan.get("objetivo"))
            if quoted is not None:  # citação literal montada do fato, sem o modelo reescrever
                slides.append(quoted)
                result.candidates.append(
                    {
                        "slide": k + 1,
                        "candidate": 0,
                        "attempts": 0,
                        "score": 0,
                        "diagnostics": [],
                        "alto": print_slide(quoted),
                        "deterministic": True,
                    }
                )
                continue
            kind = "topicos"
        base_user = (
            f"Pedido original: {request}\nApresentação: {outline['titulo']}\n"
            f"Roteiro:\n{summary}\n\n"
            f"Escreva o slide {k + 1} (tipo {kind}).\nMensagem: {plan['mensagem']}\n"
            f"Objetivo: {plan['objetivo']}\nRegras do tipo: {KIND_RULES[kind]}"
            f"{title_budget(plan['mensagem'], kind)}\n\n"
            f"Fatos para este slide:\n{facts_block(ids, facts)}"
        )
        if slides:
            previous = [
                {"titulo": s.title or s.text, "itens": [t[:110] for t in alto_blocks(s)[:6]]}
                for s in slides
            ]
            base_user += (
                "\n\nSlides já escritos (não repetir seus itens):\n"
                + json.dumps(previous, ensure_ascii=False)
            )
            if kind == "conclusao":
                base_user += ("\nEsta conclusão deve propor uma atividade/decisão nova, com duas ações. "
                              "Não copie rótulos anteriores nem volte a explicar o mecanismo ou a avaliação. "
                              "Use verbos de ação e critérios para o próximo passo.")
        if kind == "imagem":
            base_user += f"\nBusca sugerida pelo roteiro: {plan.get('busca_imagem', '')}"
        if slide_topics:
            base_user += "\n\nEste slide DEVE tratar, no texto visível, de: " + "; ".join(
                f"{t['nome']} (palavras: {', '.join(t['termos'][:3])})" for t in slide_topics
            )
        if ids and len(ids) < 3:
            others = [i for i in fact_ids if i not in ids][:4]
            if others:
                base_user += f"\n\nOutros fatos que podem ajudar:\n{facts_block(others, facts)}"
        if mode != "json":
            from .alto import grammar_text

            rules = "\n".join(
                line
                for line in grammar_text().splitlines()
                if line.strip() and not line.lstrip().startswith(("//", "%"))
            )
            base_user += (
                "\n\nResponda SOMENTE com o bloco SlideDSL Alto deste slide (começando por "
                f"'{kind} {{'), sem comentários nem Markdown.\nGramática:\n{rules}\n"
                f"Exemplo de formato:\n{EXAMPLES['topicos']}"
            )
        best = None
        for c in range(max(1, candidates)):
            initial = batch_raw.get(k) if c == 0 else None
            slide, ds, attempts, raw = produce(kind, base_user, k, c, slide_topics,
                                               initial=initial)
            score = score_slide(slide, ds, facts) if slide else -1000
            result.candidates.append(
                {
                    "slide": k + 1,
                    "candidate": c,
                    "attempts": attempts,
                    "score": score,
                    "diagnostics": [d.model_dump() for d in ds],
                    "alto": print_slide(slide) if slide else None,
                }
            )
            if slide is not None and (best is None or score > best[0]):
                best = (score, slide, ds, raw)
        if best is None:
            raise DSLException(
                ds
                or [
                    Diagnostic(
                        code="P001", severity="ERRO", message=f"Slide {k + 1} sem candidato válido."
                    )
                ]
            )
        _, slide, ds, raw = best
        errors = [d for d in ds if d.severity == "ERRO"]
        if slide.kind == "imagem" and errors and all(d.code == "A010" for d in errors):
            # Recompor sem chamada nova: a coluna ao lado da foto é estreita; em tópicos o
            # mesmo texto ganha a largura toda. Conteúdo do modelo não é cortado.
            wide = slide.model_copy(update={"kind": "topicos", "image_query": None,
                                            "image_file": None, "caption": None})
            wide_ds = check_slide(wide, facts, theme, slide_topics)
            if not any(d.severity == "ERRO" for d in wide_ds):
                say(f"Slide {k + 1}: texto não coube ao lado da foto; recomposto em tópicos")
                slide, ds, kind = wide, wide_ds, "topicos"
        if kind == "imagem":
            plan["busca_imagem"] = slide.image_query
        if slide.kind == "capa" and not slide.notes and plan.get("objetivo"):
            # Capa sem notas (horta no 4B, 09/12/2026): o apresentador recebe o objetivo do roteiro.
            slide.notes = end_sentence(clean_notes(plan["objetivo"], facts))

        # Sustentação: o melhor candidato é conferido contra os fatos que cita.
        if verify_support and facts:
            try:
                problems = check_support(call, slide, facts, k + 1)
                rounds = 0
                while problems and rounds < repair_max:
                    rounds += 1
                    say(f"Slide {k + 1}: {len(problems)} frase(s) sem sustentação; corrigindo")
                    feedback = diagnostics_feedback(support_diagnostics(problems, k + 1))
                    previous = (
                        json.dumps(_load_json(raw), ensure_ascii=False)
                        if mode == "json"
                        else (raw or "")[:3000]
                    )
                    fixed, fixed_ds, _, fixed_raw = produce(
                        kind,
                        base_user,
                        k,
                        0,
                        slide_topics,
                        extra=(
                            f"\n\nSua resposta anterior:\n{previous}\n\n"
                            f"Frases que os fatos NÃO sustentam:\n{feedback}\n"
                            "Reescreva SOMENTE essas frases usando apenas o que os fatos "
                            "dizem e mantenha o restante."
                        ),
                    )
                    if fixed is None or any(d.severity == "ERRO" for d in fixed_ds):
                        break
                    new_problems = check_support(call, fixed, facts, k + 1)
                    if len(new_problems) <= len(problems):
                        slide, ds, raw, problems = fixed, fixed_ds, fixed_raw, new_problems
                    else:
                        break
                if problems:
                    corrected = apply_corrections(slide, problems)
                    corrected_ds = check_slide(corrected, facts, theme, slide_topics)
                    if not any(d.severity == "ERRO" for d in corrected_ds):
                        remaining = check_support(call, corrected, facts, k + 1)
                        if len(remaining) < len(problems):
                            slide, ds, problems = corrected, corrected_ds, remaining
                            say(f"Slide {k + 1}: correções do verificador aplicadas")
                result.support.append({"slide": k + 1, "problems": problems})
                ds = ds + support_diagnostics(problems, k + 1, severity="AVISO")
            except (ValueError, KeyError, TypeError) as exc:
                say(f"Slide {k + 1}: verificação de sustentação falhou ({exc})")
        slides.append(slide)
        result.diagnostics += ds

    deck = AltoDeck(title=outline["titulo"], theme=theme, slides=slides)
    if images:
        cover = next((s for s in slides if s.kind == "capa"), None)
        if cover:
            cover.image_query = outline["slides"][0].get("busca_imagem") or next(
                (s.image_query for s in slides if s.kind == "imagem" and s.image_query), None)
        result.image_results = resolve_images(
            deck, say, source=image_source, ai_profile=ai_profile,
            on_image_record=getattr(model, "record_image", None))
    result.coverage = coverage_report(slides, topics)
    missing = [c["topico"] for c in result.coverage if not c["coberto"]]
    if missing:
        say("Tópicos pedidos sem slide: " + ", ".join(missing))
    result.deck = deck
    return result


IMAGE_SOURCES = ("livres", "livres_ia", "ia")
MAX_AI_IMAGES = 3
STOP_QUERY = {"diagram", "illustration", "concept", "workflow", "steps", "decision", "vs",
              "and", "of", "the", "for", "with", "a", "an",
              # buscas em português (o 0.6B às vezes ignora o "em inglês"); app: images.ts
              "de", "da", "do", "das", "dos", "e", "em", "na", "no", "com", "para", "o", "as", "os", "um", "uma"}


def fallback_queries(query: str) -> list[str]:
    """Consultas mais simples para o Commons, que só indexa coisas concretas."""
    words = [w for w in re.findall(r"[^\W\d_]+(?:-[^\W\d_]+)*", query or "") if w.casefold() not in STOP_QUERY]
    options = [query, " ".join(words), " ".join(words[:2]), " ".join(words[-2:])]
    options += [w for w in words if len(w) > 4][:2]
    return [q for q in dict.fromkeys(o.strip() for o in options) if q]


def resolve_images(deck: AltoDeck, say=lambda m: None, *, source="livres", ai_profile="economica",
                   on_image_record=None, max_ai=MAX_AI_IMAGES):
    """Troca `buscar` por arquivo: foto livre, imagem por IA ou ambos; sem imagem, vira tópicos."""
    from .media import photographic_candidate, automatic_search, cache_image

    if source not in IMAGE_SOURCES:
        raise ValueError(f"Fonte de imagem deve ser uma de {IMAGE_SOURCES}.")
    audit, searches, downloads = [], {}, {}
    generated = 0
    for n, s in enumerate(deck.slides, 1):
        if s.kind not in {"capa", "imagem"} or s.image_file or not s.image_query:
            continue
        entry = {"slide": n, "query": s.image_query, "tried": []}
        audit.append(entry)
        if source in ("livres", "livres_ia"):
            try:
                queries = fallback_queries(s.image_query)
                if source == "livres_ia":
                    # Com IA de reserva, não aceitar foto de busca ampla demais (palavra solta
                    # como "technology" trouxe retrato sem relação com o slide).
                    queries = queries[:2]
                for query in queries:
                    if query not in searches:
                        # Provedores automáticos (Openverse, NASA em temas espaciais e Commons se houver
                        # contato): só Commons dava 403 sem contato e nenhuma foto (teste de 24/11/2026).
                        searches[query] = automatic_search(query, wait_for_provider=True)
                    found = searches[query]
                    # Keep the original slide subject even when a broader fallback is searched.
                    found = {**found, "results": [{**i, "central_query": s.image_query,
                              "people_request": s.title or ""} for i in found["results"]]}
                    entry["tried"].append({
                        "query": query, "providers": found.get("providers", []),
                        "candidates": [{"id": i["id"], "title": i["title"],
                                        "eligible": bool(photographic_candidate(i))}
                                       for i in found["results"]]})
                    item = next((i for i in found["results"] if photographic_candidate(i)), None)
                    if item:
                        if item["id"] not in downloads:
                            downloads[item["id"]] = cache_image(item["id"])
                        entry["selected"] = downloads[item["id"]]
                        # Fonte/licença ficam no catálogo; o compilador as traz ao slide/notas.
                        say(f"Imagem: {item['title'][:60]}")
                        break
            except Exception as exc:
                entry["error"] = str(exc)
                say(f"Foto livre indisponível ({exc}).")
        if "selected" not in entry and source in ("livres_ia", "ia") and generated < max_ai:
            from .ai_images import generate_image

            try:
                say(f"Gerando imagem por IA para o slide {n}")
                generated += 1
                asset, _ = generate_image(s.title or deck.title, s.image_query,
                                          profile=ai_profile, on_record=on_image_record)
                entry["selected"] = asset
                entry["ai"] = True
            except Exception as exc:
                entry["ai_error"] = str(exc)
                say(f"Imagem por IA indisponível ({exc}).")
        if "selected" in entry:
            s.image_file = entry["selected"]["asset"]
            continue
        if s.kind == "imagem":
            say(f"Slide {n} sem imagem aprovada; usando cartões tipográficos.")
    return audit


# ---------------------------------------------------------------------------
# Orquestração com arquivos de auditoria


class NoFactsError(ValueError):
    """A pesquisa terminou sem nenhuma ficha verificada."""


def default_max_calls(n_slides: int | None) -> int:
    """Limite padrão de chamadas: 60 servia para 6 slides; com 8, o 4B local parava no último (26/11)."""
    return min(200, max(60, 10 * (n_slides or 6)))


def create_presentation(request, out_dir: Path, model, *, max_calls=None, on_usage=None, **options):
    """Contabilizar também pesquisa/falhas, inclusive antes de existir roteiro."""
    from .model_usage import RecordedModel

    if max_calls is None:
        max_calls = default_max_calls(options.get("n_slides"))

    tracked = RecordedModel(model, out_dir, max_calls=max_calls, on_usage=on_usage)
    report = None
    try:
        report = _create_presentation(request, out_dir, tracked, **options)
        report["content_calls"] = report["calls"]
        return report
    finally:
        if report is None:
            path = out_dir / "relatorio.json"
            report = json.loads(path.read_text("utf-8")) if path.exists() else {"valid": False}
        report["usage"] = tracked.summary()
        report["calls"] = len(tracked.records)
        (out_dir / "relatorio.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2, default=str),
            "utf-8",
        )


def _create_presentation(
    request: str,
    out_dir: Path,
    model,
    *,
    research_provider: str | None = "searxng",
    langs=("pt", "en"),
    dossier=None,
    document_ids: list[str] | None = None,
    sources_mode: str | None = None,
    n_slides: int = 6,
    theme: str = "claro",
    mode: str = "json",
    candidates: int = 1,
    repair_max: int = 2,
    images: bool = False,
    seed: int = 42,
    temperature: float = 0.2,
    strict: bool = False,
    preview: bool = True,
    progress: Callable[[str], None] | None = None,
    fetcher=None,
    contact: str | None = None,
    allow_without_facts: bool = False,
    verify_support: bool = True,
    coverage: bool = True,
    fallback_wikipedia: bool = False,
    batch: bool = False,
    image_source: str = "livres",
    ai_profile: str = "economica",
) -> dict:
    """Pesquisa → roteiro → slides → PPTX. Grava todos os passos em `out_dir`."""
    sections = None
    from dataclasses import asdict
    import time

    from .alto_compile import build_alto
    from .compiler import compile_ir

    say = progress or (lambda message: None)
    out_dir.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    (out_dir / "pedido.txt").write_text(request + "\n", "utf-8")
    report = {
        "request": request,
        "mode": mode,
        "candidates": candidates,
        "batch": batch,
        "image_source": image_source if images else None,
        "model": getattr(model, "metadata", {}),
        "research": research_provider,
    }
    if sources_mode not in (None, "documentos", "documentos+internet"):
        raise ValueError("Fontes deve ser documentos ou documentos+internet.")
    if sources_mode and not document_ids:
        raise ValueError("O modo de fontes exige ao menos um documento.")
    if document_ids:
        if dossier is not None:
            raise ValueError("Use documentos ou dossiê existente, não ambos.")
        from .documents import dossier_from_documents, merge_document_dossier

        say("Extraindo fatos dos arquivos de base")
        dossier = dossier_from_documents(document_ids, request, model)
        from .documents import document_sections

        sections = document_sections(document_ids, dossier.facts)
        dossier.save(out_dir / "dossie.json")
        if sources_mode == "documentos+internet":
            from .research import research

            web = research(request, model=model, provider=research_provider or "searxng",
                           langs=langs, progress=say, contact=contact)
            dossier = merge_document_dossier(dossier, web)
        else:
            research_provider = None
        report.update(research=research_provider, sources_mode=sources_mode or "documentos")
    if theme == "auto":
        from .auto_theme import choose_theme

        theme = choose_theme(request)
    report["theme"] = theme
    say(f"Estilo escolhido: {theme}")
    if dossier is None and research_provider:
        from .research import default_fetcher, research

        say("Pesquisando na internet")
        dossier = research(
            request,
            model=model,
            provider=research_provider,
            langs=langs,
            fetcher=fetcher or default_fetcher,
            progress=say,
            contact=contact,
            fallback_wikipedia=fallback_wikipedia,
        )
    facts = dossier.fact_map() if dossier else {}
    if dossier:
        dossier.save(out_dir / "dossie.json")
        report["facts"] = len(facts)
        report["sources"] = len(dossier.sources)
        if not facts and not allow_without_facts:
            errors = [e["error"] for e in dossier.log if e.get("error")]
            hint = ""
            if any("searxng" in e.casefold() for e in errors):
                hint = (
                    " O SearXNG não respondeu: confira o Docker Desktop e rode "
                    "scripts\\iniciar_searxng.cmd (ou reinicie o contêiner slidedsl-searxng)."
                )
            elif any("403" in e and "wikipedia" in e.casefold() for e in errors) or any(
                "HTTP 403" in e for e in errors
            ):
                hint = (
                    " A Wikipedia recusou o acesso (403): informe um contato (e-mail ou site) "
                    "no campo Contato ou em SLIDEDSL_CONTACT, conforme a política da Wikimedia."
                )
            report["errors"] = [{"code": "R001", "message": "Pesquisa sem fatos.", "log": errors}]
            (out_dir / "relatorio.json").write_text(
                json.dumps(report, ensure_ascii=False, indent=2, default=str), "utf-8"
            )
            raise NoFactsError(
                "A pesquisa não encontrou fatos verificáveis"
                + (f" ({errors[0][:160]})" if errors else "")
                + "."
                + hint
                + " Sem fatos, o modelo tende a inventar exemplos; marque 'Continuar sem"
                " pesquisa' para gerar mesmo assim."
            )
    generation = GenerationResult(request=request)
    try:
        generate_alto(
            request,
            model,
            facts=facts,
            n_slides=n_slides,
            theme=theme,
            mode=mode,
            candidates=candidates,
            repair_max=repair_max,
            images=images,
            seed=seed,
            temperature=temperature,
            progress=say,
            result=generation,
            verify_support=verify_support,
            coverage=coverage,
            batch=batch,
            image_source=image_source,
            ai_profile=ai_profile,
            sections=sections,
        )
    finally:
        with (out_dir / "chamadas.jsonl").open("w", encoding="utf-8") as f:
            for call in generation.calls:
                f.write(json.dumps(asdict(call), ensure_ascii=False) + "\n")
        (out_dir / "candidatos.json").write_text(
            json.dumps(generation.candidates, ensure_ascii=False, indent=2), "utf-8"
        )
    (out_dir / "roteiro.json").write_text(
        json.dumps(generation.outline, ensure_ascii=False, indent=2), "utf-8"
    )
    (out_dir / "imagens.json").write_text(
        json.dumps(generation.image_results, ensure_ascii=False, indent=2), "utf-8"
    )
    (out_dir / "apresentacao.slda").write_text(generation.source, "utf-8")
    quality = {
        "topicos_pedidos": generation.topics,
        "cobertura": generation.coverage,
        "sustentacao": generation.support,
    }
    (out_dir / "qualidade.json").write_text(
        json.dumps(quality, ensure_ascii=False, indent=2), "utf-8"
    )
    report["coverage"] = generation.coverage
    report["unsupported"] = [
        {"slide": x["slide"], "texto": p["texto"], "motivo": p["motivo"]}
        for x in generation.support
        for p in x["problems"]
    ]
    built = build_alto(generation.deck, facts)
    (out_dir / "validacao.json").write_text(
        json.dumps(built.report(strict), ensure_ascii=False, indent=2), "utf-8"
    )
    report.update(
        calls=len(generation.calls),
        seconds=round(time.monotonic() - started, 1),
        valid=built.success(strict),
    )
    if built.dsl:
        (out_dir / "apresentacao.sld").write_text(built.dsl, "utf-8")
    if built.success(strict):
        info = compile_ir(built.validation.ir, out_dir / "apresentacao.pptx", strict=strict)
        report["pptx"] = str(out_dir / "apresentacao.pptx")
        report["inspection"] = {k: v for k, v in info["inspection"].items() if k != "slides"}
        if preview:
            from .ir_preview import contact_sheet, render_deck

            paths = render_deck(built.validation.ir, out_dir / "previa", 0.6)
            report["preview"] = str(contact_sheet(paths, out_dir / "previa.png"))
    else:
        report["errors"] = [d.model_dump() for d in built.errors]
    (out_dir / "relatorio.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2, default=str), "utf-8"
    )
    return report
