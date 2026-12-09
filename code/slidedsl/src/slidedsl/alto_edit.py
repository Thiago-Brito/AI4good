"""Edit a single parsed block, preserving all other source bytes and whitespace."""

import json
from pathlib import Path

from lark import Tree

from .alto import SLIDE_KINDS, AltoDeck, AltoSlide, alto_parser, parse_alto, print_slide
from .alto_generation import (CONTENT_SYSTEM, KIND_RULES, check_slide, clean_visible,
                              diagnostics_feedback, facts_block, json_to_slide, slide_schema)
from .diagnostics import DSLException
from .models.base import generate_text


def slide_spans(source):
    tree = alto_parser().parse(source).children[0]
    return [(c.meta.start_pos, c.meta.end_pos) for c in tree.children
            if isinstance(c, Tree) and str(c.data) in (*SLIDE_KINDS, "ciclo")]  # ciclo = etapas com cycle


def replace_slide(source, number, slide):
    spans = slide_spans(source)
    if not 1 <= number <= len(spans):
        raise ValueError("Número de slide fora do deck.")
    start, end = spans[number - 1]
    line_start = source.rfind("\n", 0, start) + 1
    indent = source[line_start:start]
    indent = indent if not indent.strip() else ""
    replacement = print_slide(slide, indent=indent)[len(indent):]
    if "\r\n" in source:
        replacement = replacement.replace("\n", "\r\n")
    return source[:start] + replacement + source[end:]


# Palavras que pedem um tipo de slide. Medido em 23/11/2026 (scripts/teste_edicao.py): com todos os
# tipos liberados, o Qwen3 4B trocou 8 de 9 slides editados por `secao` (só título), perdendo itens e
# fontes, inclusive quando a instrução pedia comparação. Por isso o tipo só muda quando é pedido.
KIND_WORDS = {
    "comparacao": ("comparacao", "comparar", "compare", "comparativo", "versus"),
    "etapas": ("etapas", "passo a passo", "passos"),
    "ciclo": ("ciclo", "circulo", "que se repete"),
    "linha_do_tempo": ("linha do tempo", "cronologia", "cronologico"),
    "numeros": ("numeros", "estatisticas", "indicadores"),
    "citacao": ("citacao", "frase de destaque"),
    "grafico": ("grafico",),
    "imagem": ("imagem", "foto"),
    "topicos": ("topicos",),
    "secao": ("secao", "divisoria"),
    "capa": ("capa",),
    "conclusao": ("conclusao",),
}
CHANGE_VERBS = ("transform", "vire", "virar", "mude", "mudar", "converta", "converter", "troque",
                "trocar", "refaca como", "faca como", "em forma de", "use o tipo", "como um slide de",
                # Pedidos de quem manda um documento ("faça um gráfico das vendas", "resuma em tópicos"); a mesma
                # lista está em mobile/app/src/pipeline/edit.ts (casos comuns: test/fixtures/feira_tipos.json).
                "faca um", "faca uma", "monte um", "monte uma", "crie um", "crie uma", "gere um", "gere uma",
                "resuma em", "em um grafico", "em grafico", "em topicos", "em etapas", "em numeros")


# Frase do pedido quando o tipo do slide fica. A versão anterior ("Mantenha o tipo atual e todo o conteúdo que a
# instrução não mandar remover") fazia o 4B copiar o slide em pedidos de tom ("explique para crianças").
KEEP_KIND = ("Mantenha o tipo atual ({kind}) e as ideias do slide, mas reescreva o texto para cumprir a instrução: "
             "a nova versão não pode ser igual ao slide atual.\n")


def _plain(text):
    import unicodedata

    return "".join(c for c in unicodedata.normalize("NFD", text.casefold())
                   if unicodedata.category(c) != "Mn")


def allowed_kinds(instrucao: str, current: str) -> list[str]:
    """Tipos que a edição pode produzir: o atual, salvo pedido explícito de outro tipo."""
    text = _plain(instrucao)
    wants_change = any(v in text for v in CHANGE_VERBS)
    requested = [kind for kind, words in KIND_WORDS.items()
                 if kind in (*SLIDE_KINDS, "ciclo") and any(w in text for w in words)
                 and (wants_change or kind == "comparacao")]
    return requested or [current]


# Mensagens iguais às do celular (mobile/app/src/pipeline/edit.ts).
SAME_SLIDE = "A IA devolveu o mesmo slide; tente um pedido mais específico."
NEEDS_NUMBERS = "Para virar gráfico preciso de números: use um documento ou uma planilha (CSV)."
ALREADY_SHORT = "Este slide já está curto; não consegui encurtar mais."
NUMERIC_KINDS = {"grafico", "numeros"}
# Pedido de tamanho ("deixa mais curto", "resuma", "menos texto"): o resultado é conferido (teste real de 09/12/2026:
# o 4B encurtou 4% e o 0.6B do celular devolveu o slide mais longo). "curto" sozinho não basta: "fale de reuniões
# curtas" é assunto, não tamanho. Mesma expressão em edit.ts.
SHORTER = (r"\b(?:mais|bem|tao|muito) curt[oa]s?\b|\b(?:deix|fica|fique|torn)\w* (?:\w+ ){0,3}curt[oa]s?\b"
           r"|resum|encurt|menos texto|enxug|reduz")
SHORTER_PART = ("titulo", "rotulo", "legenda")
SHORTER_GOAL = .9  # "mais curto" = no máximo 90% dos caracteres visíveis do slide atual


def wants_shorter(instrucao: str) -> bool:
    import re

    text = _plain(instrucao)
    # "muda o título para algo mais curto" pede outro título, não o slide inteiro mais curto.
    return re.search(SHORTER, text) is not None and not any(w in text for w in SHORTER_PART)


