# ConfIA — referência única para 10/12/2026

Este é o procedimento vigente deste worktree. Substitui, para a reunião, os comandos antigos que iniciam bases `teacher-direct-demo`, pilotos ou `uvicorn` sem a configuração docente. A validação com provedor real permanece incompleta.

## Abrir a plataforma

```sh
~/Documents/confia-teacher-direct-dec10/scripts/start_confia_reference.sh
```

Abra **http://127.0.0.1:8890/**. O processo fica no terminal; use `Ctrl+C` para encerrá-lo normalmente. Se a porta estiver ocupada, identifique o processo e encerre o servidor anterior antes de iniciar este. Não escolha outra base para resolver conflito de porta.

- Login existente: **USUARIO_DOCENTE_LOCAL**. Use a senha já cadastrada; ela permanece somente em `artifacts/teacher-direct-live-dec10/local-login.json`, com acesso local restrito. O launcher não imprime a senha nem cria contas.
- Origem constante: `127.0.0.1:8890`, sem alternar com `localhost`. A sessão existente dura oito horas e persiste ao trocar de modo, recarregar páginas e reiniciar o backend. Expiração ou logout exigem novo login, nunca recadastro.
- Backend e frontend existentes, um processo. O script usa o Python já instalado em `../confia-lean-auditor/.venv/bin/python`, quando disponível; os módulos e dados são deste worktree. Não instala dependências nem troca de checkout.
- **IA desligada por padrão.** Credenciais e flags herdadas são removidas; os transportes HTTP externos ficam bloqueados. Pareceres simulados só existem nos testes temporários. O ambiente docente não simula uma correção real.

## Versão e armazenamento

Worktree: `~/Documents/confia-teacher-direct-dec10`.
Branch: `codex/teacher-direct-dec10`.
Base Git: `7b716af0956556b2b342b3fdc6b31b0550d22d45`, acrescida de todas as alterações locais preservadas e da estabilização descrita no relatório. Não houve commit.

A identificação do conteúdo final está em `artifacts/stabilization-dec10/source-manifest.json` e `reference-status.json`. Para consultar identidade, fingerprint e gate sem inferência:

```sh
cd ~/Documents/confia-teacher-direct-dec10
python3 scripts/check_confia_reference.py
```

Base persistente única: `artifacts/teacher-direct-live-dec10`. O launcher fixa `CONFIA_{NOME}_DIR` para as subpastas correspondentes:

| Nome | Pasta |
|---|---|
| AUTH | auth |
| INSTITUTIONAL | institutional |
| TME_CASES / TME_EXAMS | tme_cases / tme_exams |
| DYNAMIC | dynamic |
| SUBMISSIONS / SUBMISSION_AUDITS | submissions / submission_audits |
| ASSESSMENTS / ASSESSMENT_PARTICIPANTS | assessments / assessment_participants |
| TEACHER_DECISIONS / SELF_STUDY | teacher_decisions / self_study |

Identidade preservada: `usr_bcefb4fc9cdb4179bafc39044206aeca`, tenant `demo-live`. Foram encontrados e lidos 19 casos SPECIALIZED e 4 DYNAMIC desse docente. As mesmas rotas de históricos continuam disponíveis ao alternar os modos.

Sem essas variáveis, os stores usam `runtime/*`; essa era a origem da separação. O conteúdo de `runtime` e das outras bases permanece no lugar. Ele **não foi mesclado, transferido nem reassociado** a `USUARIO_DOCENTE_LOCAL`. A inicialização de referência deixa de alternar entre essas bases.

## Uso e significado da nota

Na home, escolha **Avaliação estruturada** ou **Avaliação personalizada**. SPECIALIZED mantém motor matemático, Semantic B, PautaEngine, pautas TME/ITA e verificações Lean seletivas. DYNAMIC mantém rubrica aprovada, Grader, Reviewer, Reconciliation e decisão docente. A preparação `draft-v1` permanece experimental: não é ativada por ambiente herdado nem pelo comando padrão.

Uma correção funcionalmente concluída entrega nota numérica, pontos por critério, evidências e justificativas. No DYNAMIC, a conclusão do percurso também exige reconciliação com nota. Sem certificação Lean, julgamentos semânticos fundamentados podem sustentar pontuação pela rubrica existente.

Falha técnica, provedor desligado, gate ou orçamento insuficiente não significam erro do aluno. O relatório identifica **correção não concluída** e não promove pontos parciais a nota final. O campo histórico `AuditRun.status=COMPLETED` significa que o registro técnico da análise foi produzido; ele não certifica conclusão matemática. A apresentação distingue esses estados sem regravar auditorias antigas.

Para item isolado, a nota é a do item. No P5(a), **6/6** não é convertido em 6/20 nem em nota da questão inteira. A decisão docente pode confirmar ou ajustar a sugestão; o ajuste exige justificativa e preserva a sugestão original.

