# ConfIA — recuperação restrita do incidente LIVE 126

Implementação sobre `e5b2745`, no worktree `confia-teacher-direct-dec10`, branch
`codex/teacher-direct-dec10`. A implementação e os testes não executam a recuperação.
O ledger operacional permanece interrompido. Não há desbloqueio geral do LIVE.

## Investigação

- Chamada 125: `PreparationProposal`, `gpt-4.1`, HTTP 200, `completed`,
  2.024 tokens de entrada e 1.870 de saída. O `response_id` coincide com a
  proveniência da preparação V1 da questão `dyn_a7302d5b81ff45fe8ff3deba86efed90`.
- Chamada 126: `SuggestedRubric`, `gpt-4.1`, HTTP 200, `incomplete`,
  `incomplete_reason=max_output_tokens`, limite solicitado 10.000;
  `input_tokens=4254`, `output_tokens=0`, `reasoning_tokens=0`, `total_tokens=4254`.
  Reserva cumulativa: US$ 36,48. Tetos já autorizados: 400 chamadas / US$ 100.
- `selected_metadata` copia somente contagens inteiras presentes no JSON recebido.
  Campo ausente não vira zero. `send` lê e registra a resposta antes da conversão
  pelo SDK e interrompe antes de o provider aceitar conteúdo parcial.
- O ledger conserva o SHA-256 do corpo recebido:
  `d845b97cb6a6b991ffc9a1511b7b8e0d9783bd6add2646fccc013cca04aa84a7`.
  A trilha examinada não contém esse corpo bruto. O motivo registrado e as
  contagens não demonstram que o limite tenha sido efetivamente consumido.
  A causa permanece indeterminada; aumentar tokens não é uma correção demonstrada.
  Nenhuma consulta remota foi feita. Identificadores para investigação posterior
  já estão no evento original (`response_id` e `request_id`).
- Na revisão persistida 17, V1 está efetivamente `SUPERSEDED`; V2–V4 falharam.
  `DynamicStore.latest_preparation` seleciona a maior versão, sem retornar à V1.
  `PreparationService.start` cria uma versão nova; `suggest` exige a preparação
  atual válida e executa `SuggestedRubric` seguida de `SemanticReview`.
- As autorizações antigas não cobrem diretamente este estado: ativação operacional
  exige o encerramento do ensaio semântico; diagnóstico é limitado à preparação;
  ensaio de rubrica exige outra origem. Nenhuma dessas regras foi alargada.

## Mecanismo

`plan_live_126_recovery.py` somente lê o ledger e a cadeia de revisões DYNAMIC.
Produz um JSON para revisão humana com os hashes do ledger, do evento de parada,
do documento, do enunciado e do código, além da preparação de origem, questão,
limites e reconhecimento da causa não resolvida. A preparação de origem deve
estar ligada ao `response_id` da chamada 125 e ao enunciado atual.

`--authorize-incident-126 ARQUIVO` é consentimento explícito para uma única janela:

1. `PreparationProposal`: uma nova preparação pelo serviço existente.
2. `SuggestedRubric`: vinculada ao conteúdo dessa nova preparação.
3. `SemanticReview`: vinculada à sugestão produzida na etapa anterior.

Cada etapa permite uma chamada `gpt-4.1`, com 10.000 tokens de saída, `store=false`
e reserva de US$ 0,28. A janela exige saldo para US$ 0,84 e três chamadas dentro
dos tetos existentes. Não altera nenhum teto, modelo ou política de aprovação.
As reservas não representam faturamento real.

A autorização é acrescentada como `incident_126_authorized`, sob o lock e a
comparação de hashes já existentes. O replay valida o evento antes da gravação.
As reservas, respostas e validações seguintes reutilizam o ensaio sequencial
existente, com o mesmo identificador de autorização. O histórico anterior fica
intacto; o estado geral continua `halted`, inclusive após sucesso.

`STOP`, erro de transporte, HTTP, recusa, resposta incompleta, saída inválida,
mudança de enunciado/código ou tentativa fora da sequência bloqueiam as chamadas.
Não há retry, fallback, reembolso de reserva ou restauração de permissão ao
reiniciar. Uma interrupção após autorização, mesmo antes da primeira chamada,
não permite repetir esta autorização. Um processo encerrado entre reserva e
resposta mantém a reserva consumida. A retomada exigirá outra análise e decisão
explícita; este patch não implementa renovação de janela.

## Procedimento exato — execução LIVE somente após autorização posterior

1. Encerrar previamente qualquer processo que use este armazenamento. Preservar
   os backups existentes. Não remover `STOP` como parte de uma tentativa automática.
   Trabalhar no mesmo worktree e branch. Não editar a questão durante a janela.