# Pedido de menos itens ("menos itens", "só 3", "no máximo 3 etapas", "tire um", "remova o último item"). Só com ele o
# "mais curto" tira um item; sem ele, os textos de cada item são encurtados e os itens ficam (0.9.1). Mesma expressão
# em edit.ts.
_ITEM_WORDS = "(?:itens|item|topicos|topico|etapas|etapa|passos|passo|pontos|ponto|marcos|marco|cartoes|cartao)"
_COUNT_WORDS = {"um": 1, "uma": 1, "dois": 2, "duas": 2, "tres": 3, "quatro": 4, "cinco": 5}
FEWER = (rf"\bmenos {_ITEM_WORDS}\b|\b(?:so|somente|apenas|no maximo) (\d|dois|duas|tres|quatro|cinco)"
         rf"(?: {_ITEM_WORDS}\b|(?=$|[,.;!?]))|\b(?:tir|remov|exclu|apag|cort)\w* "
         rf"(?:(?:um|uma|o ultimo|a ultima|\d|dois|duas) {_ITEM_WORDS}\b|(?:um|uma|o ultimo|a ultima)$)")


def _fewer_match(instrucao: str):
    import re

    return re.search(FEWER, _plain(instrucao).rstrip(".!?"))


def wants_fewer_items(instrucao: str) -> bool:
    return _fewer_match(instrucao) is not None


# Pedido só de título novo ("mude o título", "título mais chamativo", "troque o título para algo sobre X"): a IA escreve
# outro título (até TITLE_EDIT_MAX caracteres) e o resto do slide fica. Não vale com "sem mudar o título"/"mantenha o
# título" nem quando o pedido tem outro alvo antes do título ou depois de "e"/vírgula ("mude o título e encurte os
# itens"): aí o slide é refeito como antes. Mesma expressão em edit.ts; casos em v091_titulo.json.
_TITLE_OTHER = (rf"\b(?:{_ITEM_WORDS}|detalhes?|textos?|subtitulo|notas?|fotos?|imagem|imagens|rotulos?|legendas?"
                r"|slide inteiro|resto)\b")
_TITLE_KEEP = (r"\b(?:sem|nao|nunca|mantenha|mantem|manter|mantendo|mantenho|preserve|preservar|mesmo)\b"
               r"(?: \w+){0,3}? titulos?\b")
TITLE_EDIT_MAX = 60


def wants_title_change(instrucao: str) -> bool:
    import re

    text = re.sub(r"\s+", " ", _plain(instrucao))
    at = re.search(r"\btitulos?\b", text)
    if at is None or re.search(_TITLE_KEEP, text):
        return False
    rest = re.search(r"(?:,| e | tambem | alem )(.*)$", text[at.start():])
    return not re.search(_TITLE_OTHER, text[:at.start()]) and not re.search(_TITLE_OTHER, rest.group(1) if rest else "")


def asked_item_count(instrucao: str) -> int | None:
    """"só 3", "no máximo 3 etapas": quantos itens o pedido quer (None se não diz)."""
    m = _fewer_match(instrucao)
    word = m.group(1) if m else None
    return (_COUNT_WORDS.get(word) or int(word)) if word else None


def has_number_fact(facts) -> bool:
    """Há algum fato com número (para um slide de números ou gráfico não sair com valores inventados)?"""
    from .alto import number_tokens

    return any(number_tokens(f"{f.get('claim') or ''} {f.get('quote') or ''} {f.get('value') or ''}")
               for f in (facts or {}).values())


def visible_text(slide: AltoSlide) -> str:
    """Texto visível do slide, uma linha por campo (porte de visibleText de edit.ts)."""
    lines = [slide.title, slide.subtitle, slide.text, slide.caption, slide.unit]
    lines += [f"- {i.label}: {i.detail or ''}" for i in slide.items]
    for side in slide.sides:
        lines += [f"[{side.name}]"] + [f"- {i.label}: {i.detail or ''}" for i in side.items]
    lines += [f"- {v.value}: {v.label}" for v in slide.values]
    lines += [f"- {m.date} {m.label}: {m.detail or ''}" for m in slide.milestones]
    lines += [f"- {b.label}: {b.value}" for b in slide.bars]
    return "\n".join(str(x) for x in lines if x)


def cut_clause(text: str, limit: int, minimum: int = 12) -> str:
    """Texto até a última frase ou oração completa (ponto, vírgula, ponto e vírgula, dois-pontos, travessão) que
    cabe em `limit`; "" se nenhuma cabe. Nunca corta no meio da frase ("…como cozinhar ou organizar"). Mesma regra
    de cutClause (generate.ts)."""
    import re

    t = (text or "").strip()
    if len(t) <= limit:
        return t
    best = ""
    for m in re.finditer(r"[.!?;:,](?=\s)|\s[—–-](?=\s)", t):
        head = t[:m.start()].rstrip()
        if len(head) >= limit:
            break
        if len(head) >= minimum and len(head.split()) >= 3:
            best = head
    return best + "." if best and t[-1] in ".!?" else best


# ---- Condensação de uma frase sem IA (0.9.1): porte de clauseHeads/condense de generate.ts ----
_TRAILING_PAIRS = {"com base", "por meio", "de acordo", "a partir", "por causa", "ao longo", "em relação"}
_BEFORE_PAUSE = {"mais", "menos", "sempre", "assim", "ainda", "mesmo", "desde", "cada", "tanto", "usar", "usa", "serve",
                 "servem"}
_NEEDS_CLAUSE = {"diz", "dizem", "disse", "garante", "garantem", "mostra", "mostram", "mostrou", "afirma", "afirmam",
                 "indica", "indicam", "significa", "permite", "permitem", "sabe", "sabem", "acha", "acredita", "revela",
                 "sugere", "explica", "prova", "demonstra", "estima-se", "foi", "era", "tanto", "tão", "forma", "modo",
                 "vez", "já", "sendo", "visto", "dado", "logo", "assim", "ainda", "mesmo", "sempre", "desde", "mais",
                 "menos", "isso", "isto"}
