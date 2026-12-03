# Auditoria técnica — Semantic B e notas indeterminadas (02/12/2026)

## Observação recebida do ensaio LIVE

Texto aceito, em linhas identificadas: [a] 137, [b] 20, [c] 10, [d] 34.
A interface mostrou 1–3 pontos no item (a) e critérios de (b)–(d)
rotulados "Erro técnico — revisão necessária", enquanto pareceres semânticos
apresentavam fundamentação explícita da ausência de desenvolvimento
matemático. Isso demonstra uma divergência entre o parecer exibido e seu
estado de verificação; o error_type preciso de cada auditoria histórica
deve ser conferido no JSON preservado.

## Defeito localizado

O validador de proveniência do Semantic B recebia o texto integral,
incluindo cabeçalhos como "[b] 20". O contexto autorizado para (b),
contudo, continha apenas "20". O contrato quotes_in_context exigia a
presença literal da citação dentro dessa versão sem cabeçalho. A
citação global era válida, mas a comparação local falhava, convertendo
o parecer para review com error_type QuoteOutsideAuthorizedItem e
status technical_error. Algumas respostas incluíam ainda trechos
auxiliares de outros itens, que exigem autorização de escopo.

## Alteração de integração

- O contexto autorizado passa a admitir apenas janelas literais que
  liguem explicitamente a marca de item àquele trecho original.
  Portanto, "[b] 20" é reconhecido como citação de (b), sem aceitar
  "[a] 137" por engano em uma obrigação de (b).
- Em um parecer not_met com ao menos uma citação local autorizada, as
  citações auxiliares fora do escopo são excluídas do conjunto aceito e
  seus digests são registrados. A resposta original, a justificação e
  seu hash permanecem na trilha de proveniência.
- Em um parecer met, qualquer citação fora de escopo continua
  impedindo a promoção a crédito. O mesmo ocorre quando um parecer
  negativo cita exclusivamente fontes não autorizadas.
- A PautaEngine continua sendo o único consolidador. A resposta
  semântica não atribui pontos; ela determina met/not_met/review.
  A correspondência com o cálculo da nota é reconstruída a partir
  das obrigações, bandas e pesos fixos da pauta.
- Falhas reais de API, resposta incompleta, review autêntico ou
  indisponibilidade de evidência continuam indeterminadas, sem
  conversão genérica para zero.
- Nessas exceções, a decisão humana exige nota e justificativa.
  O servidor valida a obrigatoriedade da justificativa e preserva
  a distinção entre sugestão automática e pontuação docente.

## Expectativa matemática — P1 do TME² 2026

O item (a) pode receber 1/3 se o único passo reconhecido for a
identificação de 137, mas não a subtração 731 − 137 = 594.
As respostas isoladas 20 para (b), 10 para (c) e 34 para (d),
sem desenvolvimento escrito, não atendem aos critérios descritos
nas pautas. No cenário de teste com respostas semânticas
not_met fundamentadas, a soma da pauta é 1/20.

Isso NÃO é um resultado confirmado de nova chamada LIVE. É a
expectativa de um teste sintético de integração. Testes independentes
e a execução real ainda precisam confirmar essa pontuação.

## Testes e rastreabilidade

- tests/test_semantic_b_quote_scope.py: vinculação literal de item,
  limites de escopo, preservação de refutações locais, rejeição de
  créditos fora de escopo, abstenção por falha técnica.
- tests/test_specialized_p1_semantic_regression.py: casos matemáticos
  anteriores do item (a), incluindo 0, 2 e 3 pontos.
- tests/test_tme_accepted_integration.py: exigência de justificativa
  para nota docente quando a pontuação automática for indeterminada.
- tests/js/test_specialized_item_decision.cjs: não transformar limite
  inferior do problema em nota automática e permitir decisão humana.
- scripts/diagnose_specialized_live.py: leitura local da auditoria
  persistida, sem nova chamada paga e sem texto do estudante.

Auditorias históricas não são modificadas. Uma nova execução deve
usar a mesma transcrição aceita e uma nova identidade de auditoria,
com o código corrigido e provedor habilitado. Registrar o novo
resultado e comparar com a versão anterior sem apagá-la.
