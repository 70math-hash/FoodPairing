#!/usr/bin/env python3
"""Confere a transcricao do Foodpairing contra a pagina escaneada, celula a celula.

Mede o raio de cada bolinha impressa, classifica em 0, 1 e 2 pela area, e compara
com o que a base da skill guarda. Nao depende de saber de antemao quais grades
estao na pagina: ele decodifica os numeros e procura na base a grade que casa.

    python3 conferir_pagina.py pagina.png
    python3 conferir_pagina.py pagina.pdf --banco ~/.claude/skills/food-pairing/dados/pareamento.sqlite

Precisa de Pillow. Para PDF, precisa tambem de PyMuPDF.
"""
import argparse
import json
import math
import os
import sqlite3
import statistics
import sys
from collections import deque

COLS = ("frutado citrico floral verde herbal vegetal caramelado torrado nozes "
        "amadeirado picante queijo animal quimico").split()
N_COL = len(COLS)


def carregar(caminho):
    from PIL import Image
    if caminho.lower().endswith(".pdf"):
        import fitz
        doc = fitz.open(caminho)
        pag = doc[0]
        maior = max(pag.get_images(full=True), key=lambda im: im[0], default=None)
        if maior is None:
            sys.exit("o PDF nao traz imagem embutida")
        pix = fitz.Pixmap(doc, maior[0])
        if pix.n > 4:
            pix = fitz.Pixmap(fitz.csRGB, pix)
        tmp = caminho + ".png"
        pix.save(tmp)
        im = Image.open(tmp).convert("RGB")
    else:
        im = Image.open(caminho).convert("RGB")
    return im


def bolinhas(im, papel=205, area_min=8, area_max=4000):
    """Componentes conexos que parecem circulo: quase quadrados e bem preenchidos."""
    W, H = im.size
    px = im.load()
    mask = bytearray(W * H)
    for y in range(H):
        base = y * W
        for x in range(W):
            r, g, b = px[x, y]
            if not (r > papel and g > papel and b > papel):
                mask[base + x] = 1
    visto = bytearray(W * H)
    achadas = []
    for y in range(H):
        for x in range(W):
            i = y * W + x
            if not mask[i] or visto[i]:
                continue
            fila = deque([(x, y)])
            visto[i] = 1
            pts = []
            while fila:
                cx, cy = fila.popleft()
                pts.append((cx, cy))
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    nx, ny = cx + dx, cy + dy
                    if 0 <= nx < W and 0 <= ny < H:
                        j = ny * W + nx
                        if mask[j] and not visto[j]:
                            visto[j] = 1
                            fila.append((nx, ny))
            n = len(pts)
            if n < area_min or n > area_max:
                continue
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            w = max(xs) - min(xs) + 1
            h = max(ys) - min(ys) + 1
            if not (0.75 <= w / h <= 1.33) or n / (w * h) < 0.62:
                continue
            achadas.append({"x": sum(xs) / n, "y": sum(ys) / n, "r": math.sqrt(n / math.pi)})
    return achadas, W, H


def agrupar(vals, folga):
    vals = sorted(vals)
    grupos = [[vals[0]]]
    for v in vals[1:]:
        if v - grupos[-1][-1] <= folga:
            grupos[-1].append(v)
        else:
            grupos.append([v])
    return grupos