_AFTER_COMMA = r"(?:para que|o que|que|mas|porque|pois|quando|enquanto|onde|e|ou seja|isto é|[^\W\d_]+ndo|um|uma)"
_LOOSE_BREAKS = ["para que", "porque", "pois", "quando", "enquanto", "mas", "que", "e", "sem", "onde"]


def _last_word(text: str) -> str:
    import re

    return re.sub(r"[,;:]$", "", (text.split() or [""])[-1].lower())


def _strip_dangling(text: str) -> str:
    import re

    w = text.split()
    while True:
        last = re.sub(r"[,;:]$", "", w[-1].lower()) if w else ""
        if len(w) > 3 and f"{w[-2].lower()} {last}" in _TRAILING_PAIRS:
            del w[-2:]
        elif len(w) > 2 and last in _TRAILING:
            w.pop()
        else:
            break
    return re.sub(r"[\s,;:—–-]+$", "", " ".join(w))


def entity_words(text: str) -> set[str]:
    """Nomes próprios e siglas (palavra com maiúscula fora do começo da frase), sem acento e em minúsculas."""
    import re
    import unicodedata

    found = set()
    for k, raw in enumerate(text.split()):
        w = re.sub(r"^[\W_]+|[\W_]+$", "", raw)
        if any(c.isupper() for c in (w if k else w[1:])):
            plain = "".join(c for c in unicodedata.normalize("NFKD", w.lower()) if not unicodedata.combining(c))
            found.add(re.sub(r"[\W_]", "", plain))
    return found


def clause_heads(text: str | None, strict: bool = True, lists: bool = False) -> list[str]:
    """Começos de frase completos onde `text` pode terminar: fim de frase, ponto e vírgula, dois-pontos, travessão e a
    vírgula seguida de conectivo, gerúndio ou aposto; sem `strict` (pedido de "mais curto"), também qualquer vírgula
    e o conectivo sem vírgula. Fica de fora o começo curto, que termina em palavra solta, com parêntese aberto ou no
    meio de uma enumeração. `strict`: o começo mantém todos os números e nomes próprios. Mesma regra de clauseHeads
    (generate.ts)."""
    import re
    from .alto import number_tokens

    t = (text or "").strip()
    numbers, names = number_tokens(t), entity_words(t)
    loose = "" if strict else rf"|(,)\s|\s({'|'.join(_LOOSE_BREAKS)})\s"
    pattern = rf"([.!?;:])\s|\s[—–-]\s|,\s(?=({_AFTER_COMMA})\s){loose}"
    heads: list[str] = []
    for m in re.finditer(pattern, t, re.IGNORECASE):
        end = bool(m.group(1)) and m.group(1) in ".!?"
        head = t[:m.start() + (1 if end else 0)].rstrip()
        bare = head[:-1] if end else head
        bare_word = m.group(4) if not strict else None
        word = (m.group(2) or bare_word or "").lower()
        comma, tail = m.group(0).startswith(","), t[m.end():]
        count = len(bare.split())
        if len(bare) < 12 or count < (6 if word in ("um", "uma") else 4 if bare_word else 3) or _strip_dangling(bare) != bare:
            continue
        if bare.count("(") != bare.count(")"):
            continue
        if bare_word and (_last_word(bare) in _BEFORE_PAUSE or _last_word(bare) in _NEEDS_CLAUSE):
            continue
        # `lists` (último recurso do "mais curto", antes do corte na palavra): a vírgula dentro da enumeração também vale.
        if (comma or word == "e") and (":" in bare or (not (lists and comma) and re.search(
                r"^(?:\S+\s){0,3}\S+(?:,\s|\s(?:e|ou)\s)", re.sub(r"^(?:e|que|mas)\s", "", tail)))):
            continue
        if word == "e" and not comma and (len(tail.split()) < 3 or (
                "," in bare and len(bare[bare.rindex(",") + 1:].split()) <= 4)):
            continue
        if strict and not (numbers <= number_tokens(bare) and names <= entity_words(bare)):
            continue
        if head not in heads:
            heads.append(head)
    return heads


def condense(text: str | None, limit: int, strict: bool = True) -> str:
    """Frase condensada para caber em `limit`, sem IA e sem inventar: saem os parênteses (em `strict`, só os que não
    têm número nem nome próprio) e, se ainda não couber, a frase termina na oração completa mais longa que cabe
    (clause_heads). Nunca corta no meio da oração; "" se nada cabe. Mesma regra de condense (generate.ts)."""
    import re
    from .alto import number_tokens

    t = (text or "").strip()
    if len(t) <= limit:
        return t

    def drop(m):
        inner = m.group(1)
        return "" if not strict or (not number_tokens(inner) and not entity_words(f"x {inner}")) else m.group(0)

    t = re.sub(r"\s{2,}", " ", re.sub(r"\s+([,.;:!?])", r"\1", re.sub(r"\s*\(([^()]*)\)", drop, t))).strip()
    if len(t) <= limit:
        return t
    # A frase que terminava em ponto continua terminando em ponto (ele conta no limite).
    full = [h + "." if t[-1] in ".!?" and h[-1] not in ".!?" else h for h in clause_heads(t, strict)]
    return next(iter(sorted((h for h in full if len(h) <= limit), key=lambda h: -len(h))), "")


# Palavras em que o corte na palavra inteira também não pode terminar ("…organiza os objetos antes"); igual em edit.ts.
_SOFT_END = {"antes", "depois", "como", "mais", "menos", "quando", "onde", "porque", "pois", "mas", "muito", "cada",
             "seu", "sua", "seus", "suas", "são", "foi", "ser", "está", "tem", "pode"}


def _word_cut(detail: str, limit: int) -> str:
    """Último recurso do encurtamento: corte na palavra inteira, sem terminar em preposição, artigo ou advérbio solto."""
    words = short_title(detail, limit).rstrip(".").split(" ")
    while len(words) > 3 and words[-1].lower().rstrip(",;:") in _SOFT_END | _TRAILING:
        words.pop()
    short = " ".join(words).rstrip(",;:")
    return short + "." if detail.endswith(".") else short


