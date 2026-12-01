# Controle de prazos da Defensoria Pública

Registro de decisões do MVP · 29 de novembro de 2026

## Objetivo do projeto

Centralizar os prazos de ofícios e recursos encaminhados a prefeituras, secretarias e outros órgãos. A equipe deve conseguir identificar quais respostas estão pendentes, quando vencem e quais registros já foram respondidos ou concluídos.

O projeto é uma iniciativa open-source, motivada por um pedido informal de uma pessoa da Defensoria. A primeira versão serve para demonstrar o fluxo e decidir com a equipe como o sistema pode ser adotado.

## Hospedagem do MVP

- O mantenedor do projeto hospeda uma aplicação web com suporte a múltiplas organizações. Os usuários acessam pelo navegador, sem instalação em cada computador.
- O código-fonte será público. As contas, credenciais e informações cadastradas ficam no ambiente de hospedagem, com acesso restrito.
- Chaves de API, chaves de assinatura, senhas do banco e credenciais de e-mail são fornecidas pela configuração privada de cada ambiente. O repositório publica apenas os nomes das variáveis e um modelo sem valores secretos.
- A demonstração usa dados fictícios. Antes de usar registros reais, é preciso alinhar com a Defensoria a hospedagem, o acesso, a manutenção e a recuperação dos dados.
- A pasta compartilhada pode receber exportações. Cada usuário acessa os registros pelo aplicativo web, que centraliza as leituras e gravações. Uma instalação na infraestrutura da Defensoria pode ser reavaliada após a demonstração.

## Contas, organizações e permissões

Todas as contas são individuais. Depois de confirmar o e-mail, a pessoa pode criar uma organização. Quem cria se torna administrador dela. Um convite permite entrar na organização diretamente com uma conta nova ou existente, desde que o e-mail da conta corresponda ao destinatário do convite.

As senhas de usuários são armazenadas como hashes Argon2id com salt aleatório por senha. A recuperação da conta usa um link temporário para escolher uma senha nova.

| Perfil | Permissões na organização |
| --- | --- |
| Membro | Consultar, cadastrar, editar e exportar os registros compartilhados. |
| Administrador | Tem as permissões de membro e pode convidar pessoas, revogar acessos, indicar outro administrador e excluir registros da própria organização. |

- Cada organização mantém ao menos um administrador. O papel é definido por organização, portanto a mesma pessoa pode ser administradora em uma e membro em outra.
- Somente outro administrador da mesma organização pode alterar o perfil de um administrador ou revogar seu acesso.
- Um convite é de uso único, expira em sete dias e pode ser cancelado antes do aceite. Para aceitá-lo, a pessoa precisa ter confirmado o endereço de e-mail convidado. Emitir um novo convite para o mesmo endereço substitui o link anterior.
- Uma conta pode participar de várias organizações. O seletor aparece quando há mais de uma disponível.
- O servidor verifica o vínculo e as permissões na organização em cada operação, incluindo abertura por link direto, busca, edição e exportação.
- A revogação de acesso vale na próxima operação, mesmo se a pessoa ainda estiver com a página aberta.
- Todos os membros da organização veem a mesma tabela e podem atribuir registros a membros da própria organização. A atribuição orienta a divisão do trabalho e mantém as permissões de consulta e edição da organização.

## Tabela de prazos

Cada linha representa uma resposta esperada de um destinatário. Se duas secretarias precisam responder ao mesmo ofício, cada uma tem sua própria entrada e seu próprio acompanhamento. Vários documentos podem apontar para o mesmo procedimento. Ofícios e recursos seguem o mesmo fluxo no MVP.

| Coluna | Conteúdo |
| --- | --- |
| Documento | Tipo e número do ofício ou recurso. O número abre o detalhe do registro. |
| Notícia de Fato / PAC | Tipo e número do procedimento vinculado, quando houver. |
| Destinatário | Órgão de quem se espera a resposta. |
| Responsável | Membro da organização indicado para acompanhar o registro. O campo é opcional. |
| Data de envio | Data preenchida pela equipe no cadastro. |
| Data-limite | Data vigente preenchida e atualizada pela equipe. Pode ficar pendente. |
| Prazo | Para registros `Aguardando resposta`, mostra `Faltam 3 dias`, `Vence hoje`, `Vencido há 8 dias` ou `Prazo a definir`. |
| Situação | Estado escolhido pela equipe. As opções iniciais são `Aguardando resposta`, `Respondido`, `Concluído`, `Encerrado sem resposta` e `Cancelado`. |

