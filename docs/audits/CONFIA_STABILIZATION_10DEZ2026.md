# Estabilização da referência ConfIA — reunião de 10/12/2026

**Resultado:** referência docente consolidada no worktree solicitado, com inicialização offline segura, identidade/históricos preservados e aceitação numérica dos dois motores com providers simulados. **Correção real por GPT ainda não aprovada.**

Procedimento vigente: [CONFIA_REFERENCE_10DEZ2026.md](../demos/CONFIA_REFERENCE_10DEZ2026.md).

## Identidade da entrega

- Diretório: `~/Documents/confia-teacher-direct-dec10`.
- Branch: `codex/teacher-direct-dec10`.
- HEAD: `7b716af0956556b2b342b3fdc6b31b0550d22d45`, com alterações locais anteriores preservadas e incrementos desta estabilização. Sem commit, troca de branch/worktree, reset, limpeza, pull, merge, rebase, push ou tag.
- Versão de conteúdo: [source-manifest.json](../../artifacts/stabilization-dec10/source-manifest.json) e [reference-status.json](../../artifacts/stabilization-dec10/reference-status.json). O manifesto contém hashes de código, frontend, testes, pautas e problemas; não contém dados de autenticação.
- Fingerprint SHA-256 dos 875 arquivos de conteúdo executável/contratos/testes: `118a94b5c33d5c905f7effc3af3a568e190195de206014fc185f20bd7d30b259`.
- Armazenamento docente: `artifacts/teacher-direct-live-dec10` para os dois modos. Conta `USUARIO_DOCENTE_LOCAL`, identidade `usr_bcefb4fc9cdb4179bafc39044206aeca`, tenant `demo-live`. Nenhuma conta real criada.
- Serviço de referência: `http://127.0.0.1:8890/`, iniciado por `scripts/start_confia_reference.sh`, IA desligada. A senha não é impressa pelo launcher nem incluída no relatório.

## Snapshot anterior às alterações

Arquivo local privado: `artifacts/stabilization-dec10/snapshot-before/worktree.tar`.

- 123.108 entradas; **118.328 arquivos verificados** pelo conteúdo do arquivo tar contra o inventário SHA-256.
- Inclui modificados, não rastreados, dados ignorados pelo Git e dependências `.lake`.
- SHA-256 do tar: `368d852c192f65ab4bc2d72e467bedb1bc8c69240657e6b4eed82c193a8a7aa8`.
- SHA-256 de `inventory.json`: `16f876171472b9cad8fbb8f18a4738145e3e985b719a5b96451509925ca44a9e`.
- `verification.json` registra diretório, branch, HEAD e verificação; `git-status.bin` conserva o estado inicial. Snapshot em diretório privado, arquivos restritos. Não publicar nem restaurar automaticamente sobre dados atuais.

O primeiro comando de snapshot encontrou incompatibilidade de `hashlib.file_digest` com o Python local e não alterou o worktree. A execução corrigida foi concluída e verificada antes da primeira edição.

## Alterações realizadas

1. O comando único usa o launcher/backend existentes em modo `--offline`, os mesmos stores e a mesma conta. Não exige chave de API, não herda toggles experimentais e bloqueia transporte HTTP externo. O caminho LIVE continua usando o gate existente.
2. O launcher deixa de criar conta quando faltam credenciais e valida a identidade existente. Iniciar o servidor não renova nem zera sessões. A senha deixou de aparecer no stdout também no caminho LIVE.
3. Os relatórios identificam correção não concluída quando falta nota; falha operacional não aparece como erro matemático do aluno. SPECIALIZED respeita o escopo do item; DYNAMIC distingue primeira análise de sugestão reconciliada.
4. A recuperação explícita utiliza a solução já salva e uma nova identidade de execução após resultado incompleto recebido. Resposta HTTP perdida mantém a identidade anterior. Não há retry automático nem mudança de gate.
5. Foram adicionados aceitação offline com a fonte exata do P5(a), prova de continuidade entre modos, teste de inicialização/identidade e consulta de versão/orçamento sem inferência.
6. Testes JavaScript antigos foram alinhados aos rótulos, seletores e contratos já aprovados. Não foram alterados HTML, CSS, fontes, pesos, pautas ou motores para fazer esses testes passar.