def encurtar_slide(slide: AltoSlide, goal: int, fewer: bool = False) -> AltoSlide:
    """Encurtamento sem IA até o texto visível ter no máximo `goal` caracteres. Primeiro os textos de cada item: o
    detalhe fica na oração completa mais longa que cabe em 60% dele (sem ela, na oração completa mais curta) e o
    rótulo com mais de 32 caracteres, na oração que cabe em 60%. Só se ainda não couber sai o último item (com 3 ou
    mais; 4 no ciclo) e, por fim, os detalhes são cortados na palavra inteira. `fewer` (o pedido fala em menos
    itens): o último item sai logo. Mesma regra de shortenSlide (edit.ts)."""
    out = slide.model_copy(deep=True)

    def holders():
        return [*out.items, *(i for side in out.sides for i in side.items), *out.milestones]

    def limit(text, floor=40):
        return max(floor, int(len(text) * .6))

    def droppable():
        return len(out.items) >= (4 if out.cycle else 3)

    if fewer and droppable():
        out.items.pop()
    cut = set()
    for holder in holders():
        detail = (holder.detail or "").strip()
        if not detail:
            continue
        short = condense(detail, limit(detail), False) or next(iter(sorted(
            (h for h in clause_heads(detail, False) if len(h) < len(detail)), key=len)), "")
        if short and len(short) < len(detail):
            holder.detail = short
            cut.add(id(holder))
    if len(visible_text(out)) > goal:
        for holder in holders():
            label = (holder.label or "").strip()
            short = condense(label, limit(label, 24), False).rstrip(".") if len(label) > 32 else ""
            if short:
                holder.label = short
    if len(visible_text(out)) > goal and not fewer and droppable():
        out.items.pop()
    if len(visible_text(out)) > goal:
        for holder in holders():
            detail = (holder.detail or "").strip()
            if id(holder) not in cut and len(detail) > 40:
                dot = "." if detail[-1] in ".!?" else ""
                heads = [h if h[-1] in ".!?" else h + dot for h in clause_heads(detail, False, True)]
                holder.detail = next(iter(sorted((h for h in heads if len(h) <= limit(detail)), key=lambda h: -len(h))),
                                     "") or _word_cut(detail, limit(detail))
    return out


