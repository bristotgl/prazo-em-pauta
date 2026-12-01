# Plano de implementação do MVP do Prazo em Pauta

Implemente as features na ordem abaixo. Cada item pode virar uma tarefa própria e ser marcado como concluído depois da validação dos critérios de aceite. O [documento de requisitos](REQUISITOS.md) define o escopo e reúne as questões a confirmar com a Defensoria.

## Ordem de entrega

- [x] F01 Base do projeto e ambiente local
- [x] F02 Cadastro, login e conta pessoal
- [x] F03 Criação e acesso a organizações
- [x] F04 Convites e gestão de membros
- [x] F05 Cadastro e edição de ofícios e recursos
- [x] F06 Indicadores de situação e prazo
- [x] F07 Tabela, busca, filtros e paginação
- [x] F08 Painel de pendências
- [x] F09 Visualizações salvas
- [x] F10 Exportação em CSV
- [x] F11 Atribuição de responsáveis
- [x] F12 Refinamento visual e usabilidade
- [ ] F13 Demonstração hospedada

## F01 Base do projeto e ambiente local

**Requisitos**

- Iniciar uma aplicação em Python 3.13 e Django 5.2 LTS com PostgreSQL e migrações versionadas. Usar templates do Django e Bootstrap. Aplicar HTMX onde ajudar a atualizar partes da página, como na busca e na paginação.
- Preparar o ambiente local com Docker Compose, modelo de configuração sem credenciais e instruções para iniciar a aplicação, migrar o banco e executar as verificações.
- Configurar a interface em português do Brasil e o fuso do piloto em `America/Sao_Paulo`. Manter a configuração de hospedagem e os segredos fora do código-fonte.

**Aceite**

- A partir de um clone novo, é possível iniciar a aplicação, criar o esquema em PostgreSQL e acessar a página inicial seguindo as instruções do projeto.

## F02 Cadastro, login e conta pessoal

Depende de F01.

**Requisitos**

- Usar `django-allauth` para cadastro, login, logout, confirmação de e-mail e recuperação de senha. Enviar mensagens por SMTP no ambiente hospedado e viabilizar a conferência dos e-mails em desenvolvimento.
- Armazenar senhas com o Argon2id do Django e atualizar hashes PBKDF2 anteriores no próximo login bem-sucedido.
- Exigir confirmação do endereço de e-mail antes de criar ou ingressar em uma organização.
- Na tela **Minha conta**, mostrar o e-mail e permitir a alteração do nome de exibição. O menu da conta oferece a opção de sair.

**Aceite**

- Uma pessoa cria a conta, confirma o e-mail, entra, edita o nome, sai e consegue recuperar a senha. Uma conta sem confirmação fica sem acesso às funcionalidades das organizações.

## F03 Criação e acesso a organizações

Depende de F02.

**Requisitos**

- Mostrar a tela de entrada na organização para contas sem vínculo. Criar uma organização pelo nome e registrar a pessoa criadora como administradora na mesma operação. Oferecer **Criar organização** também no menu da conta.
- Modelar o vínculo entre conta e organização com os papéis `Membro` e `Administrador`. Uma conta pode ter vínculos em várias organizações e papéis diferentes em cada uma.
- Mostrar o nome da organização ativa no cabeçalho. Exibir o seletor quando a conta tiver mais de uma organização.
- Centralizar a verificação de vínculo e papel no servidor para que as próximas features reutilizem a mesma regra em cada consulta e alteração.

**Aceite**

- Uma pessoa cria uma organização e entra como administradora. Ao alternar entre duas organizações às quais pertence, o contexto da aplicação muda. Uma conta sem vínculo ativo fica sem acesso à organização.

## F04 Convites e gestão de membros

Depende de F03.

**Requisitos**

- Criar a tela **Membros e convites** para administradores da organização ativa. Permitir convidar por e-mail, ver convites pendentes, cancelar ou emitir novo convite, alterar perfis e revogar acessos.
- Usar convites de uso único, com expiração. Manter o fluxo do convite durante o login ou cadastro e aceitar somente com o endereço convidado confirmado. O aceite cria o vínculo sem duplicá-lo.
- Permitir que somente outro administrador da mesma organização altere o perfil de um administrador ou revogue seu acesso. Preservar ao menos um administrador e aplicar revogações na próxima operação da pessoa, inclusive com uma página aberta.

