# Preparação DYNAMIC — diagnóstico e correção offline da chamada 116

Checkout `confia-teacher-direct-dec10`, branch `codex/teacher-direct-dec10`.
Nenhuma chamada externa, retomada LIVE, aprovação real, alteração de ledger, commit ou push nesta intervenção.

## Evidência real e reprodução

- Problema: `dyn_0aa885b4a09f407e8ee6cd74ebb42198`.
- Preparação: `dprep_23987f218d39405db899d9e57f07b1d5`, versão 2.
- Resposta: `resp_028e66956162bc91016b120cd7c35c87d2ba9fbfb24113dba7`.
- Artefato local: `artifacts/teacher-direct-live-dec10/dynamic/dyn_0aa885b4a09f407e8ee6cd74ebb42198/revision_000009.json`.
- SHA256 do arquivo: `d637337b00e79b337ddd6f86676b40e5255d24fccc2f8d2188f3111caef80b9b`.
- Proveniência original: `dynamic-dy2.v1:prepare`, `PreparationProposal.v1`, `gpt-4.1-2025-04-14`.
- Hash do conteúdo Python DYNAMIC registrado: `ef6d39639a683dbef9c5625811983dca76989478f568d53afe839be27cf90ba1`. Conferiu exatamente com o código local **antes** da edição.
- `output_sha256`: `fd3f1df9c8b4d5b48f458b28c5246396763fb395a77af57aa4de627f2202c33d` (hash canônico da string de saída, não SHA256 do envelope de resposta HTTP).

O envelope JSON completo foi lido. A proposta foi comparada com `provenance.raw_output` após validação Pydantic: são iguais. Os hashes canônicos de `raw_output`, do enunciado versionado e do payload original de preparação também foram conferidos contra a proveniência. A análise foi reexecutada localmente sobre a proposta original, sem regeneração nem reparo de checks. Os campos opcionais com defaults foram normalizados via `PreparationAnalysis` na comparação; sua ausência na serialização histórica não representa diferença matemática. Na nova versão, a análise original continua idêntica após descontar apenas `verifier_version` v1 → v2.

| Claim | Texto exato | Dependências | CheckSpec completo | Resultado original |
|---|---|---|---|---|
| `c1` | Aplicando a propriedade distributiva: 3(x-2)=3x-6 | `[]` | `{"kind": "EQUALITY", "left": "3(x-2)", "right": "3x-6", "variable": "", "values": []}` | `VERIFIED_WITHIN_SCOPE` |
| `c2` | A equação torna-se: 3x-6=15 | `["c1"]` | `{"kind": "EQUALITY", "left": "3x-6", "right": "15", "variable": "", "values": []}` | `CONTRADICTED` |
| `c3` | Somando 6 aos dois lados: 3x-6+6=15+6 | `["c2"]` | `{"kind": "EQUALITY", "left": "3x", "right": "21", "variable": "", "values": []}` | `CONTRADICTED` |
| `c4` | Dividindo ambos os lados por 3: 3x/3=21/3 | `["c3"]` | `{"kind": "EQUALITY", "left": "x", "right": "7", "variable": "", "values": []}` | `CONTRADICTED` |
| `c5` | Verificando a solução por substituição: 3(7-2)=15 ⇒ 3×5=15 ⇒ 15=15. | `["c4"]` | `{"kind": "EQUALITY", "left": "3*(7-2)", "right": "15", "variable": "", "values": []}` | `VERIFIED_WITHIN_SCOPE` |
| `d1` | Teste direto: Se x=7, então 3(7-2)=3×5=15. | `[]` | `{"kind": "EQUALITY", "left": "3*(7-2)", "right": "15", "variable": "", "values": []}` | `VERIFIED_WITHIN_SCOPE` |

Escopo de todos os checks: “Apenas expressão declarada, polinômio univariado racional; não certifica interpretação, hipóteses ou solução inteira.” Verificador histórico: `dynamic-exact-polynomial.v1`. Nenhuma execução formal Lean (`FORMAL_NOT_ATTEMPTED`).

Avisos históricos que exigiram revisão:

1. `CONTRADICTED_CLAIM`: solução `main_isolamento`.
2. `FINAL_RESULT_UNVERIFIED`: `main_isolamento`, cujo resultado `ROOT_SET` aponta para `c4` e `c5`; nenhum é check `ROOT_SET`.
3. `FINAL_RESULT_UNVERIFIED`: `alternativa_multiplicacao_inicial`, cujo resultado aponta somente para a substituição `d1`.
4. `SCOPE_LIMIT` é informativo, não é por si só exigência de revisão.

## Causa confirmada

O prompt efetivamente usado já dizia “EQUALITY compares left/right expressions as identities”, “Do not encode a conditional equation as a polynomial identity” e exigia suporte ROOT_SET para a conclusão. A resposta não respeitou essas instruções semânticas, embora tenha satisfeito a estrutura do schema.

`c2`, `c3` e `c4` não são identidades em x. As operações descritas podem ser corretas sob a equação precedente, mas o contrato não passa tais hipóteses ao verificador. Portanto, `CONTRADICTED` está correto para **os checks emitidos**, sem significar que somar 6 ou dividir por 3 seja matematicamente errado. Nenhum resultado negativo foi convertido genericamente em `UNVERIFIED`.

A substituição em `c5`/`d1` confirma um candidato, não completude ou unicidade. A resposta real não contém nenhum check `ROOT_SET`.

Lacuna adicional confirmada na implementação anterior: `analyze(proposal)` só recebia conteúdo produzido pelo modelo. Antes, um ROOT_SET exato com valores coincidentes podia marcar `final_result_verified=True` sem comprovar a correspondência da equação/domínio ao enunciado. Comparar o check com `normalized_problem`, `data` ou texto do claim continuaria confiando na mesma fonte não validada.

## Correção limitada

- `preparation_models.py`: descrições de `CheckSpec` e `supporting_claim_ids`; campos, tipos, enums e obrigatoriedade preservados. Dados históricos continuam válidos.
- `provider.py`: exemplos positivos/negativos de identidade, substituição, raízes completas e passos condicionais; exemplos usam outra equação. Prompt de preparação `dynamic-preparation.v2:{prepare|study_prepare}` e schema descritivo `PreparationProposal.v2`. O nome de transporte permanece `PreparationProposal`. Prompts de rubrica, revisão e feedback não foram alterados.
- `verification.py`: versão `dynamic-exact-polynomial.v2`; algoritmos `polynomial`, `root_set`, `check_claim` e a classificação exata das identidades permanecem intactos. A análise reutiliza `grader.problem_equation`, sem modificar essa função: ela reconhece somente uma gramática fechada de equações reais de grau 1/2, rejeitando condições adicionais. Compara variável e polinômio completo do check com a fonte original fornecida pelo serviço, não apenas as raízes. A análise adiciona `UNVERIFIED_CLAIM` para passos não verificados e `FINAL_RESULT_SOURCE_UNVERIFIED` quando há suporte exato mas não há vínculo independente ao enunciado. Nesse caso, a conclusão permanece não verificada, com revisão necessária.
- `preparation.py` e `study_service.py`: passam à análise o texto original versionado, em vez de usar texto reinterpretado pelo modelo. A assinatura ganhou apenas o argumento opcional `source_statement`; contratos persistidos não ganharam campos. Nenhuma leitura recalcula análises históricas.

Consequência conservadora explícita: quando a fonte não cabe no reconhecedor já existente, a vinculação permanece pendente. Isso inclui o enunciado real da chamada 116, que também exige justificativas e substituição. Não foi criado um parser geral de enunciados, verificador de implicações ou campo que o modelo pudesse usar para se autocertificar. Uma formulação simples reconhecida pelo contrato fechado pode receber `CHECKED_WITHIN_SCOPE` se os demais checks forem conclusivos; esse estado não certifica a solução discursiva global. Equações apenas proporcionais, embora equivalentes, ficam em revisão se seus polinômios não forem idênticos neste vínculo conservador. Resultados do tipo EXPRESSION não ganham vínculo à fonte por esse reconhecedor de equações.

O fluxo de reconhecimento explícito de avisos pelo professor continua existente; este trabalho não aprovou nenhuma rubrica real. A política legada mantém suas exigências de prontidão, e o caminho semântico continua usando a mesma política existente.