## Funcionalidades verificadas

| Percurso | Resultado e limite |
|---|---|
| P5(a), entrada direta → aceite → motor/PautaEngine → evidências → decisão → recarga | **6/6**, com decomposição 2, produto 1 e argumento estrutural 3; provider `SIMULATED_OFFLINE` |
| Alternativa à enumeração | Enumeração `not_met`, `review` ou indisponível não bloqueia a via estrutural completa; pauta inalterada |
| Falha necessária no P5(a) | Ausência do parecer estrutural não vira zero nem nota parcial final; retry explícito recupera 6/6 e conserva as duas auditorias |
| DYNAMIC com rubrica aprovada | **10/10**, critérios 6+4, Grader + Reviewer + Reconciliation e justificativas matemáticas simuladas; ausência de prova Lean não impede nota |
| Decisão docente | Confirmação ou ajuste persistidos, mantendo sugestão original; ajuste exige justificativa |
| Mesmo professor entre modos | Mesma identidade e cookie, sem recadastrar soluções; históricos recuperados após nova sessão de teste |
| Referência HTTP existente | Login `USUARIO_DOCENTE_LOCAL`, duas telas e home respondem 200; 19 casos SPECIALIZED + 4 DYNAMIC; todas as 46 rotas de históricos verificadas com sucesso |
| Persistência real do servidor | Cookie emitido uma vez continuou válido depois de encerrar e iniciar o backend; mesmos 23 casos |
| Gate atual | Cópia temporária do ledger real rejeitou o transporte simulado antes de qualquer envio; ledger original byte a byte preservado |
| Layout aprovado | 98 HTMLs/CSSs/fontes e demais ativos visuais comparados por hash: inalterados; inspeção visual ao vivo pendente |

O `COMPLETED` de recibos históricos de auditoria é preservado por compatibilidade/integridade. Ele não é usado como prova de que a matemática foi concluída: o relatório exige nota no escopo e, no DYNAMIC, reconciliação. Nenhuma auditoria antiga foi reescrita para ganhar nota.

## Testes e evidências

- Aceitação final: **9 aprovados** em [acceptance-final.log](../../artifacts/stabilization-dec10/acceptance-final.log). Inclui P5(a), falha/recuperação e DYNAMIC autenticado com confirmação/ajuste docente. Não usa GPT real.
- Inicialização/identidade: **4 aprovados** em [reference-launcher-tests.log](../../artifacts/stabilization-dec10/reference-launcher-tests.log).
- JavaScript completo: **740 aprovados, zero falhas, zero skips** em [javascript-final.log](../../artifacts/stabilization-dec10/javascript-final.log).
- Primeira bateria Python de gate, Semantic B/TME e integração DYNAMIC: **332 aprovados** em [python-initial.log](../../artifacts/stabilization-dec10/python-initial.log). Sobrepõe-se à bateria ampliada; os números não devem ser somados como testes distintos.
- Bateria Python ampliada: **1.936 aprovados, 1 skip, zero falhas**, em 758,30 s, incluindo DYNAMIC, autenticação, decisões docentes, lançadores/gates, Semantic B, pautas TME, políticas ITA, persistência e verificações Lean locais. Resultados em [python-relevant.log](../../artifacts/stabilization-dec10/python-relevant.log). O skip é `test_f2q5_original_text_regression`: falta o corpus sintético local `artifacts/evaluations/ita1000_v1_2/smoke_20261027_stage2/results/ITA2025F2Q5_S003_L04.json`. Esse caso não é declarado aprovado.
- O catálogo da seleção está em [python-selection.txt](../../artifacts/stabilization-dec10/python-selection.txt). Ele já inclui dois cenários DYNAMIC adicionados após a coleta da bateria ampliada; ambos foram executados e aprovados separadamente nos nove testes de aceitação final.
- Tentativa da suíte Python integral: interrompida após **139 aprovados**, para concentrar a execução na seleção relevante. [python-full.log](../../artifacts/stabilization-dec10/python-full.log) registra `KeyboardInterrupt`; não se declara suíte integral aprovada.
- `git diff --check` aprovado.
- Sintaxe Python/shell verificada; ambiente registrado em [environment.json](../../artifacts/stabilization-dec10/environment.json): Python 3.9.6, Node 24.15.0, Lean 4.28.0 e versões instaladas das dependências. Não houve instalação ou atualização de pacotes. A primeira tentativa de `py_compile` foi bloqueada ao gravar cache fora da área permitida; a verificação sintática sem gravação de cache passou.