**Aceite**

- Uma pessoa com conta e outra sem conta conseguem aceitar convites válidos. Convites usados, expirados ou cancelados e tentativas com e-mail diferente ficam sem efeito.
- Um membro fica sem acesso às ações administrativas. A remoção ou reclassificação do último administrador é bloqueada. O acesso revogado para de funcionar na próxima operação.

## F05 Cadastro e edição de ofícios e recursos

Depende de F03. Usar os vínculos criados em F04 para validar a colaboração entre membros.

**Requisitos**

- Criar o detalhe e o formulário de cadastro e edição para membros e administradores. Exigir tipo e número do documento, destinatário e data de envio. Permitir incluir tipo e número da Notícia de Fato ou PAC, data-limite, data da resposta e observação curta.
- Tratar cada combinação de documento e destinatário acompanhado como uma entrada independente. Permitir vários documentos para o mesmo procedimento.
- Iniciar em `Aguardando resposta`. Permitir alterações manuais para `Respondido`, `Concluído`, `Encerrado sem resposta` e `Cancelado`. Manter entradas encerradas disponíveis para consulta.
- Registrar autor e data da criação e da última alteração. Nas mudanças de data-limite, guardar valor anterior, novo valor, autor, horário e justificativa opcional. Gravar o registro e seu histórico de prazo em conjunto.
- Detectar versão desatualizada ao salvar uma edição. Mostrar aviso e permitir que a pessoa revise a versão mais recente antes de reaplicar as mudanças.

**Aceite**

- Dois membros podem consultar e atualizar o mesmo ofício. Registrar a resposta de uma secretaria mantém em aberto a entrada do mesmo ofício para outra secretaria.
- Uma prorrogação preserva a data anterior. Uma edição concorrente recebe aviso e preserva a versão mais recente. Uma conta de outra organização fica sem acesso ao detalhe e à edição, inclusive por link direto.

## F06 Indicadores de situação e prazo

Depende de F05.

**Requisitos**

- Calcular o indicador de prazo para registros `Aguardando resposta`, em dias corridos a partir da data local. A data-limite vale até o fim do dia. Exibir `Prazo a definir`, `Faltam X dias`, `Vence hoje` ou `Vencido há X dias` conforme o caso.
- Implementar uma regra de prazo reutilizável pela tabela, pelos filtros e pelo painel. A passagem do tempo atualiza o indicador e mantém a situação escolhida pela equipe.
- Exibir no detalhe e reutilizar na tabela o rótulo completo da situação, um ícone e uma cor. Usar azul e relógio para `Aguardando resposta`, roxo e balão para `Respondido`, verde e marca de confirmação para `Concluído`, cinza e arquivamento para `Encerrado sem resposta` e cinza e círculo barrado para `Cancelado`.
- Destacar em vermelho os vencidos e em âmbar os vencimentos de hoje e dos próximos sete dias. Manter texto legível, contraste suficiente e os destaques restritos às células correspondentes.

**Aceite**

- Na virada do dia, `Vence hoje` passa a `Vencido há 1 dia` para um registro em espera. Uma entrada vencida pode mostrar simultaneamente `Aguardando resposta` e `Vencido há 3 dias`. Os dois rótulos permanecem compreensíveis sem cor.
- Ao marcar um registro como `Respondido`, o indicador de pendência de resposta deixa de ser exibido e o registro permanece em acompanhamento.

## F07 Tabela, busca, filtros e paginação

Depende de F05 e F06.

**Requisitos**

- Montar a tela **Prazos** com as colunas documento, procedimento, destinatário, data de envio, data-limite, prazo e situação. Incluir acesso ao detalhe pelo número do documento e ação de novo registro.
- Abrir em **Em acompanhamento**, com registros que aguardam resposta ordenados pela data-limite mais antiga, seguidos dos que estão sem prazo e dos respondidos. Permitir consultar encerrados.
- Buscar por número do documento ou do procedimento, filtrar por destinatário, prazo e situação e oferecer ordenação. Preservar os filtros quando a pessoa abre um detalhe e retorna à tabela.
- Aplicar busca, filtros e ordenação no servidor antes da paginação. Exibir 25 registros por página, com opção de 50, intervalo, total e controles **Anterior** e **Próxima**. Voltar à primeira página ao mudar busca, filtros, ordenação ou tamanho da página.
- Exibir **Novo registro** quando a organização está sem registros e **Limpar filtros** quando a busca ou os filtros deixam a tabela sem resultados.