A tabela abre em **Em acompanhamento**. A ordenação inicial mostra primeiro os registros que aguardam resposta com a data-limite mais antiga, depois os que aguardam resposta com prazo a definir e, em seguida, os respondidos. A busca aceita o número do documento ou do procedimento. A equipe pode filtrar por destinatário, prazo, situação e responsável, consultar os registros encerrados e exportar os dados da organização em CSV. A proposta inicial para o filtro de próximos vencimentos é de sete dias, a validar com a equipe.

O filtro **Responsável** oferece uma pessoa da organização, **Meus registros** e **Sem responsável**. A revogação de um vínculo libera os registros atribuídos a essa pessoa para redistribuição. A tabela, o detalhe e o CSV mostram a atribuição vigente.

### Indicadores visuais na tabela

Cada linha exibe uma etiqueta na coluna **Situação** com o texto completo e um ícone reconhecível. A cor complementa o rótulo. A combinação inicial é a seguinte.

| Situação | Indicador visual |
| --- | --- |
| Aguardando resposta | Etiqueta azul com relógio. |
| Respondido | Etiqueta roxa com balão de mensagem. |
| Concluído | Etiqueta verde com marca de confirmação. |
| Encerrado sem resposta | Etiqueta cinza com símbolo de arquivamento. |
| Cancelado | Etiqueta cinza com círculo barrado. |

A coluna **Prazo** concentra a sinalização de urgência. `Vencido há X dias` recebe destaque vermelho. `Vence hoje` e os próximos vencimentos recebem destaque âmbar, com o texto indicando a diferença entre eles. `Prazo a definir` e prazos mais distantes aparecem em estilo neutro. As etiquetas têm texto legível e contraste suficiente. O destaque fica nas células de **Situação** e **Prazo**, preservando a leitura do restante da linha.

## Cadastro e atualização

1. Para cadastrar, o funcionário informa o tipo e o número do documento, o destinatário e a data de envio. O registro começa em `Aguardando resposta`. Se a data-limite estiver pendente, a tabela mostra `Prazo a definir`.
2. O sistema compara datas no fuso do piloto, inicialmente `America/Sao_Paulo`. As datas-limite valem até o fim do dia. O número apresentado no indicador mede a diferença em dias corridos até a data já informada. A tabela, o painel e os filtros usam a mesma regra.
3. A equipe escolhe a situação e pode preencher a data da resposta e uma observação curta no detalhe. Uma resposta parcial pode ser anotada enquanto a entrada continua em `Aguardando resposta`.
4. O detalhe mostra quem criou a entrada, quem fez a última alteração e quando. Alterações da data-limite guardam a data anterior, a nova, quem alterou e quando. A equipe pode acrescentar uma justificativa curta.
5. Se duas pessoas abrirem o mesmo registro para edição, a segunda a gravar recebe um aviso quando já houver uma versão mais recente. Ela pode consultar a atualização antes de reaplicar suas mudanças.

`Respondido` indica que uma resposta chegou e ainda pode precisar de avaliação. `Encerrado sem resposta` registra uma decisão da equipe. `Cancelado` preserva entradas dispensadas ou cadastradas por engano para consulta entre os registros encerrados. O envio de documentos, as cobranças e as demais providências continuam a cargo da equipe. No piloto, os campos de texto servem a observações sobre o acompanhamento. Os documentos, anexos e detalhes do atendimento continuam nos canais institucionais.

## Telas e navegação propostas para o MVP

