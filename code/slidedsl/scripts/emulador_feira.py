"""Mede no emulador a geração no modo feira e uma edição "Refazer com IA" de 1 slide (plano da feira, velocidade).

Liga o modo feira na tela Modelo, digita o pedido, gera, exporta os dados do teste e refaz um slide com a instrução
dada. Para não disputar CPU com o modelo, a espera olha só a pasta de arquivos do app (um `ls` a cada 5 s; o
`.pptx` novo marca o fim) em vez de ler a tela. Tempo da edição: do toque em "Refazer este slide" ao `.pptx` novo.

Pré-requisitos: os de emulador_teste.py (emulador ligado, APK instalado, modelo em files/models, adb root).
Uso: .venv\\Scripts\\python scripts\\emulador_feira.py --out outputs/feira/velocidade_emulador/rapido
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from emulador_teste import FILES, PKG, adb, center, dump, find, say, tap_text  # noqa: E402


def files() -> set[str]:
    return set(adb("shell", "ls", FILES, check=False).split())


def wait_new(before: set[str], suffix: str, timeout_s: float, every=5.0) -> tuple[str, float]:
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        new = [f for f in files() - before if f.endswith(suffix)]
        if new:
            return new[0], time.time() - t0
        time.sleep(every)
    sys.exit(f"tempo esgotado esperando {suffix}")


def type_text(text: str) -> None:
    adb("shell", "input", "text", text.replace(" ", "%s"))
    time.sleep(1)
    if "mInputShown=true" in adb("shell", "dumpsys", "input_method", check=False):
        adb("shell", "input", "keyevent", "4")
    time.sleep(1.5)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--pedido", default="Horta na escola para alunos do sexto ano")
    ap.add_argument("--instrucao", default="deixe mais curto")
    ap.add_argument("--slide", type=int, default=2, help="slide a refazer (1 = capa)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--timeout-min", type=int, default=60)
    ap.add_argument("--edicoes", type=int, default=1, help="quantas vezes refazer o slide")
    ap.add_argument("--so-editar", action="store_true", help="resultado já na tela: só refaz o slide")
    args = ap.parse_args(argv)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    adb("root", check=False)
    time.sleep(2)
    resumo: dict = {"pedido": args.pedido, "instrucao": args.instrucao, "slide": args.slide}
    if not args.so_editar:
        adb("shell", "am", "force-stop", PKG, check=False)
        adb("shell", "monkey", "-p", PKG, "-c", "android.intent.category.LAUNCHER", "1")
        time.sleep(10)
        if not tap_text(r"^Modelo$"):
            sys.exit("botão Modelo não encontrado")
        switch = None
        for _ in range(6):
            switch = find(dump(), r"^Modo feira$", "content-desc")
            if switch is not None:
                break
            adb("shell", "input", "swipe", "540", "1600", "540", "900", "300")
            time.sleep(1)
        if switch is None:
            sys.exit("chave Modo feira não encontrada")
        if switch.get("checked") != "true":
            adb("shell", "input", "tap", *map(str, center(switch)))
            time.sleep(2)
        adb("shell", "input", "swipe", "540", "700", "540", "1900", "300")
        adb("shell", "input", "swipe", "540", "700", "540", "1900", "300")
        tap_text(r"^Pedido$")
        root = dump()
        linha = find(root, r"^Selecionado:")
        resumo["selecionado"] = linha.get("text") if linha is not None else None
        say(str(resumo["selecionado"]))
        if "modo feira" not in (resumo["selecionado"] or ""):
            sys.exit("modo feira não ficou ligado")
        field = find(root, r"EditText", "class")
        adb("shell", "input", "tap", *map(str, center(field)))
        type_text(args.pedido)
        time.sleep(20)  # pré-carga do modelo termina antes do toque em Gerar
        before = files()
        if not tap_text(r"^Gerar apresentação$", attr="content-desc"):
            sys.exit("botão Gerar apresentação não encontrado")
        say("gerando")
        nome, segundos = wait_new(before, ".pptx", args.timeout_min * 60)
        resumo["geracao_s_ate_pptx"] = round(segundos, 1)
        say(f"geração: {segundos:.0f} s ({nome})")
        time.sleep(4)
        adb("pull", f"{FILES}/{nome}", str(out / "gerada.pptx"))
        before = files()
        if not tap_text(r"Exportar dados do teste", scrolls=25):
            sys.exit("botão Exportar dados do teste não encontrado")
        time.sleep(4)
        adb("shell", "input", "keyevent", "4")
        time.sleep(2)
        for f in files() - before:
            if f.endswith(".json"):
                adb("pull", f"{FILES}/{f}", str(out / "dados_geracao.json"))
        for _ in range(30):
            adb("shell", "input", "swipe", "540", "600", "540", "1900", "150")
        time.sleep(1)
    resumo["edicoes"] = []
    for k in range(args.edicoes):
        # O botão "Refazer com IA" do slide N é o N-ésimo da lista; rola até o cartão do slide aparecer.
        alvo = None
        for _ in range(40):
            root = dump()
            for n in root.iter("node"):
                if (n.get("content-desc") or "") == f"Falar uma edição para o slide {args.slide}":
                    alvo = n
            botoes = [n for n in root.iter("node") if (n.get("text") or n.get("content-desc") or "") == "Refazer com IA"]
            if alvo is not None and botoes:
                ya = center(alvo)[1]
                acima = [b for b in botoes if center(b)[1] <= ya + 5]
                if acima:
                    adb("shell", "input", "tap", *map(str, center(max(acima, key=lambda b: center(b)[1]))))
                    time.sleep(1.5)
                    break
                alvo = None
            adb("shell", "input", "swipe", "540", "1500", "540", "1000", "300")
            time.sleep(0.8)
        else:
            sys.exit(f"cartão do slide {args.slide} não encontrado")
        campo = None
        for _ in range(6):
            campo = find(dump(), rf"^Instrução para refazer o slide {args.slide}$", "content-desc")
            if campo is not None:
                break
            adb("shell", "input", "swipe", "540", "1500", "540", "1100", "300")
            time.sleep(0.8)
        if campo is None:
            sys.exit("campo da instrução não encontrado")
        adb("shell", "input", "tap", *map(str, center(campo)))
        type_text(args.instrucao)
        before = files()
        if not tap_text(r"^Refazer este slide$", scrolls=3):
            sys.exit("botão Refazer este slide não encontrado")
        nome, segundos = wait_new(before, ".pptx", 30 * 60, every=1.0)
        say(f"edição {k + 1}: {segundos:.1f} s ({nome})")
        resumo["edicoes"].append(round(segundos, 1))
        time.sleep(3)
        adb("pull", f"{FILES}/{nome}", str(out / f"editada_{k + 1}.pptx"))
    if resumo["edicoes"]:
        # Os dados exportados depois das edições trazem as chamadas de cada uma (campo `edits`, app 0.8.1).
        before = files()
        if tap_text(r"Exportar dados do teste", scrolls=25):
            time.sleep(4)
            adb("shell", "input", "keyevent", "4")
            time.sleep(2)
            for f in files() - before:
                if f.endswith(".json"):
                    adb("pull", f"{FILES}/{f}", str(out / "dados_com_edicoes.json"))
    (out / "resumo.json").write_text(json.dumps(resumo, ensure_ascii=False, indent=1), encoding="utf-8")
    say(json.dumps(resumo, ensure_ascii=False))


if __name__ == "__main__":
    main()
