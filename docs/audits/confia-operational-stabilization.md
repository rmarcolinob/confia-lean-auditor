# ConfIA — estabilização operacional e aceitação offline

Base: `626963a3f7022d75d1cac62f87bc7f0cf1aac87f`, branch
`codex/teacher-direct-dec10`, worktree `confia-teacher-direct-dec10`.
Nenhuma autorização LIVE, chamada paga, migração de dados ou alteração de conta
foi executada nesta entrega. A validação remota continua pendente.

## Causas confirmadas e correções

1. **Interrupção 128:** a permissão anterior autorizava somente três etapas do
   incidente 126. Ela foi encerrada pela nova resposta incompleta de SuggestedRubric
   na chamada 128. Reiniciar o processo não constitui consentimento para continuar.
   Foi acrescentada ao controlador existente uma retomada explícita, limitada à
   sessão e aos limites cumulativos existentes. O launcher também recusa iniciar
   LIVE bloqueado, mesmo quando o ledger já possui uma autorização operacional antiga.
2. **Preparação repetida pela página direta:** o botão de sugestão criava outra
   preparação em toda tentativa. Agora reutiliza exclusivamente `current_preparation`
   válida do documento retornado pelo backend. Uma preparação ausente/falha exige
   nova versão pelo serviço existente; nenhuma versão `SUPERSEDED` é reativada.
3. **Conclusão prematura:** uma execução do grader podia terminar sem nota, ou
   antes de uma reconciliação DYNAMIC válida. A projeção compartilhada passa a
   indicar `analysis_status=INCOMPLETE` nesses casos. A página usa a reconciliação
   atual e comunica pendência, inclusive se o grader isoladamente tinha nota.
   O `status=COMPLETED` dos registros antigos continua significando execução
   técnica terminada; os snapshots persistidos não são reescritos.
4. **Validação semântica e interrupção:** o observador do controlador só registrava
   rejeições semânticas durante o ensaio restrito anterior. Passa a interromper
   também a operação normal diante de resposta binária malformada e observa o
   contrato de crédito parcial usando o validador DYNAMIC existente. Não decide
   pontos, não altera Semantic B, PautaEngine, verificadores ou políticas matemáticas.
   Uma reserva sem resposta também bloqueia novos envios no mesmo processo após
   cancelamento/interrupção, além do bloqueio já exigido no reinício.
5. **Mensagem ao docente:** a falha de sugestão informa preservação do histórico
   e necessidade de liberação operacional quando o serviço está interrompido.
   Não há timer, repetição automática ou comando técnico no percurso docente.

### SuggestedRubric.v2 e a resposta com zero tokens

A investigação anterior está em
[confia-suggested-rubric-126-128.md](confia-suggested-rubric-126-128.md).
As requisições históricas 125–128 foram reconstruídas com os hashes do ledger.
O contrato já corrigido na base desta entrega limita a representação decimal de
`CreditLevel.points` e `DependencyRule.minimum_points`, preservando validação
local, campos nullable e proveniência `SuggestedRubric.v2`.

O schema da rubrica era menor que o da preparação; seu payload era maior por
conter preparação e análise, mas permanecia abaixo do limite local. Não foi
identificado truncamento ou troca de modelo na montagem HTTP. As respostas
126/128 registraram HTTP 200, `incomplete/max_output_tokens`, saída e reasoning
iguais a zero, com limite solicitado de 10.000. Isso **não comprova esgotamento
de tokens**, nem prova causalidade entre regex e falha remota. Os limites e os
prompts não foram ampliados nesta entrega. A confirmação da causa remota exige
nova validação autorizada ou investigação do provedor com os identificadores
de requisição/resposta já preservados.

## Aceitação integrada reproduzível

```sh
cd ~/Documents/confia-teacher-direct-dec10
acceptance_dir=$(mktemp -d /tmp/confia-acceptance.XXXXXX)
PYTHONPATH=tests:app .venv/bin/python -m pytest -p offline_network -q \
  tests/test_operational_acceptance.py tests/test_live_operational_recovery.py \
  --basetemp="$acceptance_dir"
node --test tests/js/test_dynamic_direct_page.cjs \
  tests/js/test_dynamic_teacher_simplified.cjs tests/js/test_teacher_direct.cjs
```

O teste usa FastAPI TestClient, autenticação docente real com **conta sintética
isolada**, rotas reais, SDK OpenAI real, controlador LIVE real com ledger
sintético, contratos e persistência reais em diretório temporário. Somente o
endpoint remoto é substituído por `httpx.MockTransport`. O plugin bloqueia
conexões Python e resolução DNS; o fixture de aceitação também bloqueia a rede.
Não inicia servidor. O Lean local permanece habilitado e efetivamente compila
as verificações do caso SPECIALIZED correto.