def refazer_slide(deck_slda, numero, instrucao, fatos, modelo, *, roteiro=None, repair_max=1):
    if not instrucao.strip() or len(instrucao) > 2000:
        raise ValueError("Escreva uma instrução de 1 a 2000 caracteres.")
    deck = parse_alto(deck_slda)
    if not 1 <= numero <= len(deck.slides):
        raise ValueError("Número de slide fora do deck.")
    facts = fatos or {}
    current = deck.slides[numero - 1]
    # Ciclo é etapas com cycle: refazer mantém o ciclo (antes voltava a etapas comuns).
    current_kind = "ciclo" if current.cycle else current.kind
    kinds = allowed_kinds(instrucao, current_kind)
    # Números e gráfico só com números de verdade: sem fato com número, o pedido de virar gráfico é recusado antes
    # de chamar o modelo (teste real de 09/12/2026: o 4B devolveu barras 100, 90, 80 inventadas e o A007 era só aviso).
    numbered = has_number_fact(facts)
    if not numbered:
        kinds = [k for k in kinds if k not in NUMERIC_KINDS or k == current_kind]
        if not kinds:
            raise ValueError(NEEDS_NUMBERS)
    keeps_kind = kinds == [current_kind]
    shorter = keeps_kind and wants_shorter(instrucao)
    # Pedido de menos itens ("só 3", "tire um"): só com ele o "mais curto" pode tirar um item (0.9.1).
    count = len(current.items)
    fewer = keeps_kind and wants_fewer_items(instrucao) and count >= (4 if current.cycle else 3)
    # Pedido só de título novo (0.9.1): a IA escreve o título e o resto do slide fica, como no celular.
    title_change = keeps_kind and bool(current.title) and not shorter and not fewer and wants_title_change(instrucao)
    title_max = max(TITLE_EDIT_MAX, len(current.title or ""))
    before = visible_text(current)
    variants = []
    for kind in kinds:
        variants.append({"type": "object", "properties": {
            "tipo": {"type": "string", "enum": [kind]},
            "conteudo": slide_schema(kind, list(facts))}, "required": ["tipo", "conteudo"]})
    schema = {"type": "object", "properties": {"slide": variants[0] if len(variants) == 1
                                                else {"anyOf": variants}}, "required": ["slide"]}
    neighbors = [print_slide(s) for i, s in enumerate(deck.slides)
                 if abs(i - (numero - 1)) == 1]
    outline = roteiro or [{"numero": i + 1, "tipo": s.kind, "titulo": s.title}
                           for i, s in enumerate(deck.slides)]
    base = (f"Deck: {deck.title}\nRoteiro: {json.dumps(outline, ensure_ascii=False)}\n"
            f"Slide atual {numero}:\n{print_slide(current)}\nVizinhos (não repetir):\n"
            + "\n".join(neighbors) + f"\nInstrução: {instrucao}\n"
            + (KEEP_KIND.format(kind=current_kind) if keeps_kind
               else f"Mude o tipo do slide para: {', '.join(kinds)}.\n")
            + (f"O texto do slide atual tem {len(before)} caracteres: a nova versão precisa ter no máximo "
               f"{int(len(before) * .7)}. Mantenha os rótulos e encurte cada detalhe para uma frase curta."
               + ("" if fewer or not count else f" Mantenha os {count} itens.") + "\n"
               if shorter else "")
            + (f'O pedido é só sobre o título: escreva um título NOVO, diferente de "{current.title}", com até '
               f"{title_max} caracteres. O resto do slide fica como está.\n" if title_change else "")
            + "Regras por tipo: " + json.dumps(KIND_RULES, ensure_ascii=False)
            + "\nFatos: " + facts_block(list(facts), facts, all_facts=True))

    def write(user, seed, repairs, temperature=.2):
        """1 chamada + até `repairs` reparos (no máximo 1); devolve o slide aceito ou levanta o erro."""
        last = min(1, max(0, repairs))
        for attempt in range(last + 1):
            raw = generate_text(modelo, CONTENT_SYSTEM, user, response_schema=schema,
                                temperature=temperature, seed=seed + attempt,
                                context={"stage": "refazer_slide", "slide": numero, "attempt": attempt})
            try:
                data = json.loads(raw)["slide"]
                slide = clean_visible(json_to_slide(data["tipo"], data["conteudo"]), facts)
                # A request to change text keeps the selected photo unless its type changes.
                if slide.kind == current.kind and slide.kind in {"capa", "imagem"}:
                    slide.image_file = current.image_file
                if slide.kind == "capa":
                    slide.author = current.author
                parsed = parse_alto('deck "edição" {\n' + print_slide(slide) + '\n}')
                ds = check_slide(parsed.slides[0], facts, deck.theme)
                # Em slide de números/gráfico o número é o conteúdo: número fora dos fatos citados (A007) bloqueia,
                # como em usar_documento e no writeSlide do celular.
                invented = slide.kind in NUMERIC_KINDS and numbered and any(d.code == "A007" for d in ds)
                errors = [d for d in ds if d.severity == "ERRO"]
                repair = [d for d in ds if d.severity == "ERRO" or d.code in {"A007", "A012", "A018"}]
                if not repair or attempt == last:
                    if errors:
                        raise DSLException(ds)
                    if invented:
                        raise ValueError(NEEDS_NUMBERS)
                    return slide
                feedback = diagnostics_feedback(repair)
            except (ValueError, KeyError, TypeError, DSLException) as exc:
                if attempt == last:
                    raise
                feedback = str(exc)
            user += f"\nResposta anterior:\n{raw}\nRepare somente os problemas:\n{feedback}"
        raise ValueError("Slide não produzido.")

    def again(note, seed):
        """Segunda tentativa (1 chamada, outra semente e temperatura maior); None se sair inválida."""
        try:
            return write(base + "\n" + note, seed, 0, .6)
        except (ValueError, KeyError, TypeError, DSLException):
            return None

    def same(slide):
        return ("ciclo" if slide.cycle else slide.kind) == current_kind and visible_text(slide) == before

    retried = False
    try:
        slide = write(base, 42, repair_max)
    except (ValueError, KeyError, TypeError, DSLException):
        if not shorter:
            raise
        slide = None  # pedido de "mais curto": tenta de novo e, por fim, o compilador encurta o slide atual
    if title_change:
        def same_title(candidate):
            def key(text):
                return (text or "").strip().lower().rstrip(".!?")
            return candidate is None or key(candidate.title) == key(current.title)

        if same_title(slide):
            slide = again(f'Sua resposta anterior repetiu o título "{current.title}". Escreva outro título, com '
                          "outras palavras.", 52)
        if same_title(slide):
            raise ValueError(SAME_SLIDE)
        slide = current.model_copy(deep=True, update={"title": short_title(slide.title.strip(), title_max)})
        parsed = parse_alto('deck "edição" {\n' + print_slide(slide) + '\n}')
        ds = check_slide(parsed.slides[0], facts, deck.theme)
        if any(d.severity == "ERRO" for d in ds):
            raise DSLException(ds)
    elif slide is not None and same(slide):
        # O 4B devolvia o slide idêntico e o editor dizia que refez (teste real de 09/12/2026: 7 de 8 rodadas de
        # "explique para crianças" e "use um tom mais formal"). Uma nova tentativa; se repetir, avisa (edit_job não
        # guarda histórico nem versão quando a edição levanta erro).
        retried = True
        slide = again("Sua resposta anterior repetiu o slide atual sem mudanças. Reescreva as frases do slide para "
                      f"cumprir a instrução: {instrucao}", 52)
        if (slide is None or same(slide)) and not shorter:
            raise ValueError(SAME_SLIDE)
        slide = slide or current
    if shorter:
        goal = int(len(before) * SHORTER_GOAL)

        def size(candidate):
            return len(visible_text(candidate)) if candidate is not None else 10 ** 9

        if size(slide) > goal and not retried:
            second = again(("Sua resposta anterior não coube no slide" if slide is None else
                            f"Sua resposta anterior ficou com {size(slide)} caracteres e o slide atual tem {len(before)}")
                           + ". Escreva de novo, bem mais curto: uma frase curta por detalhe.", 62)
            if size(second) < size(slide):
                slide = second
        def complete(candidate):
            # Os itens ficam, salvo pedido de menos itens: a versão da IA que perdeu um item não serve.
            return fewer or (candidate is not None and len(candidate.items) >= count)

        if size(slide) > goal or not complete(slide):
            # A IA não encurtou: o compilador encurta (parte da versão da IA só se ela não ficou mais longa).
            start = slide if size(slide) <= len(before) and complete(slide) else current
            cut = encurtar_slide(start, goal, fewer)
            if len(visible_text(cut)) >= len(before):
                raise ValueError(ALREADY_SHORT)
            parsed = parse_alto('deck "edição" {\n' + print_slide(cut) + '\n}')
            if any(d.severity == "ERRO" for d in check_slide(parsed.slides[0], facts, deck.theme)):
                raise ValueError(ALREADY_SHORT)
            slide = cut
    return replace_slide(deck_slda, numero, slide)


