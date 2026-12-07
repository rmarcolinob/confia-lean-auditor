# Ensaio real restrito de rubrica — interrupção na chamada 117

Checkout `confia-teacher-direct-dec10`, branch `codex/teacher-direct-dec10`.
Autorização do usuário: até uma chamada de cada schema, na ordem PreparationProposal → SuggestedRubric → SemanticReview, sem correção de alunos, sem repetição e sem aprovação de rubrica.

## Resultado

| Etapa | Chamada | HTTP provider | Estado provider | Resultado local |
|---|---|---|---|---|
| PreparationProposal | 117 | 200 | completed | FAILED — PROVIDER_INVALID_OUTPUT |
| SuggestedRubric | Não executada | — | — | Interrompida antes de ser acionada |
| SemanticReview | Não executada | — | — | Interrompida antes de ser acionada |

O endpoint autenticado de preparação retornou HTTP 201 porque persistiu uma nova versão **FAILED**, não porque a proposta foi aceita. O contrato falhou com `Value error, missing strategy`: a solução `main_dist` referencia `estrategia_distributiva`, mas `alternative_strategies` declara somente `estrategia_isolamento`. O JSON foi recebido; a validação das referências internas de PreparationProposal não passou. Não foi executada a análise global de uma proposta válida nem houve reparo automático.

- Preparação: `dprep_98cc93b40c614c03ae27fe671e489dc4`, versão 3.
- Resposta: `resp_0fe058288bdfdddb016b1217db97a087d2b96b4c8a9d020d04`.
- Modelo solicitado: `gpt-4.1`; retornado: `gpt-4.1-2025-04-14`; max_output_tokens: 10000.
- Tokens: 2030 de entrada, 2170 de saída, 4200 no total.
- Não houve resposta incomplete nesta chamada. A causa da chamada 115 não foi esclarecida por este ensaio.

## Questão e preservação

Problema único compatível: `dyn_0aa885b4a09f407e8ee6cd74ebb42198`, revisão 9 antes da operação, total 10. Título efetivamente armazenado: “Equação com parênteses ”, sem o sufixo “— rubrica sugerida”. O enunciado, mantido integralmente, é:

> Resolva 3(x − 2) = 15 no conjunto dos números reais.
> Justifique as transformações utilizadas e verifique sua resposta
> por substituição na equação original.

A nova operação usou `expected_revision=9` consultada imediatamente antes do POST. A preparação 116, versão 2, e seus arquivos originais foram preservados. Novas revisões 10–13 registram o ciclo append-only, inclusive a falha; não substituem a preparação anterior. Não há rubricas nem aprovações nesse problema.

## Inspeção offline da saída rejeitada

A inspeção abaixo aplicou o verificador existente a cada ReferenceClaim original, sem mudar o JSON, aceitar a proposta parcial ou persistir uma análise reparada. Ela é apenas evidência diagnóstica.

| Claim | Texto recebido | CheckSpec completo | Resultado no escopo |
|---|---|---|---|
| `c1_dist` | Aplicando a propriedade distributiva: 3(x - 2) = 3x - 6 | `{"kind": "EQUALITY", "left": "3*(x-2)", "right": "3*x-6", "variable": "x", "values": []}` | `VERIFIED_WITHIN_SCOPE` |
| `c2_iso_x` | Equação depois da distributiva: 3x - 6 = 15 | `{"kind": "NONE", "left": "", "right": "", "variable": "", "values": []}` | `UNVERIFIED` |
| `c3_soma6` | Somando 6 a ambos os lados: 3x = 21 | `{"kind": "NONE", "left": "", "right": "", "variable": "", "values": []}` | `UNVERIFIED` |
| `c4_divide3` | Dividindo ambos os lados por 3: x = 7 | `{"kind": "EQUALITY", "left": "x", "right": "7", "variable": "", "values": []}` | `CONTRADICTED` |
| `c5_roots` | O conjunto solução da equação 3(x-2)=15 é {7}. | `{"kind": "ROOT_SET", "left": "3*(x-2)", "right": "15", "variable": "x", "values": ["7"]}` | `VERIFIED_WITHIN_SCOPE` |
| `c6_verifica` | Verificando por substituição: 3(7-2)=15, 3*5=15, 15=15 | `{"kind": "EQUALITY", "left": "3*(7-2)", "right": "15", "variable": "", "values": []}` | `VERIFIED_WITHIN_SCOPE` |
| `a1_divide3` | Divida ambos os lados por 3: x-2 = 5 | `{"kind": "EQUALITY", "left": "3*(x-2)/3", "right": "15/3", "variable": "x", "values": []}` | `CONTRADICTED` |
| `a2_soma2` | Soma 2 aos dois lados: x = 7 | `{"kind": "EQUALITY", "left": "x", "right": "7", "variable": "", "values": []}` | `CONTRADICTED` |
| `a3_roots` | O conjunto solução da equação 3(x-2)=15 é {7}. | `{"kind": "ROOT_SET", "left": "3*(x-2)", "right": "15", "variable": "x", "values": ["7"]}` | `VERIFIED_WITHIN_SCOPE` |
| `a4_verifica` | Verificação: 3(7-2)=15, isto é, 15=15. | `{"kind": "EQUALITY", "left": "3*(7-2)", "right": "15", "variable": "", "values": []}` | `VERIFIED_WITHIN_SCOPE` |

