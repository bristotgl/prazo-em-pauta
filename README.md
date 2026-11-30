# Prazo em Pauta

Aplicação web para acompanhar em equipe os prazos de ofícios e recursos. Consulte os [requisitos](REQUISITOS.md) e o [plano de implementação do MVP](PLANO_MVP.md).

O código usa a [licença MIT](LICENSE). O [guia da demonstração hospedada](deploy/README.md) cobre a configuração do servidor, o HTTPS, o SMTP, a carga de dados fictícios e a validação dos fluxos.

## Convenção de idioma

Use inglês nas rotas, nos identificadores, nos comentários e nas mensagens técnicas. Escreva em português brasileiro os textos que a equipe vê nas telas e nos e-mails da aplicação.

## Verificações de desenvolvimento

As [diretrizes de desenvolvimento](AGENTS.md) descrevem a divisão de responsabilidades no Django e o controle de acesso por organização. Execute o Ruff no ambiente virtual e a suíte do Django com PostgreSQL antes de entregar uma alteração.

```bash
python -m pip install -r requirements-dev.txt
ruff check
ruff format --check
```

Com o Compose em execução, rode os comandos abaixo. No Docker, use `docker compose` no lugar de `podman compose`. Na Distrobox, use `python src/manage.py` com os mesmos argumentos.

```bash
podman compose exec web python manage.py check
podman compose exec web python manage.py makemigrations --check --dry-run
podman compose exec web python manage.py test
```

O GitHub Actions executa as verificações em cada push e pull request, com um banco PostgreSQL novo e credenciais geradas para a execução.

## Ambiente local com Compose

Na raiz do repositório, gere o `.env` local com Python 3. O script cria uma chave do Django e uma senha do PostgreSQL aleatórias e preserva um `.env` que já exista. Ajuste `APP_PORT` se a porta 8000 já estiver em uso.

```bash
python3 scripts/setup_env.py
docker compose up --build -d
docker compose exec web python manage.py migrate
docker compose exec web python manage.py check
docker compose exec web python manage.py makemigrations --check --dry-run
```

Abra [a página inicial local](http://127.0.0.1:8000). O servidor recarrega ao editar os arquivos em `src/`. Use `docker compose down` para parar os serviços e preservar o banco no volume local.

### Podman no Fedora Silverblue

Execute os comandos Compose no terminal do host e use `podman compose` no lugar de `docker compose`. O Podman usa um provedor Compose externo. Se `podman compose version` indicar a ausência de um provedor, instale `podman-compose` em um ambiente virtual isolado.

```bash
python3 -m venv "$HOME/.local/share/prazo-em-pauta/compose"
"$HOME/.local/share/prazo-em-pauta/compose/bin/python" -m pip install 'podman-compose>=1.3,<2'
```

No terminal que executará o projeto, selecione esse provedor e siga os passos de inicialização com Podman.

```bash
export PODMAN_COMPOSE_PROVIDER="$HOME/.local/share/prazo-em-pauta/compose/bin/podman-compose"
python3 scripts/setup_env.py
podman compose up --build -d
podman compose exec web python manage.py migrate
podman compose exec web python manage.py check
podman compose exec web python manage.py makemigrations --check --dry-run
```

## Ambiente local com Distrobox

Se você já tem a Distrobox `prazo-em-pauta` com Python 3.13 e um PostgreSQL local em `.dev-postgres`, pode rodar o Django diretamente nela. A partir da raiz do repositório, entre na Distrobox e inicie o banco se estiver parado.

```bash
distrobox enter prazo-em-pauta
source .venv/bin/activate
python -m pip install -r requirements.txt
pg_ctl -D .dev-postgres/data status || pg_ctl -D .dev-postgres/data -l .dev-postgres/postgresql.log start
export DJANGO_DEBUG=1
export DJANGO_SECRET_KEY="$(python -c 'from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())')"
export POSTGRES_HOST="$PWD/.dev-postgres/socket"
export POSTGRES_USER="$(id -un)"
python src/manage.py migrate
python src/manage.py check
python src/manage.py runserver
```

## PostgreSQL no Neon

O Django usa o `DATABASE_URL` do ambiente quando ele está definido. Para hosts do Neon, a conexão verifica o certificado TLS e o nome do servidor. O `neon deploy` salva as URLs no `.env` existente ou no `.env.local`. Mantenha esse arquivo fora do Git e use as variáveis de ambiente da hospedagem ao publicar. [Conexões diretas e com pool no Neon](https://neon.com/docs/connect/connection-pooling).

Com as dependências Python instaladas, carregue as variáveis do arquivo gerado pela CLI, aplique as migrações pela conexão direta e inicie o Django com a URL de uso normal. O exemplo usa `.env`. Use `.env.local` no lugar dele se esse for o arquivo gerado.

```bash
set -a
. ./.env
set +a
DATABASE_URL="$DATABASE_URL_UNPOOLED" python3 src/manage.py migrate --noinput
npm run build
python3 src/manage.py runserver 127.0.0.1:8000
```

O build executa as verificações do Django e coleta o CSS e o JavaScript. Para rodar a suíte de desenvolvimento, use o PostgreSQL local do Compose.

## Contas e e-mail

Para validar o fluxo local, abra [a página inicial](http://127.0.0.1:8000), escolha **Criar conta** e use um endereço de teste. Com `DJANGO_DEBUG=1` e `EMAIL_HOST` vazio, as mensagens aparecem no terminal do Django. No Compose, acompanhe com `podman compose logs -f web` ou `docker compose logs -f web`. Abra o link exibido para confirmar o endereço ou redefinir a senha. Use o mesmo endereço local no navegador durante o fluxo.

Para enviar por SMTP, configure `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` e `DEFAULT_FROM_EMAIL` no ambiente. Use `EMAIL_USE_TLS=1` para STARTTLS ou `EMAIL_USE_TLS=0` e `EMAIL_USE_SSL=1` para TLS implícito, conforme o provedor.

Para testar um convite, abra **Membros e convites** como administrador. Em desenvolvimento, procure o link `/organizations/invitations/open/` nos logs. Abra-o em uma janela privativa ou em outro perfil de navegador para entrar com o e-mail convidado. Se criar uma conta, confirme também o endereço antes de aceitar.

Execute `podman compose exec web python manage.py test accounts` para testar a confirmação de e-mail, o perfil e a recuperação de senha. Na Distrobox, use `python src/manage.py test accounts`.

## Exportação dos prazos

Na tela **Prazos**, use **Exportar CSV** para baixar todos os resultados da consulta atual. O arquivo usa UTF-8 e ponto e vírgula como separador. Ao importar em uma planilha, selecione esse separador se o programa pedir.

## Senhas e credenciais

O PostgreSQL armazena o hash Argon2id das senhas de usuários, com um salt aleatório por senha. O Django atualiza hashes PBKDF2 anteriores após um login bem-sucedido. A recuperação de conta permite definir uma senha nova por meio de um link temporário.

Guarde chaves de API, credenciais SMTP, a chave de assinatura do Django e a senha do banco fora do código-fonte. Em desenvolvimento, o Git e a construção da imagem ignoram o `.env`. No ambiente hospedado, forneça valores próprios pelo ambiente de execução ou pelo gerenciador de segredos da hospedagem. Use dados fictícios no ambiente local, onde os links de e-mail aparecem nos logs.
