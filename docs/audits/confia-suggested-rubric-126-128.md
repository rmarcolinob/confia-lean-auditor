# SuggestedRubric — investigação das chamadas 126 e 128

Base: `4f4dc98c5ffce09c2f0362a10a59f5420dc8aaa4`, branch
`codex/teacher-direct-dec10`, worktree `confia-teacher-direct-dec10`.

## Resultado e grau de certeza

Foi confirmada e corrigida uma omissão na normalização do esquema de saída:
`CreditLevel.points` e `DependencyRule.minimum_points` ainda expunham o contrato
Decimal permissivo do Pydantic. O adaptador já limitava a representação de
`max_score` e `max_points`, mas não desses dois campos de crédito parcial.

**As quatro requisições foram reconstruídas com SHA-256 idêntico ao ledger.**
Portanto, o regex histórico analisado estava efetivamente nas chamadas 126 e 128;
não se trata apenas de examinar o esquema produzido pelo ambiente atual.

O teste local reproduz o defeito do contrato, não a falha do serviço remoto.
Não há evidência suficiente para afirmar que esse regex causou o `incomplete`,
nem que a correção eliminará a falha LIVE. O comportamento remoto continua
dependente de esclarecimento do provedor ou de validação posterior autorizada.

## Comparação das requisições efetivamente enviadas

| Chamada | Contrato | Corpo HTTP, bytes | Entrada, tokens | Saída, tokens | Reserva → resposta | Estado |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| 125 | PreparationProposal | 10.235 | 2.024 | 1.870 | 11,602 s | completed |
| 126 | SuggestedRubric | 18.488 | 4.254 | 0 | 1,568 s | incomplete / max_output_tokens |
| 127 | PreparationProposal | 10.235 | 2.024 | 2.045 | 11,185 s | completed, validada |
| 128 | SuggestedRubric | 18.905 | 4.445 | 0 | 1,468 s | incomplete / max_output_tokens |

Os tempos são diferenças entre eventos locais, incluindo transporte; não medem
isoladamente geração ou compilação do esquema no provedor.

Todas usam HTTP 200, modelo solicitado `gpt-4.1`, modelo retornado
`gpt-4.1-2025-04-14`, `max_output_tokens=10000`, `store=false`, `text.format`
com `type=json_schema` e `strict=true`. O cliente tem timeout de 90 segundos e
`max_retries=0`. Não há tools, streaming ou parâmetro de reasoning nessas requisições.
O corpo das preparações 125/127 é idêntico. Nas rubricas, a preparação/analysis
mudam, mas o esquema de saída e o prompt são os mesmos.

| Aspecto | PreparationProposal | SuggestedRubric histórico |
| --- | ---: | ---: |
| Esquema JSON, bytes com `json.dumps` padrão | 6.875 | 4.314 |
| Definições em `$defs` | 8 | 5 |
| Propriedades de objetos, contando definições uma vez | 47 | 29 |
| Profundidade de objetos após resolver `$ref` | 4 | 3 |
| Prompt de sistema, bytes UTF-8 | 2.887 | 1.574 |
| Payload da mensagem do usuário, bytes UTF-8 | 618 | 11.807 / 12.052 |
| Representação decimal permissiva residual | Não | 2 campos |

O esquema e o prompt de rubrica são menores. O payload é maior porque acrescenta
`preparation`, `analysis`, `max_score`, `reason` e `previous_rubric` ao enunciado.
Os corpos ficam abaixo dos 65.536 bytes admitidos pelo controlador. Não foi
identificado truncamento, troca de schema, troca de modelo ou montagem inválida
do envelope. A reconstrução confirmou `reason=null` e `previous_rubric=null`.

O prompt de preparação pede soluções candidatas, alternativas e checks exatos,
sem alegar verificação. O de rubrica pede normalmente 3–6 critérios, no máximo 8,
soma exata, vínculos às referências, níveis parciais e regras de dependência,
sem aprovação. Não foi encontrado conflito que torne impossível uma resposta
válida. O schema exige os campos e permite listas vazias e os `null` previstos.

