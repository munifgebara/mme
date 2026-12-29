# Piloto de animação limitada

[English](pilot.md) · **Português do Brasil** · [Início](../README.pt-BR.md)

O teste da [issue #7](https://github.com/munifgebara/mme/issues/7) abrangeu um capítulo de 18min48s. A [amostra pública](amostra.mp4) vai de aproximadamente 00:08 a 00:23. A cena de abertura foi criada em C# antes da implementação do motor Python.

## Processo e medições

- As sete ilustrações e a narração sincronizada já estavam prontas. A preparação do roteiro e dos primeiros planos levou aproximadamente dez minutos na sessão de desenvolvimento, incluindo programação do motor. Essa estimativa não inclui a produção prévia nem as revisões posteriores.
- A primeira renderização completa levou 37,8 s com quatro tarefas paralelas e libx264. Ela reutilizou a abertura já renderizada. Não houve gasto adicional com APIs de vídeo ou voz.
- A edição final tem 163 planos, 13.536 quadros a 12 fps, resolução de 1280 × 720, áudio AAC, 366 legendas opcionais e dez marcadores.
- A direção manual definiu os cortes, enquadramentos, recortes dos painéis, pontos dos rostos e exceções de fala. As três posições de boca são repouso, intermediária e aberta. Os olhos alternam entre o desenho original e a piscada.
- A revisão por amostragem incluiu fala fora de quadro, diálogo em cena, detalhe do sensor, painéis simultâneos, mudança de ambiente e encerramento. Balões extensos foram divididos pelos tempos das palavras para evitar cobrir rostos. O MP4 foi decodificado por inteiro sem erros.

## Reutilização

O programa de direção do piloto mediu a energia do áudio em janelas por quadro. A função `mme.poses.mouth_pose` generaliza esse controle. Para cada personagem visível, informe o nome, o locutor ativo e as amostras mono PCM16 do quadro. O retorno `None` mantém a pose de repouso. Para os demais valores, passe a pose a `draw_pose` com as coordenadas da boca daquele personagem. O parâmetro `override` aceita `closed`, `mid` ou `open`. Use `thought=True` para pensamentos.

O teste `SpeechTest.test_dialogue` alterna dois locutores, inclui uma voz fora de quadro, pausa, pensamento e ajustes manuais. A escolha de poses é por energia, sem reconhecimento de fonemas.