**Aceite**

- Com 137 resultados filtrados e tamanho de 25, a segunda página mostra `26–50 de 137`. Alterar a busca volta à primeira página. Listagem, busca e totais ficam restritos à organização ativa.
- É possível localizar uma entrada encerrada e voltar de um detalhe com os filtros anteriores.

## F08 Painel de pendências

Depende de F06 e F07.

**Requisitos**

- Exibir acima da tabela o total **Em acompanhamento**, que inclui `Aguardando resposta` e `Respondido`.
- Exibir quatro indicadores entre os registros `Aguardando resposta`, conforme a data-limite. **Vencidos** cobre datas anteriores a hoje. **Vencem hoje** cobre a data atual. **Próximos 7 dias** cobre de amanhã até o sétimo dia após hoje, inclusive. **Prazo a definir** cobre datas pendentes.
- Manter as contagens da organização ativa quando a tabela estiver filtrada. Ao clicar em um indicador, substituir a busca e os filtros atuais pelos do indicador e abrir a primeira página.

**Aceite**

- Ao clicar em **Vencidos** com a tabela filtrada por destinatário, ela abre na primeira página com o mesmo total do indicador. Um item marcado como `Respondido` sai dos indicadores de prazo e continua no total em acompanhamento.
- Um prazo para o sétimo dia após hoje entra em **Próximos 7 dias**. Um prazo para o oitavo dia fica fora dessa contagem.

## F09 Visualizações salvas

Depende de F07.

**Requisitos**

- Salvar filtros e ordenação da tabela com um nome. Permitir aplicar, atualizar, renomear e excluir a visualização na própria tela **Prazos**.
- Vincular a visualização à conta que a criou e à organização em que foi criada. Manter **Em acompanhamento** como abertura padrão.
- Aplicar os filtros aos registros atuais e voltar à primeira página. Recalcular filtros relativos, como **Próximos 7 dias**, a partir da data da consulta.

**Aceite**

- A pessoa pode reabrir e editar uma visualização em outro dia. Os resultados refletem a data e os dados atuais. Outra conta da mesma organização e a própria conta em outra organização ficam sem acesso à visualização.

## F10 Exportação em CSV

Depende de F07.

**Requisitos**

- Permitir que membros e administradores exportem a consulta atual da tabela. Reaproveitar as regras de acesso, busca, filtros e ordenação e incluir todos os resultados da consulta, em todas as páginas.
- Identificar as colunas no cabeçalho do CSV e preservar acentos e números de documentos no arquivo exportado.

**Aceite**

- Uma consulta com 137 resultados exporta os 137 registros, inclusive se a pessoa está na segunda página. O arquivo contém apenas linhas autorizadas da organização ativa.

## F11 Atribuição de responsáveis

Depende de F04, F05, F07, F09 e F10.

**Requisitos**

- Permitir que membros e administradores atribuam, troquem ou removam o **Responsável** pelo cadastro e pela edição. A atribuição é opcional e aceita somente pessoas com vínculo ativo na organização do registro.
- Exibir o responsável na tabela, no detalhe e no CSV. Continuar permitindo a consulta e edição pelos membros da organização segundo as permissões existentes.
- Permitir filtrar por uma pessoa, por **Meus registros** ou por **Sem responsável**. Incluir esse filtro nas visualizações salvas e na exportação e preservar o panorama geral do painel.
- Manter os registros existentes como **Sem responsável** até uma atribuição. Ao revogar um vínculo, limpar suas atribuições na mesma operação, preservando os registros e os prazos.

**Aceite**

- Uma pessoa atribui um ofício a um colega da organização. O colega o encontra em **Meus registros**, e o nome aparece no detalhe e no CSV. Uma conta de outra organização fica fora do seletor e o servidor bloqueia essa atribuição.
- A revogação remove a atribuição e mantém o ofício disponível para redistribuição. Uma edição aberta antes da revogação recebe o aviso de versão desatualizada.

## F12 Refinamento visual e usabilidade

Depende de F01 a F11. A tela **Prazos** é a referência para aplicar o padrão visual às demais telas do MVP.