## Fixtures e resultados

- `tests/fixtures/dynamic_preparation_call116.json`: extração fiel da proposta real, análise histórica e metadados mínimos de proveniência; sem usuário, senha, chave, cookie ou dados de aluno.
- `tests/fixtures/dynamic_preparation_manual_control.json`: controle **construído manualmente**, não saída do modelo. Mantém os passos problemáticos `c2`–`c4` como `NONE`, verifica identidade/substituição e acrescenta um check independente `ROOT_SET(left="3*(x-2)", right="15", variable="x", values=["7"])`, referenciado pela conclusão.

| Proposta | Checks | Resultado da análise |
|---|---|---|
| Original real | c1/c5/d1 verificados; c2/c3/c4 contraditos | `HUMAN_REVIEW_REQUIRED`, ambos os resultados finais não verificados |
| Controle manual | c1/c5/complete_roots verificados; c2/c3/c4 não verificados | `HUMAN_REVIEW_REQUIRED`; passos condicionais e vínculo à fonte pendentes |

O controle não substitui a resposta real e passar suas checagens **não demonstra** que o modelo passou a produzir representações corretas. Não há reclassificação do estado persistido da chamada 116.

## Validação

- Primeira suíte dirigida: **144 aprovados**, 11,45 s (estado intermediário).
- Fluxos afetados após vinculação restrita à fonte: **192 aprovados**, 45,54 s.
- Regressão ampliada final: **1.307 aprovados, 3 falhas preexistentes e 5 skips**, 378,96 s. Todas as falhas estão em `tests/test_tme_archived_quote_scope.py`: `test_exact_archived_failures_are_scope_errors_not_invalid_quotes_or_provider_errors` e as duas parametrizações de `test_scope_remains_narrow_and_cannot_fill_missing_target_item`. Causa: `semantic_policy.tme.quotes_in_context` não existe. Nenhum arquivo envolvido nessa falha foi modificado.
- Contraprova: exportados somente `app` e `examples` de `HEAD` (`7b716af0956556b2b342b3fdc6b31b0550d22d45`) para pasta temporária, sem checkout/reset ou mudança de branch. Os três testes reproduziram os mesmos `AttributeError` nessa implementação sem o patch (**3 falhas, 5 deselecionados** pelo filtro). A suíte global, portanto, não está inteiramente verde; essas falhas ficaram fora do escopo desta correção.
- Última suíte dirigida, com o arquivo final de representação e diagnósticos TME: **58 aprovados, 5 skips**, 1,72 s. Inclui os 37 casos de representação, os contraexemplos de contaminação da nota e o replay portátil P1, que permanece **17/20**.
- Os cinco skips são `test_local_p1_to_p5_records_and_artifacts_are_unchanged`: faltam os AuditRuns em `runtime/pilot-dec10/submission_audits` neste checkout. Motivo reportado pelo pytest: “Local pilot audit unavailable; portable P1 and synthetic regressions still run”. Não representam cinco auditorias reais executadas nem cinco aprovações; o replay portátil e as regressões sintéticas foram executados.
- `git diff --check`: aprovado. Os resultados de execuções sobrepostas não devem ser somados como casos distintos.

Execução adicional específica: `tests/test_dynamic_preparation_representation.py -k unrelated_reference` — **2 aprovados**, 35 deselecionados por esse filtro explícito. Confirma que uma referência com raízes {2,3} para a questão de raízes {3,4} permanece pendente e não altera as notas 10/10 e 0/10 dos dois casos sintéticos previamente conhecidos.

O envelope atualizado foi classificado localmente pelo controle LIVE: `PreparationProposal`, `gpt-4.1`, `max_output_tokens=10000`, 9.779 bytes para a amostra. Foi chamada somente a função pura de classificação, sem construir um gate, alterar ledger ou abrir transporte.

Casos novos: reprodução original; identidades verdadeiras/falsas; equações condicionais; ROOT_SET correto; candidato errado; substituição sem unicidade; conjunto incompleto; suporte em outra equação inclusive com raízes iguais; passos fora do contrato; seis equações lineares com coeficientes racionais não nulos; degeneração com coeficiente zero; schema e proveniência versionados; compatibilidade da análise histórica.