| Tela | Função |
| --- | --- |
| Login e cadastro | Entrar, criar conta, confirmar o e-mail e recuperar o acesso. O link de convite leva a esse fluxo quando a pessoa ainda precisa entrar ou criar conta. |
| Entrada na organização | Criar uma organização informando seu nome ou aceitar um convite válido. Quem entra com uma conta sem vínculo vê essa tela. Quem já tem acesso segue para a tabela da organização. |
| Prazos | Consultar o painel de pendências e a tabela paginada, usar filtros e visualizações salvas, exportar em CSV e iniciar um novo registro. O nome da organização aparece no cabeçalho. |
| Registro de ofício ou recurso | Consultar, criar ou editar um registro. Um administrador pode confirmar a exclusão definitiva do registro e do histórico de prazos. A mesma estrutura atende aos dois tipos de documento. Ao voltar à tabela, a pessoa encontra os filtros que estava usando. |
| Minha conta | Consultar o e-mail, editar o nome de exibição e acessar as opções da conta pessoal. O menu da conta também dá acesso a `Criar organização` e `Sair`. |
| Membros e convites | Administradores da organização ativa convidam por e-mail, consultam e cancelam convites pendentes, alteram perfis e revogam acessos. A organização mantém ao menos um administrador. |

O seletor de organização aparece no cabeçalho para quem participa de mais de uma. Ao trocar de organização, a pessoa passa a ver a tabela e as visualizações daquele espaço. A opção `Membros e convites` aparece para administradores da organização ativa. O primeiro acesso a uma tabela vazia oferece a ação `Novo registro`. Quando os filtros deixam a tabela sem resultados, a lista oferece a ação `Limpar filtros`.

### Painel de pendências

A tela **Prazos** mostra, acima da tabela, o total **Em acompanhamento**, que inclui os registros `Aguardando resposta` e `Respondido`. Quatro indicadores detalham os registros que ainda estão `Aguardando resposta`.

| Indicador | Registros contados |
| --- | --- |
| Vencidos | Data-limite anterior a hoje. |
| Vencem hoje | Data-limite igual à data de hoje. |
| Próximos 7 dias | Data-limite entre amanhã e o sétimo dia após hoje, inclusive. |
| Prazo a definir | Data-limite pendente. |

As contagens abrangem a organização ativa e permanecem visíveis quando a tabela é filtrada. Cada indicador funciona como atalho para a lista correspondente. Ao selecioná-lo, a tabela aplica os filtros daquele indicador no lugar da busca e dos filtros atuais e volta à primeira página.

### Paginação da tabela

A tabela exibe 25 registros por página, com opção de 50. O rodapé mostra o intervalo exibido e o total de resultados, como `1–25 de 137`, com controles `Anterior` e `Próxima`.

O servidor aplica a busca, os filtros e a ordenação ao conjunto de registros e devolve a página solicitada. Alterar a busca, os filtros, a ordenação ou o tamanho da página leva à primeira página dos resultados. A exportação em CSV inclui todos os registros que correspondem aos filtros e à busca ativos, em todas as páginas.

### Visualizações salvas

Na tela **Prazos**, a pessoa ajusta os filtros e a ordenação da tabela, escolhe `Salvar visualização` e dá um nome. Depois, seleciona a visualização na própria tela para reaplicar essa configuração. Pode também atualizar, renomear ou excluir uma visualização salva.

As visualizações são pessoais e ficam vinculadas à organização em que foram criadas. Elas exibem os registros atuais da tabela e respeitam as permissões da organização. A opção **Em acompanhamento** continua sendo a abertura padrão. A equipe pode avaliar no piloto se precisa compartilhar visualizações ou escolher outra abertura padrão.

Uma visualização **Vencidos sem resposta** pode combinar `Prazo vencido` e `Aguardando resposta`. Uma visualização **Próximos 7 dias** é recalculada em relação ao dia da consulta. Uma visualização **Prefeitura de Exemplo** aplica o filtro de destinatário para revisar os registros daquele órgão.

## Validação do MVP