def ajustar_alto(source, *, numero=1, tema=None, foto_buscar=None, foto_arquivo=None,
                  sem_foto=False, mover_para=None, excluir=False, titulo=None, subtitulo=None):
    deck = parse_alto(source)
    spans = slide_spans(source)
    if not 1 <= numero <= len(spans):
        raise ValueError("Número de slide fora do deck.")
    operations = sum(bool(x) for x in (tema, foto_buscar, foto_arquivo, sem_foto, mover_para, excluir,
                                       titulo, subtitulo))
    if operations != 1:
        raise ValueError("Escolha exatamente um ajuste.")
    if titulo or subtitulo:
        # Texto de um campo ditado por voz ("o título é ..."): só troca o campo que o slide já tem, como no celular.
        slide = deck.slides[numero - 1]
        field, name, value = ("title", "título", titulo) if titulo else ("subtitle", "subtítulo", subtitulo)
        if getattr(slide, field) is None:
            raise ValueError(f"Este slide não tem {name}.")
        setattr(slide, field, " ".join(value.split()))
        return replace_slide(source, numero, slide)
    if tema:
        from .auto_theme import choose_theme

        tema = choose_theme(deck.title) if tema == "auto" else tema
        AltoDeck(title=deck.title, theme=tema, slides=deck.slides)
        tree = alto_parser().parse(source).children[0]
        theme_node = next((c for c in tree.children if isinstance(c, Tree) and c.data == "tema"), None)
        if theme_node:
            return source[:theme_node.meta.start_pos] + f"tema {tema}" + source[theme_node.meta.end_pos:]
        position = source.index("{") + 1
        return source[:position] + f"\n  tema {tema}" + source[position:]
    if excluir or mover_para is not None:
        if excluir and len(spans) == 1:
            raise ValueError("O deck deve conservar pelo menos um slide.")
        blocks = [source[a:b] for a, b in spans]
        block = blocks.pop(numero - 1)
        if not excluir:
            if not 1 <= mover_para <= len(spans):
                raise ValueError("Destino fora do deck.")
            blocks.insert(mover_para - 1, block)
        # Preserve every block verbatim, including comments inside it.
        result, cursor = [], 0
        for i, (a, b) in enumerate(spans):
            result.append(source[cursor:a])
            result.append(blocks[i] if i < len(blocks) else "")
            cursor = b
        return "".join(result) + source[cursor:]
    slide = deck.slides[numero - 1]
    if slide.kind not in {"capa", "imagem"}:
        if not foto_arquivo:
            raise ValueError("Este tipo de slide não possui foto; refaça como imagem primeiro.")
        # Foto do aparelho em slide de outro tipo: vira slide de imagem, como no celular (setOwnPhoto em edit.ts).
        return foto_em_slide(source, numero, _asset(foto_arquivo))
    slide.image_file = None
    if foto_arquivo:
        slide.image_file = _asset(foto_arquivo)
        if slide.kind == "imagem":
            slide.image_query = None
    elif foto_buscar:
        from .alto_generation import resolve_images

        slide.image_query = foto_buscar
        resolve_images(AltoDeck(title=deck.title, theme=deck.theme, slides=[slide]), source="livres")
    if slide.kind == "imagem" and not slide.image_file:
        slide.image_query = slide.image_query or slide.title or "foto"
    return replace_slide(source, numero, slide)


def _asset(foto_arquivo):
    """Asset já enviado (/api/images/local) ou caminho de arquivo local (CLI)."""
    from .media import local_image, resolve_asset

    try:
        return resolve_asset(foto_arquivo)["asset"]
    except ValueError:
        path = Path(foto_arquivo)
        return local_image(path.name, path.read_bytes(), author="Foto do usuário",
                           license_note="Própria", rights_confirmed=True)["asset"]


PHOTO_TEXT = 70  # limite de detalhe/legenda no slide de imagem (KIND_RULES["imagem"]); igual ao celular
_TRAILING = {"a", "o", "as", "os", "um", "uma", "de", "do", "da", "dos", "das", "em", "no", "na", "nos", "nas",
             "para", "por", "pelo", "pela", "com", "sem", "e", "ou", "que", "se", "ao", "aos", "à", "às", "é",
             "sobre", "entre", "até", "sob"}


def short_title(text: str, limit: int) -> str:
    """Corta na palavra inteira, sem terminar em artigo/preposição (porte de shortTitle do app)."""
    out = ""
    for word in text.strip().split():
        nxt = f"{out} {word}" if out else word
        if len(nxt) > limit:
            break
        out = nxt
    words = out.split(" ")
    while len(words) > 2 and words[-1].lower().rstrip(",.;:") in _TRAILING:
        words.pop()
    out = " ".join(words).rstrip(",;:")
    return out or text.strip()[:limit]


def photo_candidates(current: AltoSlide, asset: str, fallback_title: str = "Foto") -> list[AltoSlide]:
    """Versões do slide como slide de imagem, da mais completa à mais simples (mesma ordem do celular)."""
    from .alto import Item

    def br(value):
        return (str(int(value)) if float(value).is_integer() else str(value)).replace(".", ",")

    raw = [(i.label, i.detail) for i in current.items]
    raw += [(i.label, i.detail) for side in current.sides for i in side.items]
    raw += [(f"{m.date} · {m.label}", m.detail) for m in current.milestones]
    raw += [(v.value, v.label) for v in current.values]
    raw += [(b.label, br(b.value) + (f" {current.unit}" if current.unit else "")) for b in current.bars]
    items = []
    for label, detail in raw:
        if not (label or "").strip():
            continue
        # Detalhe longo: fica até a última oração completa que cabe; sem oração que caiba, o item fica só com o
        # rótulo (antes era cortado na palavra: "…como cozinhar ou organizar"). Mesma regra de photoItems (edit.ts).
        detail = cut_clause(detail, PHOTO_TEXT)
        items.append(Item(label=short_title(label, 48), detail=detail or None))
    title = ((current.title or "").strip() or (current.text or "").strip() or fallback_title)
    caption = next((t.strip() for t in (current.caption, current.subtitle, current.text)
                    if t and t.strip() and len(t.strip()) <= PHOTO_TEXT), None)

    def make(title, items):
        return AltoSlide(kind="imagem", title=title, caption=caption, items=items, image_file=asset,
                         sources=list(current.sources), notes=current.notes)

    return [make(title, items[:3]), make(title, items[:2]),
            make(title, [Item(label=i.label) for i in items[:2]]), make(title, []),
            make(short_title(title, 32), [])]