Recuperação: conserve a solução e a auditoria incompleta, resolva a causa, confira autorização e gate e solicite explicitamente nova análise no histórico. A nova execução usa outra chave; uma resposta HTTP perdida conserva a chave anterior para evitar duplicação. No DYNAMIC, revisão independente e reconciliação possuem seus controles existentes de retomada. Nenhum retry pago é automático.

## Testes offline reproduzíveis

```sh
cd ~/Documents/confia-teacher-direct-dec10
../confia-lean-auditor/.venv/bin/python scripts/testing/run_dec10_offline.py tests/test_dec10_reference_acceptance.py tests/test_reference_launcher.py -q -ra
node --test tests/js/test_*.cjs
```

O runner remove credenciais, configura stores temporários e bloqueia conexões externas no processo Python. As contas sintéticas dessas fixtures ficam fora da base docente. Não há quarta conta real.

A fixture P5(a) é a resolução usada no ensaio, preservada em `tests/fixtures/dec10_p5a_structural.txt`, SHA-256 `a690ce83ec70957e2d655e0507e0c83d3436811ba2b6716c28f7683c836904c4`. Pareceres identificados como `SIMULATED_OFFLINE` sustentam:

| Critério da pauta existente | Pontos | Justificação testada |
|---|---:|---|
| Decomposição candidata | 2 | 3 + 3 + 3 + 2 = 11 |
| Produto | 1 | 3 × 3 × 3 × 2 = 54 |
| Maximalidade estrutural | 3 | Eliminar 1; reduzir n ≥ 5; trocar 4 por 2+2; trocar três 2 por dois 3; concluir a única forma reduzida de soma 11 |

Enumeração e argumento estrutural são alternativas. O teste conserva **6/6** se a enumeração retorna `not_met`, `review` ou falha técnica, desde que a via estrutural esteja fundamentada. Falha na obrigação estrutural necessária deixa a correção não concluída; a recuperação explícita posterior preserva o histórico.

## Autorização posterior de teste real

**Nenhuma inferência real foi executada nesta estabilização.** Estado observado: 120 chamadas de limite acumulado 140; US$ 34,76 reservados de US$ 35,00; saldo de reserva US$ 0,24. O gate está interrompido em `semantic_trial_complete`. Uma chamada semântica reserva US$ 0,29; uma de preparação reserva US$ 0,28. Portanto o saldo atual não comporta nenhuma delas. São reservas operacionais do projeto, não uma leitura de faturamento do provedor.

O percurso atual da resolução P5(a) consulta quatro obrigações: candidata, produto, enumeração e maximalidade estrutural. O ensaio anterior autorizou somente três. As primeiras três possuem parecer; a estrutural terminou com erro de conexão. A correção LIVE não está validada.

Procedimento obrigatório para uma rodada futura:

1. Consultar novamente `check_confia_reference.py`; registrar fingerprint, hashes atuais do ledger/halt, fonte, caso, modelo e saldo. Não reutilizar hashes antigos.
2. Obter autorização explícita para escopo, modelo, número máximo de chamadas e reserva acumulada. Uma repetição completa deste percurso exige até quatro pareceres, reserva de US$ 1,16; com o acumulado observado, o teto teria de ser pelo menos US$ 35,92. **Isso não está autorizado.**
3. O gate atual não reabre uma janela encerrada em `semantic_trial_complete` nem oferece uma janela P5 de quatro chamadas. É pendência operacional para a rodada autorizada: uma nova janela compatível deve ser implementada/revisada e testada offline, com consentimento específico, preservando o ledger. Não remover halt/STOP, não criar ledger novo e não usar o SDK fora do gate.
4. Somente após essas condições, configurar a chave localmente e iniciar pelo mesmo comando com `--live` e os argumentos da nova autorização revisada. O seletor `--live` não libera halt nem aumenta orçamento. Não há comando liberado para completar o teste real no estado atual.
5. Executar uma nova análise explícita da mesma solução aceita; verificar 2+1+3, evidências e 6/6, mantendo a auditoria anterior. Conferir ledger, reserva e interrupção ao final. Só depois de resposta real completa e resultado verificado será possível declarar esse caso validado com o provedor real.

## Preservação e pendências

Snapshot privado: `artifacts/stabilization-dec10/snapshot-before/`, com `worktree.tar`, `inventory.json`, `git-status.bin` e `verification.json`. Não publicar esse arquivo: ele inclui a cópia local de dados e credenciais necessária à recuperação. Não restaurar automaticamente sobre a base atual.

Os HTMLs, CSSs, fontes e motores foram verificados por hash contra o snapshot. A inspeção visual no navegador não pôde ser concluída: host indisponível e permissão de acesso nativo ausente. O relatório distingue testes de DOM/HTTP de inspeção visual. Consulte [o relatório de estabilização](../audits/CONFIA_STABILIZATION_10DEZ2026.md) para resultados, falhas iniciais e limites da entrega.