Resultados executados: **14 testes de aceitação integrada e 23 testes de
recuperação/CLI aprovados**, além de **760 testes JavaScript aprovados**. A rodada
inicial de regressão focada teve 168 aprovações. Os oito cenários principais
estão resumidos em
[confia-operational-acceptance-results.json](confia-operational-acceptance-results.json).
Os registros completos dessa rodada ficaram em
`/tmp/confia-acceptance-final.e6E35S` (dados sintéticos temporários).
Após reforçar o bloqueio de reserva pendente no mesmo processo, os **159 testes
do controlador e recuperações** passaram. O texto final de recuperação também
passou nos três cenários integrados de falha da preparação/rubrica/revisão.

A regressão ampliada terminou com **2.302 aprovações, 19 skips e cinco falhas de
referências antigas nos testes**, descritas ao final deste documento. Depois da
correção dessas referências, os dois arquivos tiveram 22 aprovações, e a
reexecução `--lf` confirmou **os cinco casos antes falhos aprovados**. Não se
somam essas rodadas: elas se sobrepõem. Os 19 skips são por ausência do pacote
DEV congelado ou dos registros de piloto locais; esses casos não foram validados.
Os testes de aceitação integrados, de recuperação e de interface não tiveram skips.

A suíte irrestrita coletou 4.356 testes e foi interrompida durante integrações
Lean antigas do catálogo ITA, após 273 aprovações e um skip; **não foi aprovada
integralmente**. A regressão das áreas afetadas é executada separadamente com:

```sh
PYTHONPATH=tests:app .venv/bin/python -m pytest -p offline_network -q \
  tests/test_dynamic*.py tests/test_tme*.py tests/test_teacher*.py \
  tests/test_live*.py tests/test_specialized*.py tests/test_semantic*.py \
  tests/test_core_auth.py tests/test_suggested_rubric_wire_contract.py
node --test tests/js/*.cjs
```

| Modalidade | Correta | Parcial | Incorreta | Falha do provedor |
| --- | ---: | ---: | ---: | --- |
| SPECIALIZED, TME2026P1, quatro itens | 20/20 | 19/20 | 0/20 | nota ausente |
| DYNAMIC, problema novo cadastrado, dois critérios | 10/10 | 6/10 | 0/10 | nota ausente |

No caso DYNAMIC parcial, a decomposição é 4 pontos pelo método e 2 pelo nível
parcial aprovado para as raízes. O provedor seleciona decisões/níveis; os pontos
vêm exclusivamente da rubrica aprovada. Os zeros dos casos incorretos decorrem
de pareceres simulados válidos sobre a solução, nunca de indisponibilidade.

O percurso DYNAMIC inclui cadastro, preparação, checks exatos, sugestão v2,
revisão semântica da rubrica, aprovação docente, solução confirmada, grader,
revisor independente, reconciliação, decisão docente e leitura em nova sessão.
SPECIALIZED inclui seleção, solução confirmada, PautaEngine/Semantic B/Lean,
decomposição e justificativas, decisão docente e leitura em nova sessão.

Há cobertura adicional para incompletude em preparação, rubrica e revisão da
rubrica; falha/invalidez no reviewer; crédito parcial inválido; idempotência de
revisão; ausência de chamadas após interrupção. Falhas não criam decisão docente.
Cada cenário principal grava `acceptance-evidence.json` no seu subdiretório de
teste, com resultado, decisão e confirmação de releitura; DYNAMIC inclui os
registros da revisão e reconciliação. Dados e pareceres são sintéticos: isto não
mede a qualidade do modelo remoto nem comprova que o incidente remoto foi resolvido.

**Três níveis distintos:** checks algébricos da preparação DYNAMIC verificam
expressões dentro do escopo declarado; os pareceres semânticos são
`SEMANTIC_NOT_FORMAL`; somente checks realmente compilados recebem a indicação
Lean. A preparação DYNAMIC testada permanece `FORMAL_NOT_ATTEMPTED` e conserva
seus avisos para aprovação humana.

## Retomada futura: autorização administrativa, não docente

O ledger real foi apenas lido. Estado observado: chamada 128, reserva cumulativa
US$ 37,04, teto já autorizado US$ 100/400 chamadas. SHA-256 do ledger:
`02cae4217100e4cfd2fa58083d6283c090e134260d7d8799a11c75d324763ecc`.
A questão do incidente está na revisão 22; a preparação atual corresponde à
resposta 127 e pode ser reutilizada. A existência de versões antigas válidas
não dá permissão para reativá-las.

1. Revisar código e resultados offline. Encerrar o processo anterior que use a
   porta 8890, sem apagar STOP, ledger, preparações ou histórico para desbloquear.
2. Produzir um plano **sem autorização e sem escrita operacional**:

   ```sh
   .venv/bin/python scripts/run_teacher_direct_live.py --recovery-plan 40 \
     > /tmp/confia-recovery-reviewed.json
   ```

   Pode-se escolher de 1 a 40 chamadas. O arquivo vincula incidente, ledger e
   interrupção atuais, documento, revisão, enunciado, preparação atual, código,
   schema v2, escopo das duas modalidades e limites cumulativos. A janela de 40
   chamadas reservável tem máximo adicional conservador de US$ 11,60 dentro do
   teto anterior; não é novo orçamento. A reserva usa a tabela histórica já
   existente no controlador e não substitui a contabilização do provedor.