O contrato de rubrica admite até 20 níveis parciais e 100 regras por critério,
além de textos extensos. Esses máximos não são pedidos de preenchimento e parte
das combinações será rejeitada pelos validadores locais. Ambos os contratos
permitem respostas grandes; não existe garantia de caber sempre em 10.000 tokens.
Um exemplo sintético completo e válido com dois critérios, crédito fracionário
e dependência ocupa 745 bytes. Isso demonstra viabilidade de uma resposta curta,
não estima tokens nem prevê o comportamento do modelo na questão real.

## Defeito local demonstrado

Nos dois campos, o ramo de string histórico continha:

```regex
^(?!^[-+.]*$)[+-]?0*\d*\.?\d{0,2}0*$
```

As repetições `0*` e `\d*` não limitam o comprimento. O teste constrói
`20.000 zeros + "1.50" + 20.000 zeros`: o regex aceita os 40.004 caracteres, e o
Pydantic aceita o valor numérico 1,50. O contrato permite, assim, saída textual
arbitrariamente longa para representar um crédito simples. Há também lookahead
e alternância número/string desnecessários para o formato decimal pretendido.
Isso é uma omissão verificável de normalização; não prova que o modelo tenha
gerado zeros ou que o provedor rejeite esse regex.

Esse formato corresponde ao gerador Decimal documentado no
[código do Pydantic 2.12.5](https://github.com/pydantic/pydantic/blob/v2.12.5/pydantic/json_schema.py#L624).
A versão exata do runtime LIVE não foi inferida. O ambiente offline disponível
usa Pydantic 2.14.4, cujo ramo de string desses campos não tem `pattern`.
O fixture histórico evita que essa diferença de dependência esconda o problema.
Os testes cobrem as duas representações.

### Correção mínima

Somente esses dois campos passam a usar a mesma representação já aplicada a
`max_score` e `max_points`:

```regex
^(0|[1-9][0-9]{0,3})(\.[0-9]{1,2})?$
```

`minimum_points` conserva a alternativa `null`. As verificações locais continuam
impondo positividade onde necessária, teto numérico de 1.000, precisão, crédito
parcial menor que o máximo, soma dos critérios, regras de dependência e ausência
de ciclos. Não foram alterados modelos persistidos, serializers, limites de
listas, prompts, validadores, controlador LIVE ou política de aprovação.

A proveniência de futuras respostas identifica `SuggestedRubric.v2`; o nome
`text.format.name` continua `SuggestedRubric`. O formato interno não mudou.
Registros antigos não são regravados. Como o mesmo contrato é utilizado por
`rubric` e `study_rubric`, ambos recebem a normalização e têm testes de regressão.

O teste compara o esquema corrigido ao fixture histórico e comprova que a
diferença se limita às duas propriedades. `PreparationProposal` e `SemanticReview`
conservam seus esquemas. Nenhum arquivo SPECIALIZED ou da interface foi alterado.

## O que permanece sem explicação

Nas duas falhas, `reasoning_tokens=0` e `total_tokens=input_tokens`. O controlador
copia contagens inteiras presentes no JSON; não converte ausência em zero e não
calcula o motivo `max_output_tokens`. A resposta é registrada antes da validação
de domínio, portanto uma rejeição local de pontuação não explica esse status remoto.

A referência da API define `max_output_tokens` como teto que inclui saída visível
e reasoning. As contagens disponíveis não demonstram que esse teto tenha sido
consumido. [Referência Responses](https://developers.openai.com/api/reference/resources/responses/methods/create).

A documentação admite `pattern` e `anyOf` em Structured Outputs e descreve erro
para schemas não suportados. O HTTP 200/incomplete observado não demonstra, por si
só, incompatibilidade de schema. [Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs).

O ledger contém hashes e metadados, não os corpos integrais das respostas
incompletas. Faltam evidências sobre compilação de gramática, decodificação e
contabilização do provedor. A recorrência com o mesmo schema é compatível com
um problema associado ao contrato, mas não distingue essas hipóteses de uma
falha específica do serviço. Nenhum aumento de limite foi aplicado.

Para esclarecer a causa remota seriam necessários:

1. Diagnóstico do provedor para os identificadores já registrados:
   chamada 126, `req_803acc59d4a34a3d928f66de5f096383`;
   chamada 128, `req_34d6e6feec0f4620a4727d151d210fb9`.
   Pergunta concreta: por que `max_output_tokens` com saída/reasoning zero, e houve
   falha de compilação ou decodificação do schema?
2. Se existir captura anterior preservada, o envelope integral dessas respostas,
   mantido localmente e sem credenciais, para comparar status, uso e itens de saída.
3. Eventual comparação controlada do mesmo payload com o schema antigo/corrigido,
   mantendo modelo, prompt e limites. Isso exigiria autorização futura separada;
   não foi executado, agendado nem autorizado aqui. Simulação não comprova a
   eficácia remota da correção e não justifica retirar o estado `halted`.

## Reprodução somente leitura

```sh
cd ~/Documents/confia-teacher-direct-dec10
.venv/bin/python scripts/diagnose_suggested_rubric_contract.py
```

O script não cria cliente OpenAI, não consulta rede, não exige chave, não abre
servidor e não escreve arquivos. Usa a cadeia DYNAMIC existente e o fixture de
schema histórico, sem imprimir enunciados, soluções ou respostas. Restabelece
a ordem histórica de chaves JSON, relevante para a comparação byte a byte.
Se algum hash divergir, informa `exact_match=false`; não presume equivalência.

Resultado observado: `all_requests_match=true`, `halted=true`, revisão DYNAMIC 22.
Hashes das requisições reconstruídas:

| Chamadas | SHA-256 |
| --- | --- |
| 125 e 127 | `6e2713b4d7dc0cc395a634b250617b53b4a916a14d1504e011d0fc357e44483b` |
| 126 | `2cce168e6c4bb7fd375ca71502be6716109d160b9170e55208178b666e4c8c07` |
| 128 | `d6972f06afe764abfdc6fcd80ccc55539e509e85880ab90393294ebfa235e3d5` |

Ledger de referência:
`02cae4217100e4cfd2fa58083d6283c090e134260d7d8799a11c75d324763ecc`.
Digest da revisão 22:
`63a7dc7ebea687413457194b949ddf71be6e4de118950ccf75cd39fbba0078b5`.

## Testes e arquivos

- `app/confia_lean_auditor/dynamic/provider.py`: duas normalizações decimais e
  identificação da nova versão do schema na proveniência.
- `tests/fixtures/suggested_rubric_wire_126_128.json`: schema histórico reconstruído,
  sem dados matemáticos ou respostas do usuário.
- `tests/test_suggested_rubric_wire_contract.py`: 32 testes focados. O teste do
  defeito falhou antes do patch e passou depois. Inclui valores fracionários,
  limiares nulos, validadores preservados, SDK real com `httpx.MockTransport`,
  sucesso, conteúdo inválido e incomplete com/sem conteúdo. Sockets/DNS bloqueados.
- `scripts/diagnose_suggested_rubric_contract.py`: reprodução somente leitura dos
  quatro hashes e comparação de tamanhos.
- Este relatório: achados, comparação e limitações.

Comando de regressão:

```sh
.venv/bin/python -m pytest -q \
  tests/test_suggested_rubric_wire_contract.py tests/test_dynamic*.py \
  tests/test_live_126_recovery.py tests/test_teacher_direct_live_launcher.py \
  tests/test_teacher_direct_rubric_trial.py tests/test_teacher_operational_live.py \
  tests/test_teacher_semantic_p5_trial.py tests/test_diagnose_dynamic_live.py \
  tests/test_core_auth.py tests/test_secondary_live_contract.py
```

Resultado: **1.015 testes aprovados em 186,40 segundos**. Ambiente offline:
Python 3.12, Pydantic 2.14.4, OpenAI SDK 3.65.0 e HTTPX 0.29.0.
`git diff --check` aprovado.

A comparação SHA-256 antes/depois confirmou os **534 arquivos operacionais
inalterados**, incluindo ledger, autenticação e revisões DYNAMIC. HEAD permanece
em `4f4dc98`. Não houve chamadas reais à API, servidor LIVE, alteração de limites,
desativação de verificações, nova autorização, commit ou push.