Há três erros de representação independentes da referência ausente: `c4_divide3`, `a1_divide3` e `a2_soma2` ainda expressam equações condicionais como identidades EQUALITY. A rejeição desses checks não significa que dividir ambos os membros por 3 seja matematicamente ilegítimo. O erro é a representação como igualdade universal sem hipóteses.

O modelo incluiu ROOT_SET para a equação original e NONE em dois passos, e descreveu a alternativa de começar dividindo por 3. Isso não basta para aceitar a preparação: há referências inválidas e os três checks contraditos. As substituições numéricas não foram usadas como prova de unicidade. O escopo continua sendo polinômios univariados racionais; nenhuma formalização Lean foi executada para essa proposta.

## Rubrica e revisão

**Não existe rubrica gerada nesta rodada.** Não foram produzidos títulos, descrições, pesos, níveis parciais, dependências ou orientações docentes de uma SuggestedRubric. Também não há parecer SemanticReview. Não foi fornecida uma rubrica manual em substituição e não houve aprovação docente. A soma 10, a distribuição de crédito, a aceitação de métodos alternativos e a ausência de dupla pontuação permanecem não observadas para uma rubrica real desta rodada.

## Controle mínimo implementado e testado

- `scripts/run_teacher_direct_live.py`: nova autorização `rubric_trial_authorized`, distinta da permissão diagnóstica anterior; hashes de ledger/interrupção, problema, conteúdo do enunciado e código fixados; três schemas em ordem; reserva normal de US$ 0,28 por chamada; schema anterior precisa validar antes do seguinte; falha encerra a sequência; no quarto envio. O método de encerramento explícito acrescenta evento e nunca devolve reservas.
- `scripts/diagnose_dynamic_live.py`: mostra chamadas consumidas, limite de três e estado encerrado; falha de validação encerrada não é apresentada como espera por retomada.
- `tests/test_teacher_direct_rubric_trial.py`: testes sem rede de ordem, repetição, quarto envio, transporte/HTTP/incomplete/schema inválido em todas as etapas, STOP, CAS, saldo, fonte/código alterados, encerramento, reinício, concorrência, flags e sequência completa pelos serviços existentes com transporte simulado.

Reinício é conservador: preserva contadores e consumo no ledger, mas **não restaura permissões em memória**. A mesma autorização não pode ser reaplicada nem suas etapas repetidas. Não há desbloqueio geral. O ensaio real encerrou automaticamente na primeira falha; não foi necessário usar encerramento manual.

**187 testes offline aprovados em 7,68 s**:

```sh
env -u OPENAI_API_KEY PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=app:tests \
  ~/Documents/confia-lean-auditor/.venv/bin/python -m pytest -q -p no:cacheprovider \
  tests/test_teacher_direct_rubric_trial.py tests/test_teacher_direct_live_launcher.py \
  tests/test_diagnose_dynamic_live.py tests/test_dynamic_dy2.py \
  tests/test_dynamic_preparation_representation.py
```

