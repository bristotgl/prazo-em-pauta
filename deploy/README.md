# Demonstração hospedada

## Web Service no Render

Selecione **Docker**, a branch `main`, o contexto na raiz do repositório e **Dockerfile Path** `./deploy/Dockerfile.render`. Use `/` em **Health Check Path** e deixe **Docker Command** e **Pre-Deploy Command** em branco. A imagem inicia o Gunicorn na porta do Render e serve os arquivos estáticos com WhiteNoise.

Em **Environment Variables**, configure `DJANGO_SECRET_KEY`, `DATABASE_URL` e as variáveis de SMTP. O Django aceita o hostname `onrender.com` automaticamente. Para adicionar outros hosts, use `DJANGO_ALLOWED_HOSTS`. O app usa o Neon com pool em `DATABASE_URL` e as migrações devem ser aplicadas pela conexão direta antes de publicar. Para testar com o Mailgun Sandbox, use `EMAIL_PORT=2525`, `EMAIL_USE_TLS=1` e `EMAIL_USE_SSL=0` e confirme o destinatário no sandbox. [Docker no Render](https://render.com/docs/docker) · [Envio SMTP do Mailgun](https://documentation.mailgun.com/docs/mailgun/user-manual/sending-messages/send-smtp).

## Servidor Linux com Docker Compose

Use um servidor Linux com Docker e o plugin Docker Compose. Aponte o DNS do domínio da demonstração para o servidor e libere as portas TCP 80 e 443. O Caddy redireciona HTTP para HTTPS e obtém e renova o certificado. Seus dados ficam em volumes próprios do projeto. [HTTPS automático no Caddy](https://caddyserver.com/docs/automatic-https).

## Configuração

Na raiz do projeto, gere um arquivo separado para a demonstração. O script cria uma chave do Django e senhas distintas para a aplicação e para a administração do PostgreSQL. Ele preserva um arquivo existente.

```bash
python3 scripts/setup_env.py --production
```

Preencha `.env.production` no servidor.

| Variável | Valor |
| --- | --- |
| `APP_DOMAIN` | Nome do host, como `demo.example.org`. Use apenas o domínio. |
| `DJANGO_SECRET_KEY` e `POSTGRES_PASSWORD` | Use os valores gerados pelo script e guarde-os para as próximas atualizações. |
| `POSTGRES_ADMIN_PASSWORD` | Senha da conta administrativa `postgres`, fornecida apenas ao contêiner do banco. |
| `POSTGRES_DB` e `POSTGRES_USER` | Use os valores do exemplo ou defina nomes próprios antes de inicializar o volume. |
| `EMAIL_HOST` e `EMAIL_PORT` | Host e porta do servidor SMTP. |
| `EMAIL_HOST_USER` e `EMAIL_HOST_PASSWORD` | Credenciais SMTP, se exigidas pelo provedor. |
| `EMAIL_USE_TLS` e `EMAIL_USE_SSL` | Use `1` e `0` para STARTTLS ou `0` e `1` para TLS implícito. |
| `DEFAULT_FROM_EMAIL` | Endereço de remetente autorizado pelo provedor SMTP. |

Em um volume novo, a inicialização cria a conta do Django com acesso ao banco da aplicação e sem privilégios de superusuário. A conta pode executar as migrações nesse banco. A inicialização só roda em volumes novos. Para reaproveitar uma instalação anterior, revise a conta existente e seus privilégios no PostgreSQL antes de iniciar a nova configuração.

Se uma credencial contiver caracteres como `$` ou `#`, delimite o valor com aspas simples para o Compose interpretá-lo literalmente. [Sintaxe de arquivos de ambiente do Compose](https://docs.docker.com/compose/how-tos/environment-variables/variable-interpolation/).

## Inicialização

No mesmo terminal, defina o atalho abaixo e execute a instalação.

```bash
demo() { docker compose --env-file .env.production -f compose.production.yaml "$@"; }

demo config --quiet
demo build
demo up -d --wait db
demo run --rm web python manage.py migrate --noinput
demo run --rm web python manage.py check --deploy
demo up -d
```

O Gunicorn roda com o `DEBUG` desativado. O Caddy serve o CSS, JavaScript e demais arquivos estáticos coletados na construção da imagem. Somente o Caddy publica portas no host. O perfil HTTPS confia no cabeçalho de protocolo definido pelo proxy nessa rede privada e usa cookies seguros. O HSTS vale por sete dias para o domínio da demonstração. As verificações de implantação podem apontar que o HSTS para subdomínios e o preload estão desativados. [Checklist de implantação do Django](https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/).

O perfil de autenticação pressupõe um proxy Caddy direto no servidor. O Caddy define o endereço usado nos limites de autenticação e restringe o corpo das requisições a 64 KiB. [Proxy reverso do Caddy](https://caddyserver.com/docs/caddyfile/directives/reverse_proxy) · [Limites do django-allauth](https://docs.allauth.org/en/latest/common/rate_limits.html).

Depois que o certificado estiver disponível, abra o endereço HTTPS da demonstração e confira se HTTP redireciona para HTTPS. Use `demo ps` para conferir os serviços e `demo logs --tail=100 proxy web` para diagnosticar falhas de inicialização.

## Dados fictícios e aceite

1. Crie duas contas de teste com endereços aos quais você tenha acesso. Confirme ambos os endereços pelos links recebidos por e-mail.
2. Execute a carga em um terminal no servidor. Substitua os endereços de exemplo pelos das contas verificadas.

   ```bash
   demo exec web python manage.py seed_demo \
     --admin-a pessoa-a@example.org \
     --admin-b pessoa-b@example.org
   ```

3. Entre em cada conta em sessões de navegador separadas. Cada uma começa como administradora de sua própria organização fictícia e recebe 27 registros. Confira os indicadores e o histórico de prazo do registro `DEMO-A-003` ou `DEMO-B-003`. Selecione **Todas as situações** para ver também os registros encerrados.
4. Tente abrir a organização e o endereço de exportação da outra conta antes de aceitar qualquer convite. A aplicação deve bloquear a consulta. Depois convide a conta B para a organização A, confira a entrega do e-mail e aceite o convite. Verifique a troca de organização e a etiqueta de papel no cabeçalho.
5. Cadastre e edite um registro fictício, mude sua data-limite, atribua um responsável e exporte a consulta para CSV. Por fim, solicite a recuperação de senha e confirme que o link recebido abre no domínio HTTPS correto e permite entrar com a nova senha.

A carga cria apenas organizações de demonstração identificadas pelo comando. Uma segunda execução com as mesmas contas preserva os registros e as alterações já salvos. As datas são calculadas no momento da primeira carga.

## Atualização e backup

O projeto de demonstração tem volumes separados do ambiente local. Use `demo down` para parar os serviços e preservar os dados. Antes de atualizar, guarde uma cópia do PostgreSQL em local protegido.

```bash
umask 077
demo exec -T db sh -c 'pg_dump -Fc -U "$POSTGRES_USER" -d "$POSTGRES_DB"' > prazo-em-pauta.dump
```

Depois de atualizar o checkout, construa as imagens e pare a aplicação com `demo stop proxy web` antes de aplicar as migrações e reiniciar os serviços. Teste a restauração do backup em um banco separado com `pg_restore --exit-on-error` antes de usar o ambiente com dados reais.
