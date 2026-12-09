"""Versões por slide (feira, etapa 6): cada slide editado guarda as versões anteriores, para o carrossel do editor.

A lista fica em `result["versoes_slides"]`, alinhada com os slides: `None` (slide nunca editado) ou
`{"items": [{"alto": <texto do slide na SlideDSL Alto>, "ir": <slide da IR, para a prévia>}], "current": <índice>}`.
Como ela vive dentro de `result`, o Desfazer/Refazer da apresentação inteira (alto_jobs.py) leva as versões junto:
trocar a versão de um slide é mais um estado do histórico. Mesma regra de mobile/app/src/pipeline/slideVersions.ts.
"""

from copy import deepcopy

from .alto_edit import slide_spans

SLIDE_VERSION_LIMIT = 10


def slide_texts(source):
    return [source[a:b] for a, b in slide_spans(source)]


def _first_difference(a, b):
    return next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))


def track(previous, old_source, old_ir, new_source, new_ir, limit=SLIDE_VERSION_LIMIT):
    """Versões depois de uma edição: slide alterado ganha uma versão no fim da lista (a anterior não some);
    mover, excluir e inserir slides só realinham a lista; slide novo começa sem versões."""
    old, new = slide_texts(old_source), slide_texts(new_source)
    versions = list(previous or [])[:len(old)]
    versions += [None] * (len(old) - len(versions))
    if len(new) == len(old) - 1:
        gone = _first_difference(old, new)
        return versions[:gone] + versions[gone + 1:]
    if len(new) == len(old) + 1:
        at = _first_difference(old, new)
        return versions[:at] + [None] + versions[at:]
    if len(new) != len(old):
        return [None] * len(new)
    if new == old:
        return versions
    if sorted(new) == sorted(old):  # só a ordem mudou: cada slide leva as suas versões
        pool = {}
        for i, text in enumerate(old):
            pool.setdefault(text, []).append(i)
        return [versions[pool[text].pop(0)] for text in new]
    out = []
    for i, text in enumerate(new):
        if text == old[i]:
            out.append(versions[i])
            continue
        base = versions[i] or {"items": [{"alto": old[i], "ir": old_ir[i]}], "current": 0}
        items = [*base["items"], {"alto": text, "ir": new_ir[i]}]
        # No limite, a primeira versão (a original do slide) fica sempre: sai a segunda mais antiga.
        while len(items) > max(2, limit):
            del items[1]
        out.append({"items": items, "current": len(items) - 1})
    return out


def chosen_source(versions, source, number, version):
    """Texto da apresentação com o slide `number` trocado pela versão `version` (as duas contam de 1)."""
    spans = slide_spans(source)
    if not 1 <= number <= len(spans):
        raise ValueError("Número de slide fora do deck.")
    entry = (versions or [None] * len(spans))[number - 1] if number <= len(versions or []) else None
    if not entry or not 1 <= version <= len(entry["items"]):
        raise ValueError("Este slide não tem essa versão.")
    if entry["current"] == version - 1:
        raise ValueError("Essa já é a versão em uso.")
    start, end = spans[number - 1]
    return source[:start] + entry["items"][version - 1]["alto"] + source[end:]


def choose(versions, number, version, new_ir):
    """Marca a versão escolhida como a atual; as outras continuam na lista. A prévia dela é atualizada."""
    out = deepcopy(versions)
    entry = out[number - 1]
    entry["current"] = version - 1
    entry["items"][version - 1]["ir"] = new_ir[number - 1]
    return out