3. Obter autorização humana explícita para **esse arquivo e esse escopo**.
   Somente depois, no mesmo worktree e servidor canônico:

   ```sh
   .venv/bin/python scripts/run_teacher_direct_live.py --serve --port 8890 \
     --authorize-operational-recovery /tmp/confia-recovery-reviewed.json
   ```

   Esta etapa **não foi executada**. O controlador compara novamente todos os
   vínculos, valida o replay, acrescenta `operational_recovery_authorized` com
   identificador único e registra esse identificador em cada reserva. Mudança
   de estado/código invalida o plano. Arquivo STOP impede autorização e chamada.
4. Na interface existente, abrir o problema do incidente e solicitar a rubrica:
   a preparação atual é reutilizada; seguem SuggestedRubric.v2 e SemanticReview.
   Conferir e aprovar explicitamente. Corrigir uma solução conhecida, conferir
   pontos por critério e justificativas, homologar e reabrir o resultado.
   Repetir SPECIALIZED e cadastrar um problema DYNAMIC novo pela mesma interface.
   Nenhum professor precisa informar hashes ou executar comandos.
5. Conferir os eventos append-only e recibos. Uma nova falha interrompe a janela;
   não repetir cliques para gastar chamadas sem liberação. Ao consumir a janela,
   a próxima solicitação é bloqueada antes do transporte. Reinício não restaura
   permissão: exige plano atualizado e novo consentimento, sempre dentro dos
   limites globais e preservando o histórico.

Após a primeira abertura vinculada ao incidente 128, a reautorização é admitida
para nova incompletude `max_output_tokens`, janela consumida ou sessão interrompida
sem chamada pendente. Recusa, filtro, validação inválida, STOP e transporte de
resultado incerto permanecem bloqueados para investigação. Uma reserva sem
resposta após queda não é apagada nem repetida automaticamente.

## Arquivos alterados

| Arquivo | Finalidade |
| --- | --- |
| `scripts/run_teacher_direct_live.py` | Plano somente leitura, autorização limitada, replay, bloqueios de sessão e observação semântica |
| `app/confia_lean_auditor/static/dynamic-direct.js` | Reutilização da preparação atual válida |
| `app/confia_lean_auditor/static/tme/tme.js` | Conclusão condicionada à nota/reconciliação e mensagem de recuperação |
| `app/confia_lean_auditor/tme/correction_engine.py` | Projeção INCOMPLETE sem alterar registro persistido |
| `app/confia_lean_auditor/dynamic/router.py` | Erro docente claro, sem recomendar repetição cega |
| `tests/test_operational_acceptance.py` | Percursos integrados, notas, decisões, persistência e falhas simuladas |
| `tests/test_live_operational_recovery.py` | Recuperação 128, limites, plano inválido, interrupção, replay e preservação |
| `tests/offline_network.py` | Bloqueio de rede da suíte Python |
| `tests/test_dynamic_dy6.py` | Regressão da projeção antes da reconciliação |
| `tests/test_tme_archived_quote_scope.py` | Importação direta do helper existente; mesmas verificações de escopo das citações |
| `tests/test_tme_demo_auth.py` | Expectativa do link docente já presente na interface aprovada |
| `tests/js/test_dynamic_direct_page.cjs` | Preparação reutilizada e ausência de falsa conclusão/repetição |
| `tests/js/test_tme_workspace_01.cjs` | Duas expectativas antigas alinhadas à interface já aprovada |
| Este documento | Evidências, reprodução, procedimento e limitações |
| `docs/audits/confia-operational-acceptance-results.json` | Resultados sintéticos observados dos oito cenários principais |

As duas expectativas de interface também falhavam usando o JavaScript do commit
`626963a`, confirmado por leitura desse conteúdo sem checkout. Atualizaram-se
somente os testes: botão `Tentar novamente` e altura do cartão expandido no
dashboard. Nenhum CSS, estrutura visual, conta ou armazenamento foi substituído.
Na regressão ampliada, três testes de citações ainda acessavam
`tme.quotes_in_context`, embora a função existente já estivesse em `tme_context`;
dois testes do demo esperavam o antigo link `/#teacher/home`, enquanto a página
aprovada já usa `/tme?view=home`. Os arquivos de produção correspondentes são
idênticos ao commit de referência. Corrigiram-se apenas importação/expectativa
nos testes; os 22 testes desses dois arquivos passaram na reexecução. Nenhum
parecer, regra de escopo ou controle de autenticação foi relaxado.
Uma comparação SHA-256 dos 596 arquivos de
`artifacts/teacher-direct-live-dec10` confirmou conteúdo e conjunto de arquivos
idênticos ao início do trabalho.