### Padrão visual

- Usar `#9dc44d` na marca e nas ações principais, com texto escuro `#18230e` sobre esse verde (contraste de 8,12:1). Usar fundo neutro claro, superfícies brancas, bordas discretas e um verde mais escuro para links e foco sobre fundos claros.
- Usar o vermelho institucional `#cb2229` nas bordas dos indicadores de prazo vencido e dos erros, e nas ações destrutivas. Usar texto vermelho escuro sobre os fundos vermelhos claros.
- Definir no tema compartilhado a escala de títulos, os espaçamentos e os estados de botões, links, campos, etiquetas e mensagens. Usar largura mais ampla para consultas com tabelas e largura contida para formulários, com margens alinhadas em cada tela.
- Dar maior peso à ação principal de cada tela. Usar botões secundários para ações de apoio e tratamento distinto para ações destrutivas. Usar cores semânticas consistentes entre o painel, a tabela e o detalhe. Situação e prazo têm rótulos explícitos, com ícones complementares quando ajudarem na leitura.

### Cabeçalho e navegação

- Dar à marca **Prazo em Pauta** o maior destaque tipográfico do cabeçalho. Agrupar o nome ativo e a etiqueta neutra **Membro** ou **Administrador** sob o rótulo **Organização**. Manter o menu **Conta** à direita.
- Com várias organizações, o bloco abre o seletor e identifica a organização atual. Com uma só, o nome leva a **Prazos**. Ao trocar, atualizar juntos o nome e o papel. Em telas estreitas, acomodar o bloco em uma segunda linha e permitir a quebra de nomes longos.

### Organização das telas

| Tela | Requisitos |
| --- | --- |
| **Prazos** | Destacar **Novo registro**. Tratar **Exportar CSV** e **Membros e convites** como ações secundárias. Manter os atalhos do painel em um resumo compacto acima da consulta. Aproximar visualizações salvas, filtros e tabela, com bordas e larguras alinhadas. |
| **Consulta de registros** | Manter **Busca** e **Situação** visíveis. Agrupar **Destinatário**, **Prazo** e **Responsável** em **Mais filtros**, com indicação quando estiverem em uso. Posicionar **Ordenar por** perto dos resultados e **Registros por página** junto à paginação. Atualizar a consulta ao mudar uma opção, inclusive a visualização salva, e oferecer envio manual sem JavaScript. Preservar a consulta ao abrir um registro e retornar. |
| **Tabela de prazos** | Destacar o documento como link. Alinhar texto à esquerda, formatar datas de modo uniforme e centralizar os títulos e as células de **Prazo** e **Situação**. Usar espaçamento igual nas etiquetas e permitir a quebra de rótulos como **Encerrado sem resposta**. Distinguir uma organização sem registros de uma consulta sem resultados, com ações para cadastrar ou limpar filtros, respectivamente. |
| **Detalhe, cadastro e edição** | Priorizar a identificação do documento, o destinatário, a situação e a data-limite. Agrupar campos de identificação e de acompanhamento. Oferecer calendário com o tema do site e digitação de datas em `DD/MM/AAAA`, com os campos nativos disponíveis sem JavaScript. Colocar o histórico do prazo depois dos dados atuais. Diferenciar **Versão atual** e **Suas alterações** quando houver conflito de edição. |
| **Entrada, conta e acesso à organização** | Aplicar o mesmo layout compacto ao login, cadastro, recuperação de senha, confirmação de e-mail, perfil, criação de organização e aceite de convite. Destacar a ação que resolve cada etapa e indicar o caminho de volta em telas de acesso ou convite indisponível. |
| **Membros e convites** | Organizar **Convidar pessoa**, **Membros** e **Convites** em seções distintas. Manter ações junto à pessoa ou ao e-mail correspondente, identificar a própria conta e diferenciar **Revogar acesso** de **Salvar** o perfil. |

### Responsividade e acessibilidade