def reticulado(bs, W):
    """Acha as duas colunas de grades da pagina, cada uma com 14 colunas de aroma.

    Nao divide a pagina ao meio, porque a grade da esquerda invade a metade direita.
    Em vez disso agrupa todos os x, separa os aglomerados que o scan colou, e fica
    com as corridas de 14 centros igualmente espacados.
    """
    linhas = [g for g in agrupar([b["y"] for b in bs], 14) if len(g) >= 8]
    faixas = [(min(g) - 6, max(g) + 6) for g in linhas]
    grade = [b for b in bs if any(a <= b["y"] <= z for a, z in faixas)]
    if len(grade) < 50:
        return {}
    grupos = agrupar([b["x"] for b in grade], 15)
    n_tipico = statistics.median(len(g) for g in grupos if len(g) >= 5)
    grupos = [g for g in grupos if len(g) >= n_tipico * 0.45]
    cent = sorted(statistics.mean(g) for g in grupos)
    difs = sorted(cent[i + 1] - cent[i] for i in range(len(cent) - 1))
    passo = statistics.median(d for d in difs if d <= 2 * difs[len(difs) // 2])

    # o scan cola duas colunas vizinhas de vez em quando; largura denuncia
    abertos = []
    for g in grupos:
        c = statistics.mean(g)
        if max(g) - min(g) > passo * 0.9:
            abertos += [statistics.mean([v for v in g if v < c]),
                        statistics.mean([v for v in g if v >= c])]
        else:
            abertos.append(c)
    cent = sorted(abertos)

    corridas, atual = [], [cent[0]]
    for c in cent[1:]:
        if 0.78 * passo <= c - atual[-1] <= 1.28 * passo:
            atual.append(c)
        else:
            corridas.append(atual)
            atual = [c]
    corridas.append(atual)

    saida = {}
    for i, r in enumerate(c for c in corridas if len(c) == N_COL):
        saida[f"bloco {i + 1}"] = (r, passo)
    return saida


def blocos(sub, folga_linha, folga_bloco):
    """Junta as linhas de uma mesma grade. O vao entre a linha do principal e o
    primeiro parceiro e maior que o vao entre parceiros, e menor que o vao entre
    grades, entao uma folga so separa as grades sem decapitar nenhuma."""
    linhas = [g for g in agrupar([b["y"] for b in sub], folga_linha) if len(g) >= 8]
    cent = [statistics.mean(g) for g in linhas]
    out, atual = [], [cent[0]]
    for c in cent[1:]:
        if c - atual[-1] <= folga_bloco:
            atual.append(c)
        else:
            out.append(atual)
            atual = [c]
    out.append(atual)
    return [b for b in out if len(b) >= 6]


def classe(r, passo):
    """Tres estados do livro. Os cortes sao fracao do espacamento, nao pixel fixo,
    entao valem em qualquer resolucao de scan."""
    if r < 0.11 * passo:
        return 0
    if r < 0.27 * passo:
        return 1
    return 2


def ler_grade(sub, ys, colunas, passo):
    grade = []
    for cy in ys:
        linha = []
        for cx in colunas:
            cand = [b for b in sub
                    if abs(b["y"] - cy) <= passo * 0.36 and abs(b["x"] - cx) <= passo * 0.36]
            linha.append(classe(max(c["r"] for c in cand), passo) if cand else 0)
        grade.append(linha)
    return grade


def casar(db, grade):
    """Acha o principal cuja grade na base mais se parece com a lida do papel."""
    topo = grade[0]
    melhor, nota_melhor = None, -1
    for r in db.execute("SELECT * FROM perfis"):
        base_topo = [r[c] for c in COLS]
        n = sum(a == b for a, b in zip(topo, base_topo))
        if n < N_COL - 3:
            continue
        pares = db.execute("SELECT * FROM pares WHERE principal = ? ORDER BY rowid",
                           (r["ingrediente"],)).fetchall()
        if len(pares) != len(grade) - 1:
            continue
        n += sum(p[c] == v for p, lin in zip(pares, grade[1:]) for c, v in zip(COLS, lin))
        if n > nota_melhor:
            melhor, nota_melhor = (r["ingrediente"], r, pares), n
    return melhor, nota_melhor


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pagina")
    ap.add_argument("--banco", default=os.path.expanduser(
        "~/.claude/skills/food-pairing/dados/pareamento.sqlite"))
    ap.add_argument("--json", help="grava as medidas cruas aqui")
    args = ap.parse_args()

    im = carregar(args.pagina)
    bs, W, H = bolinhas(im)
    print(f"pagina {W}x{H}, {len(bs)} bolinhas medidas")
    if args.json:
        json.dump(bs, open(args.json, "w"))

    ret = reticulado(bs, W)
    if not ret:
        sys.exit("nao achei o reticulado de colunas; a pagina tem grade?")

    db = sqlite3.connect(args.banco)
    db.row_factory = sqlite3.Row

    total = iguais = 0
    problemas = []
    for metade, (colunas, passo) in ret.items():
        sub = [b for b in bs if colunas[0] - passo <= b["x"] <= colunas[-1] + passo]
        for ys in blocos(sub, passo * 0.30, passo * 2.2):
            janela = [b for b in sub if ys[0] - passo <= b["y"] <= ys[-1] + passo]
            grade = ler_grade(janela, ys, colunas, passo)
            achou, nota = casar(db, grade)
            if not achou:
                print(f"  [{metade}] bloco de {len(ys)} linhas: nenhuma grade da base casou")
                continue
            nome, perfil, pares = achou
            celulas = len(ys) * N_COL
            print(f"  [{metade}] grade '{nome}' (p. {perfil['pagina']}): "
                  f"{nota}/{celulas} celulas iguais")
            total += celulas
            iguais += nota
            esperado = [perfil] + list(pares)
            for lin, exp in zip(grade, esperado):
                rotulo = exp["secundario"] if "secundario" in exp.keys() else exp["ingrediente"]
                for j, v in enumerate(lin):
                    if exp[COLS[j]] != v:
                        problemas.append((nome, rotulo, COLS[j], exp[COLS[j]], v))

    print()
    if not total:
        sys.exit("nenhuma grade lida")
    print(f"total: {iguais}/{total} celulas iguais ({100 * iguais / total:.1f}%)")
    if problemas:
        print(f"{len(problemas)} divergencia(s) entre base e papel:")
        for g, l, c, b, p in problemas:
            print(f"   grade {g} | linha {l} | coluna {c} | base={b} papel={p}")
        sys.exit(1)
    print("nenhuma divergencia")


if __name__ == "__main__":
    main()