As primeiras execuções de testes novos detectaram fixture de autenticação não importada, acesso ao nome incorreto de um campo de teste e uma colisão de identificador JavaScript introduzida durante a edição. Foram corrigidos e os testes afetados repetidos; os logs intermediários estão preservados. Não eram respostas de IA nem falhas de alunos.

A comparação JavaScript com os três arquivos de produção anteriores, lidos diretamente do snapshot por um preload de teste, reproduziu **721 aprovados e 17 falhas**. As mesmas 17 falhas existiam antes desta estabilização. Foram corrigidas nas expectativas/fixtures: nomenclatura nova, seletor com múltiplas classes, intervalo de pontos pendentes, itens do catálogo ausentes na fixture de captura, aviso de transcrição manual e tipografia já aprovada por escopo. As antigas expectativas de fontes globais contradiziam os estilos aprovados, que carregam as fontes e as aplicam nas telas docentes; não foi feita expansão visual para outras áreas. Evidência: [javascript-before.log](../../artifacts/stabilization-dec10/javascript-before.log).

## Preservação

[preservation.json](../../artifacts/stabilization-dec10/preservation.json) compara a entrega com o snapshot:

- **219 arquivos de motores/contratos inalterados**, incluindo rubricas/PautaEngine, Semantic B/políticas matemáticas, Lean, pautas TME/ITA e preparação DYNAMIC experimental.
- **98 ativos visuais inalterados**. Alterações funcionais nos JSs de relatório/reexecução preservam estilos, disposição, nomenclatura e tipografia aprovados.
- **1.150 arquivos de dados existentes verificados**. As únicas mudanças de conteúdo esperadas são `auth/sessions.json`, pelo login de teste autorizado, e `tme_cases/.home-summary.json`, índice derivado reconstruído pelo backend. Nenhuma conta, solução, auditoria, certificado ou ledger apagado, migrado ou regravado.
- A verificação ampliada cobriu também **3.134 arquivos preexistentes de todos os `artifacts/*` e `runtime/*`**, incluindo certificados e outras bases: nenhuma remoção e apenas as duas mudanças operacionais acima. Evidência em [all-existing-artifacts-preservation.json](../../artifacts/stabilization-dec10/all-existing-artifacts-preservation.json).
- Nenhuma inferência paga, aumento de orçamento ou autorização LIVE foi executada.

## Pendências para a reunião

1. **LIVE incompleto:** 120 chamadas, US$ 34,76 de reserva acumulada, teto US$ 35,00, saldo US$ 0,24. Gate encerrado em `semantic_trial_complete`; não há reserva suficiente para outra chamada. Ledger SHA-256 `bfea5cda5ee1817d7bbc31a544d7ac9c3c165f9a2a78d221e4b2656c936081e8`; halt SHA-256 `00dcd1a90573130f227517efd0ea05950f5ef0292aa3b86705eade2009df002d`.
2. **Janela anterior insuficiente para o percurso P5(a):** três pareceres permitidos para quatro obrigações consultadas. A auditoria real anterior possui candidata/produto atendidos, enumeração não atendida e falha operacional na estrutural. Completar/repetir exige nova autorização e janela compatível no gate, conforme o procedimento; nenhum limite foi contornado.
3. **Inspeção visual real pendente:** o host de navegador estava indisponível e o acesso nativo ao Chrome retornou falta de permissão. Testes de DOM, HTTP e hashes não substituem inspeção de renderização, console e teclado.
4. **Preparação DYNAMIC `draft-v1` continua experimental e opt-in.** Não foi promovida como validada nem ativada no servidor de referência.
5. **OCR automático no percurso direto não está integrado.** Imagem/PDF continua usando o fluxo existente de transcrição e confirmação docente; isso não é validação de leitura automática.

A aceitação offline demonstra a aplicação dos contratos e a pontuação dos percursos controlados. Não demonstra eficácia de GPT real nem encerra as pendências LIVE.