2. Gerar evidência atual, sem servidor, credenciais ou rede:

   ```sh
   cd ~/Documents/confia-teacher-direct-dec10
   .venv/bin/python scripts/plan_live_126_recovery.py > /tmp/confia-live-126-plan.json
   cat /tmp/confia-live-126-plan.json
   ```

   Conferir a questão, a preparação de origem, os hashes e o limite de três chamadas.
   No estado investigado: revisão 17, ledger
   `2b0f36c1f7f40d3c467e9ad589feaa5c86beedf1a34d25aa24b23eb61ff6643b`, parada
   `30445ec7b04b922258d91b380794c2d48de066fa319b050cce32d2ddde79ddb1`.
   Se houver divergência, parar e revisar; não substituir hashes para forçar aceitação.
3. Obter autorização humana para esse plano, reconhecendo que a causa continua
   indeterminada. **Somente depois**, com a chave já configurada no ambiente local:

   ```sh
   .venv/bin/python scripts/run_teacher_direct_live.py \
     --serve --port 8890 \
     --authorize-incident-126 /tmp/confia-live-126-plan.json
   ```

   O comando verifica novamente a evidência, recusa outras flags de autorização
   e uma porta ocupada. Não faz chamadas ao provider na inicialização. A permissão
   consumida pertence apenas a esse processo; não reiniciar para tentar renová-la.
4. Entrar com a conta docente existente e abrir:
   `http://127.0.0.1:8890/tme?view=new&mode=dynamic&problem_id=dyn_a7302d5b81ff45fe8ff3deba86efed90`.
   Conferir o enunciado sem editar título, texto ou pontuação. No percurso direto,
   clicar **uma vez** em **Sugerir rubrica com IA**. Esse botão existente encadeia
   nova preparação, sugestão e revisão, todas abrangidas pelo consentimento acima.
   Se for usada a tela com etapas separadas, executar **Gerar nova preparação**,
   conferir seu resultado e então solicitar a sugestão uma única vez.
5. Esperar uma nova preparação V5 e uma rubrica `DRAFT_AI` no estado atual.
   A V1 continua `SUPERSEDED`. Examinar os avisos e o resultado matemático.
   A recuperação não aprova rubricas nem autoriza correções subsequentes.
   Qualquer aprovação docente é uma decisão separada pelos controles existentes.
6. Em falha, não clicar novamente nem reiniciar para repetir. Encerrar o servidor
   e inspecionar a trilha, sem editar arquivos operacionais:

   ```sh
   .venv/bin/python scripts/diagnose_dynamic_live.py
   ```

   Em sucesso, o diagnóstico também continua `interrompido`: o ensaio terá três
   chamadas consumidas e estará encerrado. O resultado pode ser revisado, mas a
   retomada geral do LIVE depende de decisão posterior fora desta recuperação.

## Arquivos e verificação

- `scripts/run_teacher_direct_live.py`: elegibilidade, plano, replay e autorização
  exclusiva do incidente; vínculo entre etapas e CLI. Reutiliza o gate existente.
- `scripts/plan_live_126_recovery.py`: emissão de evidência somente leitura.
- `tests/test_live_126_recovery.py`: histórico inteiramente sintético e SDK/provider
  reais sobre `httpx.MockTransport`, com conexões de rede proibidas. Exercita sucesso,
  falhas nas três etapas, autorização válida/inválida, mudanças de estado,
  interrupção, reinício, reserva sem resposta e preservação das versões.
- Este documento: achados, limites e procedimento para autorização posterior.

Nenhum arquivo de SPECIALIZED, interface docente, autenticação, provider ou
armazenamento foi modificado. Testes de regressão abrangem esses caminhos e as
autorizações anteriores. Os testes usam diretórios temporários; o planejamento
do incidente real é apenas leitura. Não houve chamada real à OpenAI, servidor
LIVE, commit, push, merge, reset ou criação de worktree.

Resultado final: **430 testes aprovados em 85,97 segundos**. Comando executado:

```sh
.venv/bin/python -m pytest -q \
  tests/test_live_126_recovery.py \
  tests/test_teacher_direct_rubric_trial.py \
  tests/test_teacher_operational_live.py \
  tests/test_teacher_direct_live_launcher.py \
  tests/test_dynamic_draft_live.py \
  tests/test_diagnose_dynamic_live.py \
  tests/test_secondary_live_contract.py \
  tests/test_core_auth.py \
  tests/test_dynamic_dy1.py \
  tests/test_dynamic_dy2.py \
  tests/test_dynamic_preparation_selection.py \
  tests/test_dynamic_preparation_provider_draft.py \
  tests/test_diagnose_specialized_live.py \
  tests/test_teacher_semantic_p5_trial.py \
  tests/test_teacher_direct.py \
  tests/test_dynamic_teacher_simplified.py
```

`git diff --check` aprovado. Verificação final por hash confirmou o ledger
original intacto e a cadeia DYNAMIC ainda na revisão 17, com digest
`b219b2cfef49f2bf79ec94b7b2920c820d70879d28adad8c4ed61c0f2b8c56b8`.
HEAD permaneceu em `e5b27459be29822b86e9904372e2b825700b6a48`.
