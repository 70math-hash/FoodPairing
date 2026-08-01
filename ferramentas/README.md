# conferir_pagina.py

Confere a transcrição do Foodpairing contra a página escaneada, célula a célula, sem
depender de olho humano. Ele mede o raio de cada bolinha impressa, classifica em 0, 1 e 2
pela área, descobre sozinho qual grade da base está olhando e aponta a divergência exata
quando existe.

```
python3 ferramentas/conferir_pagina.py "Kiwi 3_0001.pdf"
```

Saída na página 42, que é a que está neste repositório:

```
pagina 2480x3507, 1216 bolinhas medidas
  [bloco 1] grade 'melon' (p. 42): 154/154 celulas iguais
  [bloco 1] grade 'kecap manis' (p. 42): 154/154 celulas iguais
  [bloco 1] grade 'wasabi leaf' (p. 42): 154/154 celulas iguais
  [bloco 2] grade 'boiled chayote squash' (p. 42): 154/154 celulas iguais
  [bloco 2] grade 'yellow Chartreuse' (p. 42): 154/154 celulas iguais
  [bloco 2] grade 'dill seeds' (p. 42): 154/154 celulas iguais

total: 924/924 celulas iguais (100.0%)
nenhuma divergencia
```

## Como ele decide

O livro imprime três tamanhos de bolinha, e o tamanho é a informação inteira: pequena é
ausência do tipo de aroma, média é presença, grande é molécula compartilhada entre o
principal e o parceiro. O script reconstrói exatamente isso pela área do ponto, com os
cortes expressos em fração do espaçamento entre colunas, e não em pixel fixo, para valer
em qualquer resolução de scan.

Ele não recebe a lista de grades da página. Depois de ler os números, procura na base o
principal cuja grade mais se parece com a lida, o que faz o casamento errado aparecer
como nota baixa em vez de passar despercebido.

## O que ele precisa

- Pillow. Para PDF, também PyMuPDF.
- Scan de página inteira, em torno de 300 dpi. Recorte de tela em baixa resolução não
  serve: o `IMG_4293.jpeg` deste repositório, com 572x481, não fecha o retículo.
- O banco da skill. Por padrão procura em
  `~/.claude/skills/food-pairing/dados/pareamento.sqlite`; use `--banco` para outro lugar.

## Para que serve

A base tem 9.480 pares lidos de 947 grades impressas. Passar o olho em tudo de novo não é
viável, e a leitura por amostragem só encontra erro onde alguém decidiu olhar. Com este
script, cada página nova que for escaneada vira uma conferência de 924 células em
segundos, e o custo de auditar volta a caber no tempo de quem cozinha.

Sugestão de uso: escanear primeiro as páginas onde a base já denuncia anomalia, como a
204, em que a grade da camarinha traz o mesmo parceiro duas vezes com valores diferentes.
