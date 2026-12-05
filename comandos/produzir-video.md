---
description: Produz um vídeo de ponta a ponta (roteiro, mídia, som, composição, render e autoverificação)
argument-hint: <tema ou roteiro> [reels|horizontal|ambos] [duração em s]
allowed-tools: Bash, Read, Grep, Glob, Write, Edit
---

Produza o vídeo pedido seguindo a skill `producao-de-video`, na ordem das etapas e sem pular o portão de cada uma.

Pedido: $ARGUMENTS

1. Se faltar tema, formato ou duração, assuma, declare em uma linha e siga. No máximo uma pergunta, só se mudar o vídeo inteiro.
2. Roteiro com `roteiro-motion-design` e valide. A direção visual vem do `marca.json` do projeto (paleta, fontes, logo) e do guia de quadro de vídeo, se existir.
3. Mídia e som com `acervo-de-midia` (local → gerado → banco público; download só com aprovação do usuário; modelo ou serviço pago idem).
4. Monte com `hyperframes`, renderize e rode `verificar_video.py` com `--folha`. **Olhe cada quadro da folha**, corrija e renderize de novo (até 3 voltas).
5. Entregue: caminho dos MP4, o que foi medido, o que **não** foi ouvido, pendências e o que precisa de revisão humana. Nada de "pronto" sem a folha olhada.