- Empilhar controles quando o espaço for insuficiente. Manter a rolagem horizontal dentro das tabelas que precisam dela, com contêiner identificado e acessível por teclado. Permitir a quebra de nomes, e-mails e rótulos longos. [Refluxo de conteúdo](https://www.w3.org/WAI/WCAG22/Understanding/reflow.html).
- Garantir contraste de pelo menos 4,5:1 para texto normal, foco visível e ordem de tabulação coerente com a leitura. Usar rótulos visíveis nos campos, indicar os de preenchimento obrigatório e associar instruções e mensagens de erro aos respectivos controles. [Contraste mínimo](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html), [foco visível](https://www.w3.org/WAI/WCAG22/Understanding/focus-visible.html), [rótulos e instruções](https://www.w3.org/WAI/WCAG22/Understanding/labels-or-instructions.html) e [uso de cores](https://www.w3.org/WAI/WCAG22/Understanding/use-of-color.html).

### Critérios de aceite

- Revisar as telas com dados fictícios a 360, 768 e 1440 pixels, além de verificar o refluxo a 320 pixels CSS. Conferir nomes e e-mails longos, etiquetas centralizadas e legíveis e ausência de rolagem horizontal da página.
- Navegar por teclado pelo cabeçalho, seletor de organizações, menu **Conta**, filtros, visualizações salvas, tabela, paginação e formulários. Identificar o foco, os filtros ativos e as mensagens de erro e confirmação ao executar os fluxos.
- Trocar entre organizações em que a conta tem papéis diferentes e conferir o nome, a etiqueta de papel e a disponibilidade de **Membros e convites**. Conferir a apresentação da própria conta e as ações disponíveis para outros membros.
- Validar busca, filtros, visualizações salvas, ordenação, paginação, cadastro, edição, atribuição e exportação. Incluir estados sem registros e sem resultados, erro de campo, conflito de edição e convite indisponível.

### Validação da entrega

As telas e os estados de erro foram conferidos no Chrome a 320, 360, 768 e 1440 pixels com dados fictícios. A validação incluiu navegação por teclado, troca de organização, calendário e atualização dos filtros. O envio manual dos filtros e os campos nativos de data foram conferidos com JavaScript desativado. Os 58 testes com PostgreSQL passaram no fechamento da F12.

## F13 Demonstração hospedada

Depende de F01 a F12.

**Requisitos**

- Preparar a demonstração em servidor Linux com Docker Compose, Gunicorn e HTTPS via Caddy. Manter o banco persistente e as credenciais fora do repositório.
- Documentar instalação, variáveis necessárias, migrações e carga de exemplos. Definir a licença open-source para publicação do código.
- Preparar dados fictícios em duas organizações para demonstrar convites, separação de registros, mudanças de prazo e os indicadores da tabela.

**Aceite**

- A aplicação hospedada é acessível por HTTPS. Confirmação de e-mail, recuperação de senha e convites funcionam no ambiente publicado.
- O fluxo completo, da criação da organização à exportação, funciona com dados fictícios. Uma conta de outra organização fica sem acesso aos registros e à exportação fora do seu vínculo.

**Andamento**

A configuração e a carga de demonstração estão disponíveis no [guia de implantação](deploy/README.md). A validação local com Podman Compose confirmou HTTPS com a autoridade local do Caddy, SMTP de teste, isolamento entre organizações, exportação e restauração do PostgreSQL. Os 60 testes com PostgreSQL passaram. A publicação e o aceite no endereço público dependem de servidor, domínio e SMTP.

## F14 Exclusão de registros

Depende de F04, F05, F06 e F07.

**Requisitos**

- Permitir que administradores excluam registros da própria organização pela tela de detalhes. Exibir os dados atuais e pedir confirmação antes de remover definitivamente o registro e seu histórico de prazos.
- Impedir a exclusão por membros e entre organizações. Solicitar nova confirmação se o registro mudou durante a operação.
- Voltar à consulta de Prazos com os filtros anteriores após a exclusão.

**Aceite**

- Um administrador exclui um registro após confirmar. O registro deixa de aparecer na tabela, no painel e no CSV. Cancelar a confirmação mantém o registro.
- Uma tentativa sem permissão ou com confirmação desatualizada preserva o registro.

## Preparação para uso com dados reais

Antes de cadastrar dados reais, alinhar a hospedagem e a operação com a Defensoria, confirmar quem pode ver os registros de cada organização e testar a restauração de um backup. Validar com a equipe a necessidade de importação, os estados, o intervalo de próximos vencimentos e o fluxo dos recursos. Essas definições podem avançar em paralelo à demonstração.