A execução intermediária com vínculo sempre desconhecido foi interrompida após 585 aprovados, 11 falhas e 12 erros. As falhas expuseram prontidão legada bloqueada e fixtures de preparação que descreviam outra equação. O ajuste final reutiliza o reconhecedor fechado existente e corrige **apenas dados sintéticos**: o helper DY3 agora constrói referências correspondentes ao enunciado, e a fixture de lote DY6 explicita o domínio real. Nenhuma pontuação esperada foi alterada. A reexecução final abaixo é a evidência relevante.

Na suíte DY2, as expectativas antigas de `READY_FOR_REVIEW` foram atualizadas para a pendência de vínculo à fonte. A necessidade de reconhecimento explícito dos avisos é testada antes da aprovação simulada. Isso não enfraquece as asserções matemáticas nem altera pesos ou pontuação.

Comando da regressão ampliada:

```sh
env -u OPENAI_API_KEY PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=app:tests \
  ~/Documents/confia-lean-auditor/.venv/bin/python -m pytest -q -p no:cacheprovider \
  tests/test_dynamic_*.py tests/test_management_dynamic_decisions.py \
  tests/test_diagnose_dynamic_live.py tests/test_teacher_direct_live_launcher.py \
  tests/test_core_auth.py tests/test_pauta_engine.py tests/test_tme2_p*_pauta_bridge.py \
  tests/test_tme_archived_quote_scope.py tests/test_tme_review_diagnostics.py
```

## Integridade e limites

- Ledger SHA256 preservado: `ed2da14111282cac859f14a13a5be14c51f219ed98a2cd8fd09eeb8519647cee`.
- Halt SHA256 preservado: `712225f06e4176ad9501844b412f131eaa0e2f322d243176f8a3d258e0eb2194`.
- LIVE continua interrompido por `diagnostic_response_received`: 116 chamadas, US$ 33,61 reservados, US$ 1,39 restantes; limites 140 / US$ 35,00. Nenhuma autorização adicional.
- Os 15 arquivos históricos DYNAMIC, o ledger e os quatro arquivos locais de diagnóstico/recuperação foram comparados por SHA256 antes/depois (20 arquivos). Ambas as cadeias de revisões foram verificadas, e os modelos atuais desserializam/reserializam os registros históricos sem mudança de conteúdo (`exclude_unset=True`).
- Tag `SPECIALIZED-TME2-RC1` permanece em `c03403fe5b83d9db9df172882bd69af3dfa2d027`.
- Nenhum código de pontuação, rubrica aprovada, auditoria de aluno, frontend, autenticação, configuração de modelo, limite de tokens ou orçamento alterado. O processo LIVE não foi reiniciado nem desbloqueado para carregar o código novo.

Schema válido significa apenas conformidade estrutural. Checagem determinística verifica as expressões declaradas no escopo limitado. Revisão semântica e vinculação pedagógica permanecem necessárias e não foram executadas por IA nesta tarefa. Nenhuma dessas condições equivale a verificação formal em Lean. A causa do `incomplete` da chamada 115 continua desconhecida.

SHA256 fixture `dynamic_preparation_call116.json`: `9a32ddc2575ab242c55e14467ddd8175f6cfdff9c41e031fd200cb8811f0f6b7`.

SHA256 fixture `dynamic_preparation_manual_control.json`: `bbebb500bd8d357eb23d5d89513ab2fb61bc54e92c1478c14d069acec30c1790`.

## Arquivos desta intervenção

Produção: `app/confia_lean_auditor/dynamic/preparation_models.py`, `provider.py`, `verification.py`, `preparation.py`, `study_service.py`.
Regressões: `tests/test_dynamic_preparation_representation.py`, `tests/test_dynamic_dy2.py`, `tests/test_dynamic_dy3.py`, `tests/test_dynamic_dy6.py`.
Fixtures: `tests/fixtures/dynamic_preparation_call116.json`, `tests/fixtures/dynamic_preparation_manual_control.json`.
Relatório: `docs/audits/DYNAMIC_PREPARATION_CALL116_OFFLINE.md`.
Os quatro arquivos de diagnóstico/recuperação já modificados antes desta tarefa não foram editados nesta intervenção.