Foram 186 aprovações antes do ensaio real. A última regressão acrescentou o caso que distingue falha encerrada de espera por validação no diagnóstico. `git diff --check` aprovado. Os testes simulados validam o controle e a integração, não a confiabilidade do modelo.

Nenhum arquivo de `app/` foi alterado nesta rodada. A instância anterior foi encerrada graciosamente e uma nova instância carregou a correção offline. As versões confirmadas na proveniência da nova resposta foram `dynamic-preparation.v2:prepare` e `PreparationProposal.v2`; o hash DYNAMIC recebido coincide com o manifesto. O verificador é `dynamic-exact-polynomial.v2`. Os prompts de rubrica/revisão estavam configurados como `dynamic-dy2.v1:rubric:credit-v1` e `dynamic-dy2.v1:review_rubric`, mas não foram usados em chamadas.

## Contabilidade e bloqueio

| Medida | Antes | Depois |
|---|---:|---:|
| Chamadas reservadas | 116 | 117 |
| Reserva acumulada | US$ 33,61 | US$ 33,89 |
| Reserva restante | US$ 1,39 | US$ 1,11 |
| Limites | 140 / US$ 35,00 | 140 / US$ 35,00 |

Reservas são controles operacionais, não faturamento real. Nenhuma reserva devolvida. Uma nova autorização registrada, uma única chamada consumida, duas etapas não utilizadas e encerradas. Bloqueio final: `content_validation_error`; `ensaio_rubrica.encerrado=true`; `aguardando_validacao=false`; chamadas de preparação e semânticas bloqueadas. Não houve uma segunda, terceira ou quarta chamada nesta rodada.

O prefixo integral do ledger anterior foi conferido por SHA256 e permanece intacto. Os únicos eventos acrescentados foram: autorização do ensaio, reserva, resposta, pausa após resposta e interrupção por validação. Todos os arquivos de aplicação e revisões históricas monitorados permaneceram byte a byte inalterados. A tag `SPECIALIZED-TME2-RC1` continua em `c03403fe5b83d9db9df172882bd69af3dfa2d027`. Sem pull, stash, reset, commit, push, alterações de frontend, motores, verificadores, modelo ou limites de tokens.

## Identificação reproduzível

- Fingerprint do código carregado (app Python + launcher): `34d99a707a570f9dc34795b83c79b91a4ad6c2889fe26d8d89f84e3f4d733381`.
- Hash do conteúdo DYNAMIC (igual à proveniência): `d01e43ebb6c4d36c1cfc7c8c1f480c59b0ed1ba320dfd3765c8d1b12e9c29a0a`.
- Hash do enunciado no payload autorizado: `7a5f5bd5d3b243140a0737a4fba758729faea4027d37ac8e5dc7454ec4f0e98c`.
- Ledger anterior: `ed2da14111282cac859f14a13a5be14c51f219ed98a2cd8fd09eeb8519647cee`.
- Interrupção anterior: `712225f06e4176ad9501844b412f131eaa0e2f322d243176f8a3d258e0eb2194`.
- Ledger final: `f09486b919b74ada5b927a040be3b5d2a22608f2f4ac9787495f8a430e5f32c5`.
- Interrupção final: `a620f0b8c7a579203b0b19c6fe876314949874a6982153c349564f36e14677b9`.
- Artefato final: `artifacts/teacher-direct-live-dec10/dynamic/dyn_0aa885b4a09f407e8ee6cd74ebb42198/revision_000013.json`; SHA256 `fc8db5d6c7d2546acf94c1a8e90f19fa98e4aea5f10d64e7c4cc1446578e533f`.

Manifesto, projeção final e inspeção estão em `artifacts/teacher-direct-live-dec10/rubric-trial-three-schemas/`. A saída original permanece na proveniência do artefato da revisão 13; não foi reescrita.

Conclusão limitada: o controle cumpriu a interrupção exigida, mas esta tentativa **não validou a geração de uma rubrica real**. A preparação ainda não atende ao contrato e a representação matemática continua apresentando falhas. Não se infere confiabilidade geral nem resolução do defeito a partir deste ensaio.
