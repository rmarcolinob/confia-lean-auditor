# ConfIA — bloqueio auditável de trajetórias alternativas sobrepostas

Escopo: **somente DYNAMIC**; não altera a rubrica aprovada, os dados históricos,
a interface ou o SPECIALIZED. Este patch não faz chamadas de IA.

## Evidência do incidente

A rubrica de teste prevê uma trajetória por fatoração (critérios 1, 2 e 4:
**6/10**) e uma alternativa por congruências (critérios 3 e 4: **5/10**),
mas sua soma aditiva é 10/10. A revisão da geração marcou sobreposição
(`overlap_detected`) e alternativa injustificada (`unjustified_single_strategy`).
O Grader e o Reviewer atribuiram crédito ao critério modular com base em uma
solução que justificava divisibilidades via fatoração. A equivalência entre
congruência e divisibilidade não autoriza **somar** duas trajetórias substitutas.

## Comportamento do patch

- A análise de metadados usa exclusivamente os rótulos de estratégia já
  persistidos na evidência dos critérios **e** os alertas já registrados pela
  revisão da rubrica. Não tenta inferir a estratégia pelo texto do estudante.
- Quando detecta trajetórias alternativas com sobreposição não resolvida,
  o DYNAMIC **não chama o LLM para atribuir crédito** na nova análise;
  preserva o resultado como **indeterminado**, explica a razão e impede novas
  solicitações de revisão independente para a rubrica defeituosa.
- Uma reconciliação **nova** de uma análise histórica com a mesma rubrica não
  poderá transformar créditos de trajetórias substitutas em nota automática.
  Falhas técnicas continuam técnicas e evidências são preservadas.
- Rubricas sem a combinação explícita de rótulos conflitantes e alertas de
  revisão seguem o fluxo anterior. Isso não certifica a ausência de outras
  ambiguidades nesses casos.
- O patch não altera créditos históricos e não implementa ainda um novo
  contrato persistente de rubricas `max_of_paths`; isso exigirá novo schema,
  proposta de pesos equivalentes e aprovação docente.

## Como construir uma rubrica justa sem esperar novo schema

Para `6 | (n³-n)`, usar três **objetivos matemáticos independentes de método**:
(1) justificar divisibilidade por 2 (4 pontos), (2) justificar divisibilidade
por 3 (4 pontos), (3) concluir por 6 com a coprimalidade (2 pontos). Aceitar
fatoração, congruências ou outros argumentos matematicamente válidos, sem
creditar a mesma justificativa em dois critérios substitutos.

## Separação de falhas

Um `APIConnectionError` no Reviewer (sem resposta recebida) não é refutação
matemática. O sistema deve manter a abstenção e o registro do erro.
Uma nova tentativa paga requer controle e autorização operacional; **não** é
feita por este patch.

## Testes

`tests/test_dynamic_scoring_paths_guard.py` verifica os pesos das trajetórias,
a preservação de decisões e notas zero, o controle de divergências e o
isolamento dos caminhos sem conflito. A suíte existente de correção integrada
deve ser executada como regressão no Mac, sem credenciais nem rede externa.