| Cenário | Resultado esperado |
| --- | --- |
| Uma pessoa cria uma organização e convida uma colega. | A criadora é administradora. Após aceitar o convite, a colega vê e pode atualizar a mesma tabela. |
| Uma pessoa de outra organização abre o link direto de um registro ou tenta consultá-lo. | O registro fica inacessível. Busca e exportação respeitam o mesmo limite. |
| O administrador revoga o acesso de alguém que está com a tabela aberta. | A próxima consulta ou alteração é bloqueada. Ao atualizar a página da organização ativa, a pessoa recebe um aviso e volta a uma organização disponível ou à tela de criação. |
| Um ofício chega ao vencimento e passa da data-limite. | O indicador passa de `Vence hoje` a `Vencido`, preservando a situação escolhida pela equipe. |
| Um registro está `Aguardando resposta` e venceu há três dias. | A coluna **Situação** mostra `Aguardando resposta` com o ícone de relógio. A coluna **Prazo** mostra `Vencido há 3 dias` em vermelho. Os dois rótulos identificam as condições mesmo sem cor. |
| O mesmo ofício aguarda resposta de dois órgãos. | Registrar a resposta de um órgão deixa a outra entrada em acompanhamento. |
| A equipe atualiza a data-limite após uma prorrogação. | O indicador passa a usar a nova data. O histórico do prazo mostra as duas datas, o autor e o momento da mudança. |
| A equipe marca como `Respondido` um item que aguardava resposta depois do prazo. | O item segue em acompanhamento e sai das pendências de resposta da tabela e do painel. |
| Duas pessoas tentam salvar versões diferentes do mesmo registro. | A segunda recebe um aviso e pode conferir a versão atual antes de salvar. |
| A pessoa tenta aceitar um convite expirado, cancelado ou enviado para outro e-mail. | O vínculo com a organização só é criado com um convite válido e o e-mail correspondente confirmado. |
| Uma pessoa salva uma visualização, sai e volta à organização em outro dia. | A visualização reaplica os filtros e a ordenação aos dados atuais e aparece apenas para a pessoa que a salvou, dentro daquela organização. |
| A pessoa seleciona `Vencidos` enquanto a tabela está filtrada por destinatário. | A tabela mostra, desde a primeira página, os registros vencidos que aguardam resposta na organização. O total dos resultados coincide com a contagem do indicador. |
| Uma busca retorna 137 registros e a pessoa abre a segunda página ou exporta a lista. | A tabela mostra os registros 26 a 50. O CSV inclui os 137 resultados, e uma nova busca volta à primeira página. |

## Questões para o piloto

- Confirmar se todos os participantes podem ver todos os registros da sua organização. Se houver restrições por unidade ou procedimento, validar como elas devem afetar o acesso antes do uso com dados reais.
- Validar os nomes das situações, o intervalo de próximos vencimentos e o registro de respostas parciais com exemplos da rotina da equipe.
- Confirmar se os recursos usam os mesmos campos de ofício e como registrar um procedimento em que a próxima providência cabe à própria Defensoria.
- Verificar se a equipe já tem uma lista de prazos em andamento e quantos registros precisaria levar para o piloto. O volume orienta a decisão sobre importação.
- Verificar com a Defensoria onde os dados reais podem ficar, quem responde pela operação e como a equipe recupera seus dados se precisar migrar.

## Sequência de implementação e preparação do piloto

1. Implementar contas, organizações e convites. Validar o acesso com duas organizações e os dois perfis.
2. Implementar o cadastro, a edição e a tabela com busca, filtros, paginação e regras de prazo. Validar um ofício enviado a dois destinatários, uma prorrogação e a virada do dia.
3. Adicionar painel, visualizações salvas e exportação. Conferir se a contagem de cada indicador bate com os resultados da tabela e se o CSV cobre todas as páginas filtradas.
4. Publicar a demonstração com dados fictícios e testar confirmação de e-mail, convites e recuperação de conta no ambiente hospedado.

Antes de cadastrar dados reais, alinhar a hospedagem com a Defensoria, definir quem cuida da operação e testar a restauração de um backup. A demonstração pode avançar enquanto esses pontos são avaliados.

Para a publicação do código, definir a licença open-source e incluir instruções de instalação com dados de exemplo fictícios.

## Evoluções possíveis

Histórico completo dos demais campos, calendário visual, lembretes, integrações e cálculo automático da data-limite são possibilidades para depois do piloto. O cálculo da data-limite depende de confirmar o marco inicial e as regras de contagem aplicáveis a cada fluxo.
