# ConfIA DYNAMIC — Política de rubricas orientadas por objetivos (`objectives-v1`)

Referência: branch `codex/teacher-direct-dec10`, após `a514516`.

## Problema corrigido na preparação

O contrato `SuggestedRubric.v2` exige que a soma das pontuações máximas dos critérios seja `max_score`. Quando métodos alternativos são transformados em critérios aditivos diferentes, cada método completo pode deixar de alcançar a nota máxima, enquanto uma soma indevida das duas trajetórias pode chegar ao total. No caso observado, fatoração (6/10) e congruências (5/10) foram tratadas como critérios cumulativos e os dois agentes atribuíram pontos duplicados.

## Política de geração

A nova orientação de geração e revisão (`dynamic-dy2.v1:rubric:credit-v2:objectives-v1`) exige **critérios por obrigações matemáticas distintas**, que podem ser demonstradas por métodos equivalentes. O modelo não deve criar critérios aditivos separados apenas porque uma solução usa fatoração e outra usa congruências. O exemplo do produto de divisibilidade em três partes é didático, não regra específica do problema.

O contrato de pesos e o schema `SuggestedRubric.v2` permanecem inalterados. Não há reponderação automática de critérios, revisão de provas semânticas, execução de Lean ou invenção de teoremas. A aceitação da rubrica permanece ato do professor.

## Controle em novas rubricas geradas

A validação offline calcula os **limites de pontos das trajetórias declaradas nos metadados**. Se os critérios forem exclusivos para métodos diferentes e alguma trajetória não puder obter a pontuação máxima, a rubrica recebe `ALTERNATIVE_PATH_COVERAGE`, com pontuações e instrução de reparo. O veto na aprovação de novas rubricas **geradas por IA** impede que se aprove uma estrutura sabidamente inconsistente, ainda que os alertas tenham sido reconhecidos. A edição docente produz nova versão e pode remover a inconsistência sem modificar dados históricos. Rubricas criadas diretamente pelo professor continuam sob o contrato histórico.

A política não infere estratégia a partir do texto do aluno, não prova equivalência matemática e não oferece ainda `max_of_paths` em um novo schema persistente. Essa extensão requer contrato versionado próprio, aprovação de pesos por trajetória, revisão das invariantes de soma em auditoria/reconciliação e compatibilidade da interface.

## Falhas e rastreabilidade

`APIConnectionError` sem resposta do Reviewer é falha de transporte, não julgamento matemático. Não há tentativa automática, mudança de ledger ou autorização LIVE neste patch. A avaliação semântica em critérios compatíveis permanece subordinada ao Reviewer e à confirmação docente; a detecção estrutural não constitui certificação formal Lean.

## Testes offline

- `tests/test_dynamic_rubric_objectives.py`: geração/estudo, cálculo de limites, alerta, recusa de aprovação incompatível, reparo por edição docente e compatibilidade de rubrica manual.
- Regressão: `tests/test_dynamic_dy2.py`, `tests/test_dynamic_scoring_paths_guard.py`, `tests/test_dynamic_credit_dependencies.py`, `tests/test_operational_acceptance.py`, com rede desabilitada.