def estilo_recusado(tema, diagnostics):
    """Mensagem quando o estilo não comporta o texto de um slide (A010), em vez do diagnóstico técnico. A mesma
    frase do celular (themeRefused em edit.ts). None se a recusa foi por outro motivo."""
    layout = next((d for d in diagnostics if d.code == "A010" and d.severity == "ERRO" and d.slide), None)
    if layout is None:
        return None
    return f"O estilo {tema} não comporta o texto do slide {layout.slide}. Escolha outro estilo ou encurte esse slide."


def foto_em_slide(source, numero, asset, facts=None, root=None):
    """Põe a foto num slide que não é de imagem: fica a primeira versão que o compilador aceita."""
    from .alto_compile import build_alto

    deck = parse_alto(source)
    if not 1 <= numero <= len(deck.slides):
        raise ValueError("Número de slide fora do deck.")
    last = None
    for slide in photo_candidates(deck.slides[numero - 1], asset):
        candidate = replace_slide(source, numero, slide)
        built = build_alto(candidate, facts, root)
        if built.success():
            return candidate
        last = built.all_diagnostics
    raise DSLException(last)


def inserir_foto(source, asset, titulo, depois=None):
    """Slide novo de imagem com a foto depois do slide `depois` (0 = no começo). Sem `depois`: antes da conclusão,
    ou no fim se o deck não termina em conclusão (como o botão "Novo slide com foto" do celular)."""
    deck = parse_alto(source)
    spans = slide_spans(source)
    titulo = (titulo or "").strip()
    if not titulo:
        raise ValueError("Escreva um título para o slide da foto.")
    if depois is None:
        depois = len(spans) - 1 if deck.slides[-1].kind == "conclusao" else len(spans)
    if not 0 <= depois <= len(spans):
        raise ValueError("Posição fora da apresentação.")
    return _inserir_slide(source, AltoSlide(kind="imagem", title=titulo, image_file=asset), depois)


def _inserir_slide(source, slide, depois):
    """Põe `slide` depois do slide `depois` (0 = no começo), sem tocar no resto do texto."""
    spans = slide_spans(source)
    if not 0 <= depois <= len(spans):
        raise ValueError("Posição fora da apresentação.")
    start = spans[0][0]
    indent = source[source.rfind("\n", 0, start) + 1:start]
    indent = indent if not indent.strip() else "  "
    newline = "\r\n" if "\r\n" in source else "\n"
    block = print_slide(slide, indent=indent).replace("\n", newline)
    if depois == 0:
        return source[:start] + block[len(indent):] + newline + indent + source[start:]
    end = spans[depois - 1][1]
    return source[:end] + newline + block + source[end:]


# ---- Documento na edição (plano da feira, etapa 2): o mesmo comportamento de editWithDocument (edit.ts) ----
NO_NUMBERS = "Não achei números comparáveis nesse documento."
DOCUMENT_KINDS = ("topicos", "numeros", "grafico", "comparacao", "etapas", "linha_do_tempo")
DOCUMENT_READS = 2  # leituras do documento com a IA (1 chamada cada); um slide usa poucos fatos


def documento_para_edicao(document_id):
    """Nome, texto original (TXT/MD/CSV; nos outros formatos, os trechos) e trechos de um documento enviado."""
    from .documents import document_path

    folder = document_path(document_id)
    record = json.loads((folder / "index.json").read_text("utf-8"))
    original = next(folder.glob("document.*"), None)
    if original is not None and original.suffix in {".txt", ".md", ".csv"}:
        raw = original.read_bytes().decode("utf-8-sig")
    else:
        raw = "\n\n".join((f"# {c['heading']}\n" if c.get("heading") else "") + c["text"] for c in record["chunks"])
    return record["name"], raw, record["chunks"]


def frases_com_numero(chunks, name, instrucao, limit=6):
    """Frases do documento que têm número, como fatos (sem IA): a citação é a própria frase. As que mais combinam
    com a instrução vêm primeiro; a saída fica na ordem do documento."""
    import re

    from .alto import number_tokens
    from .frases import split_sentences

    def words(text):
        return set(re.findall(r"[a-z0-9]{3,}", _plain(text)))

    wanted, seen, rows = words(instrucao), set(), []
    for chunk in chunks:
        for sentence in split_sentences(chunk["text"]):
            numbers = number_tokens(sentence)
            if not numbers or sentence in seen:
                continue
            seen.add(sentence)
            passage = chunk.get("passage") or 1
            score = len(wanted & words(f"{chunk.get('heading') or ''} {sentence}")) * 2 + min(len(numbers), 4)
            rows.append((score, len(rows), {
                "claim": sentence, "quote": sentence, "kind": "numero", "value": "", "author": "", "relevance": "alta",
                "source_id": f"S{passage}", "source_title": name, "url": f"documento:{name}#trecho-{passage}"}))
    best = sorted(rows, key=lambda r: (-r[0], r[1]))[:limit]
    return [r[2] for r in sorted(best, key=lambda r: r[1])]


def _next_fact_id(*maps):
    import re

    used = [int(m.group(1)) for facts in maps for k in facts if (m := re.fullmatch(r"F(\d+)", k))]
    return f"F{max(used, default=0) + 1}"


def usar_documento(source, numero, document_id, instrucao, facts, modelo=None, *, tipo=None, inserir=False,
                   leituras=DOCUMENT_READS):
    """Usa um documento para escrever o slide `numero` (ou um slide novo depois dele, com `inserir`). O tipo sai
    da instrução ou de `tipo`. Gráfico com tabela no documento é montado sem IA; o resto lê o documento e escreve
    o slide só com os fatos novos. `modelo` pode ser uma função que devolve o modelo: só é chamada se a IA for
    necessária. Devolve (novo .slda, fatos novos)."""
    from .alto import number_tokens
    from .tabelas import chart_from_table, pick_table, tables_from_text

    deck = parse_alto(source)
    if not 1 <= numero <= len(deck.slides):
        raise ValueError("Número de slide fora do deck.")
    ask = (instrucao or "").strip()
    if len(ask) > 300:
        raise ValueError("Escreva uma instrução de até 300 caracteres.")
    facts = facts or {}
    current = deck.slides[numero - 1]
    base = "topicos" if inserir else "ciclo" if current.cycle else current.kind
    # Capa, divisória e imagem não mostram o conteúdo de um documento: sem pedido de tipo, o documento vira tópicos.
    fallback = "topicos" if base in {"capa", "secao", "imagem", "citacao"} else base
    kind = tipo or allowed_kinds(ask, fallback)[0]
    name, raw, chunks = documento_para_edicao(document_id)

    def place(slide):
        return _inserir_slide(source, slide, numero) if inserir else replace_slide(source, numero, slide)

    if kind == "grafico":
        table = pick_table(tables_from_text(raw), ask)
        if table:
            fid = _next_fact_id(facts)
            data, fact = chart_from_table(table, name, fid)
            return place(json_to_slide("grafico", data)), {fid: fact}
    numeric = kind in {"grafico", "numeros"}
    found = frases_com_numero(chunks, name, ask) if kind == "grafico" else []
    if kind == "grafico" and len(found) < 2 and len({n for f in found for n in number_tokens(f["quote"])}) < 2:
        raise ValueError(NO_NUMBERS)
    model = modelo() if callable(modelo) else modelo
    if model is None:
        raise ValueError("Escolha um modelo para usar este documento.")
    if kind != "grafico":
        from .documents import dossier_from_documents

        dossier = dossier_from_documents([document_id], ask or f"Apresente os pontos principais do documento {name}",
                                         model, max_passages=leituras)
        found = [{k: v for k, v in f.items() if k != "id"} for f in dossier.fact_map().values()]
        if numeric:
            found = [f for f in found if number_tokens(f"{f['claim']} {f['quote']}")]
        if not found:
            raise ValueError(NO_NUMBERS if numeric else "Não achei no documento fatos para este pedido.")
    added = {}
    for fact in found[:6]:
        added[_next_fact_id(facts, added)] = fact
    schema = {"type": "object", "properties": {"slide": {"type": "object", "properties": {
        "tipo": {"type": "string", "enum": [kind]}, "conteudo": slide_schema(kind, list(added))},
        "required": ["tipo", "conteudo"]}}, "required": ["slide"]}
    at = numero if inserir else numero - 1
    neighbors = [print_slide(s) for s in (deck.slides[at - 1:at] + deck.slides[at + (0 if inserir else 1):][:1])]
    user = (f"Deck: {deck.title}\nEscreva o slide {at + 1}, do tipo {kind}, com o documento \"{name}\".\n"
            "Vizinhos (não repetir):\n" + "\n".join(neighbors)
            + (f"\nPedido do usuário para este slide: {ask}" if ask else "")
            + "\nUse somente os fatos abaixo; cada número do slide precisa estar num fato citado em fontes.\n"
            + "Regras do tipo: " + json.dumps({kind: KIND_RULES.get(kind, "")}, ensure_ascii=False)
            + "\nFatos: " + facts_block(list(added), added, all_facts=True))
    all_facts = {**facts, **added}
    for attempt in range(2):
        raw_answer = generate_text(model, CONTENT_SYSTEM, user, response_schema=schema, temperature=.2,
                                   seed=42 + attempt, context={"stage": "documento_slide", "slide": at + 1,
                                                               "attempt": attempt})
        try:
            data = json.loads(raw_answer)["slide"]
            slide = clean_visible(json_to_slide(data["tipo"], data["conteudo"]), all_facts)
            parsed = parse_alto('deck "edição" {\n' + print_slide(slide) + '\n}')
            ds = check_slide(parsed.slides[0], all_facts, deck.theme)
            repair = [d for d in ds if d.severity == "ERRO" or d.code in {"A007", "A012", "A018"}]
            if not repair:
                return place(slide), added
            if attempt == 1:
                # Número que não está no documento não entra em slide de números ou gráfico.
                if any(d.severity == "ERRO" or (numeric and d.code == "A007") for d in ds):
                    raise DSLException(ds)
                return place(slide), added
            feedback = diagnostics_feedback(repair)
        except (ValueError, KeyError, TypeError, DSLException) as exc:
            if attempt == 1:
                if kind == "grafico":
                    raise ValueError(NO_NUMBERS) from exc
                raise
            feedback = str(exc)
        user += f"\nResposta anterior:\n{raw_answer}\nRepare somente os problemas:\n{feedback}"
    raise ValueError("Slide não produzido.")


def export_edit(source, out, facts=None):
    """Save editable sources, PowerPoint and IR previews for a fresh revision."""
    from .alto_compile import build_alto
    from .compiler import compile_ir
    from .ir_preview import contact_sheet, render_deck

    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    built = build_alto(source, facts)
    if not built.success():
        raise DSLException(built.all_diagnostics)
    (out / "apresentacao.slda").write_bytes(source.encode("utf-8"))
    (out / "apresentacao.sld").write_text(built.dsl, "utf-8")
    ir = built.validation.ir
    (out / "ir.json").write_text(ir.model_dump_json(indent=2), "utf-8")
    compile_ir(ir, out / "apresentacao.pptx")
    contact_sheet(render_deck(ir, out / "pngs", .6), out / "contato.png")
    (out / "validacao.json").write_text(json.dumps(built.report(), ensure_ascii=False, indent=2), "utf-8")
    return built
