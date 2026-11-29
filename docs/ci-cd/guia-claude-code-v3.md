# Guía para Claude Code: infraestructura y CI/CD del Data Steward Agéntico

**Versión 3 (2026-11-11).** Reemplaza a las versiones anteriores de esta guía.

Ubicación sugerida en el repo: `docs/ci-cd/guia-claude-code.md`.

**Cómo usarla:** sigue las fases en orden y **detente al final de cada una** para que Juan Pablo revise. Prompt de inicio sugerido:

> Lee `docs/ci-cd/guia-claude-code.md` completa. Después haz solo la Fase 0 y detente cuando tengas el diagnóstico y la propuesta de reorganización.

**Entorno de trabajo:** Claude Code corre dentro de WSL 2 (Ubuntu) como usuario `root`, con el repo en `/root/proyectos/<REPO>`. Las credenciales del lab están en `/root/.aws/credentials`, cambian en cada sesión del lab y las actualiza Juan Pablo; si un comando de AWS falla por credenciales vencidas (`ExpiredToken`), avísale en lugar de intentar arreglarlo.

---

## 1. Contexto del proyecto

MVP de un **Data Steward Agéntico** para un reto del Tec con un banco como socio formador. Agentes en LangGraph revisan facturas y registros contra reglas y políticas, explican cada recomendación y dejan la decisión a una persona.

- **Backend:** FastAPI + LangGraph (agentes, API y streaming SSE del chat). Es cliente MCP.
- **Servidor MCP:** expone las tools que usan los agentes.
- **Frontend:** Vite + React.
- **Base de datos:** PostgreSQL 16 con pgvector (embeddings de 768 dimensiones, `embeddinggemma:300m`).
- **Modelos:** Ollama en las laptops con GPU del equipo, alcanzables solo por Tailscale.
- **Equipo:** 7 integrantes. Juan Pablo es responsable de infraestructura y CI/CD.

## 2. Restricciones

- **AWS es Learner Lab:**
  - **Prohibido** crear `aws_iam_role`, `aws_iam_policy`, `aws_iam_instance_profile`, `aws_iam_openid_connect_provider` o usuarios de IAM. Las EC2 usan el perfil existente: `data "aws_iam_instance_profile" "lab" { name = "LabInstanceProfile" }`.
  - Las credenciales son temporales y cambian en cada sesión: **nunca** van en GitHub ni en archivos.
  - La sesión dura 4 horas; al terminar se detienen las EC2 y RDS. Todo debe volver a levantarse solo al encender el lab.
  - Instancias hasta tamaño `large`, una sola región y créditos limitados.
  - **Región: `us-east-1`.** Todo se crea ahí.
  - **Permisos verificados en el lab (2026-11-11):** existe `LabInstanceProfile` con `LabRole`; responden ACM, Cognito, SSM, EC2 y RDS (PostgreSQL 16 disponible hasta 16.15). Que respondan las consultas no garantiza todos los permisos de creación: si un `apply` falla por permisos, detente y reporta el error exacto.
  - **Bedrock no está disponible** (`AccessDenied`). No lo uses ni lo propongas como alternativa.
- **Fecha límite:** todo terminado antes de que acabe noviembre de 2026.
- **Es un proyecto escolar:** prefiere lo simple que funciona. No agregues componentes que no estén en esta guía sin proponerlos primero.
- **El repo es público:** sin secretos, sin datos reales y sin el nombre del socio formador. Usa los marcadores `<ORG>`, `<REPO>` y `<DOMINIO>` en la documentación.

## 3. Decisiones que debes respetar

### Ramas
| Rama | Para qué | Qué pasa al recibir cambios |
|---|---|---|
| `<área>/<tema>-<nombre>` (ej. `agentes/mcp-base-carlos-delgado`, `infra/terraform-juan-pablo`) | Trabajo de cada quien, se prueba en local | CI al abrir PR hacia `dev` |
| `dev` | Integración del equipo | Build, imágenes a GHCR y despliegue automático al EC2 de dev |
| `main` | Producción | Verifica que viene de `dev` y promueve la misma imagen al EC2 de prod |

- Ramas cortas por tarea. Todo pasa por `dev`, incluso los arreglos urgentes.
- `dev`: PR obligatorio **sin aprobaciones**, CI obligatorio, rama al día, solo squash.
- `main`: PR obligatorio **solo desde `dev`**, **1 aprobación** de un code owner, CI obligatorio, **solo merge commit** (para conservar el SHA de dev).

### Ambientes
| Ambiente | Frontend | Backend | Base | Se actualiza |
|---|---|---|---|---|
| local | `npm run dev` | `docker-compose.dev.yml` | Postgres + pgvector en Docker | Siempre |
| dev | `dev.<DOMINIO>` (Vercel) | `api-dev.<DOMINIO>` → EC2 dev | RDS, base `dsa_dev` | Push a `dev` |
| prod | `app.<DOMINIO>` (Vercel) | `api.<DOMINIO>` → EC2 prod | RDS, base `dsa_prod` | Merge de `dev` a `main` |

- **El trabajo diario es local.** El lab solo lo enciende Juan Pablo, en ventanas de integración o cuando alguien lo pide. Si un despliegue llega con el lab apagado, espera en cola.

### Infraestructura
- **Frontend:** Vercel, desplegado **solo desde GitHub Actions** con la CLI (`vercel.json` con `"git": { "deploymentEnabled": false }`).
- **Backend:** Docker Compose con dos servicios, `backend` y `mcp`, en una EC2 por ambiente. Sin Nginx: el ALB apunta directo al backend.
- **Imágenes:** GitHub Container Registry (GHCR), paquetes públicos, etiquetadas con el SHA del commit. Prod nunca reconstruye: re-etiqueta la imagen probada en dev.
- **Despliegue a AWS:** un **runner self-hosted** de GitHub Actions en el EC2 de dev, con permisos de `LabInstanceProfile`. Despliega dev localmente y prod por SSM Run Command. Nunca corre en `pull_request`.
- **Red:** VPC con 2 zonas, **sin NAT**. EC2 en subred pública con IP pública, pero su security group solo acepta tráfico del ALB. Sin SSH: acceso por SSM Session Manager.
- **ALB:** uno solo para dev y prod, con HTTPS (certificado de ACM), reglas por subdominio, health check en `/api/health` e idle timeout de 300 s por el SSE.
- **Dominio:** comprado fuera de AWS; el DNS vive en el registrador. **Sin Route 53.**
- **RDS:** una instancia PostgreSQL 16 (`db.t4g.micro`) con dos bases, `dsa_dev` y `dsa_prod`. **Pública temporalmente** para que el equipo se conecte con DBeaver o pgAdmin, con SSL obligatorio. Se cierra el **24 de noviembre**.
- **S3:** un bucket privado por ambiente, subidas con URL prefirmada.
- **Secretos y configuración:** SSM Parameter Store (`/dsa/<env>/...`, SecureString). La contraseña maestra de RDS la administra RDS.
- **Tailscale:** solo para que las EC2 alcancen Ollama en las laptops con GPU (`tag:aws → tag:gpu:11434`). El resto del equipo no lo necesita.
- **Auth:** `AUTH_MODE=dev` hasta la última semana; después Cognito. Mientras tanto, el ALB se restringe por IP.

### Base de datos y usuarios
Los roles de Postgres son de toda la instancia, así que existen con el mismo nombre en ambas bases; los permisos se dan por base.

| Usuario o grupo | `dsa_dev` | `dsa_prod` |
|---|---|---|
| `steward_migraciones` (dueño del esquema; solo migraciones) | Estructura | Estructura |
| `steward_backend` | Lo de la aplicación | Lo de la aplicación |
| `steward_mcp` | Lo de las tools | Lo de las tools |
| `steward_consultas` (consulta libre: solo vistas, `statement_timeout` 5 s) | `SELECT` en vistas | `SELECT` en vistas |
| `steward_carga` (script de datos) | Cargar datos | Cargar datos |
| Grupo `equipo_lectura` (un usuario por integrante) | Leer | Leer |
| Grupo `equipo_datos` (Iris y Mario) | Leer y escribir datos | Leer |
| Usuario maestro | Solo Juan Pablo | Solo Juan Pablo |

- **La estructura solo cambia con migraciones**, en todos los ambientes.
- **Los datos sintéticos viven en el repo** y se cargan con un comando (`make datos`), igual en todas las laptops, en dev y en prod. En prod nadie inserta ni edita a mano.
- **Las migraciones nunca crean roles con contraseña**; los roles se crean antes, con un script, y las migraciones solo otorgan permisos.

## 4. Reglas de trabajo

1. Trabaja en ramas `infra/<tema>-juan-pablo` (o `ci/<tema>-juan-pablo`) y abre PR. Antes de que existan `dev` y las reglas de la Fase 2, pregunta a qué rama va cada PR.
2. **Nunca** escribas secretos, tokens, contraseñas, hosts reales, IDs de cuenta ni cadenas de conexión reales. `.env` siempre en `.gitignore`; solo se versiona `.env.example`.
3. **Pide confirmación antes de ejecutar:** `terraform apply` o `destroy`, comandos `gh api` que cambien la configuración del repo, comandos `aws` que creen o modifiquen recursos, y cualquier movimiento de archivos de otros integrantes. Muestra primero el plan o el comando.
4. **No escribas lógica de la aplicación** (agentes, tools, endpoints de negocio, reglas): es de otros integrantes. Si el pipeline necesita algo que no existe (por ejemplo `/api/health`), crea lo mínimo y avisa.
5. Antes de cerrar cada fase, valida con `actionlint`, `terraform fmt -check`, `terraform validate`, `shellcheck`, `hadolint` y `docker compose config`, y corre las pruebas existentes.
6. Al terminar cada fase, resume: qué archivos creaste o moviste, cómo lo probaste y qué pasos manuales le tocan a Juan Pablo.
7. **AWS MCP Server (si está disponible):** úsalo solo para leer documentación y para operaciones de lectura (`describe`, `list`, `get`). Cualquier cambio en AWS se hace con Terraform después de mostrar el `plan`. Nunca uses `call_aws` para crear, modificar ni borrar recursos; la única excepción son los `put-parameter` de SSM que Juan Pablo autorice.
8. Varios integrantes trabajan en Windows sin WSL. Todo lo que dependa de `make` o de bash debe tener en el README su equivalente con `docker compose`, y los scripts `.sh` deben forzar saltos de línea LF en `.gitattributes`.

---

## 5. Fases

### Fase 0: diagnóstico y reorganización del repo

El repo ya tiene trabajo del equipo **en cuatro ramas que no están en `main`**, y **no existe `dev`**:

| Rama | Dueño | Contenido esperado |
|---|---|---|
| `datos/fases-0-a-4` | Iris y Mario | Frente de datos (detalle abajo) |
| `datos/fatura` | Iris y Mario | Dataset FATURA |
| `agentes/mcp-base-carlos-delgado` | Carlos Delgado | Servidor MCP base y tool de ejemplo |
| `agentes/grafo-casos-carlos-delgado` | Carlos Delgado | Grafo de casos |

Revisa el contenido real de cada una; la tabla es solo lo que se espera por el nombre. **Dónde ubica Carlos Delgado el servidor MCP y el grafo es una decisión que la estructura destino debe respetar**, salvo que haya una razón fuerte para cambiarla.

El frente de datos (Iris y Mario) está en la carpeta `datos/`, en la rama `datos/fases-0-a-4`:
- paquete Python `steward_datos` (contexto de seguridad por fila, motor de reglas, tools ya implementadas como `validar_reglas`, `consultar_calidad`, `obtener_metrica` y `consultar_glosario`);
- migraciones `0001` a `0003`;
- semillas con datos sintéticos y catálogo de reglas (`datos/reglas/catalogo.yaml`);
- prompts de agentes (por ejemplo `datos/agentes/gobernanza.md`);
- datos del piloto con resultado esperado y scripts `evaluar_*.py`;
- documentación en `docs/datos/`;
- 227 pruebas que corren con PostgreSQL + pgvector.

El equipo aceptó **mover el contenido de `datos/` a donde convenga** según la estructura del plan.

**Qué hacer:**
1. **Diagnóstico.** Para cada rama remota: commits y archivos respecto a `main` (`git log main..origin/<rama>`, `git diff --stat main...origin/<rama>`), si está al día con `main` y si choca con otra rama. Revisa además la estructura, la versión de Python, el gestor de dependencias, la herramienta de migraciones (Alembic u otra), cómo se corren las pruebas y si ya existen `dev`, workflows, Dockerfiles o Compose.
2. **Propuesta de estructura destino**, partiendo de esta y ajustándola a lo que encuentres:
   ```
   frontend/                Vite + React
   backend/                 FastAPI + LangGraph: API, SSE, grafos y prompts de agentes
   mcp/                     Servidor MCP: registra y expone las tools
   libs/steward_datos/      Paquete Python compartido (lo importan backend y mcp):
                            contexto de seguridad por fila, motor y catálogo de reglas,
                            implementación de las tools de datos
   db/migrations/           Migraciones (las actuales 0001 a 0003)
   db/semillas/             Datos sintéticos y scripts de carga (make datos)
   db/roles/                SQL de roles y grupos (lo usan local y RDS)
   evaluacion/              Datos del piloto con resultado esperado y scripts evaluar_*.py
   contracts/               OpenAPI, eventos SSE, firmas de tools
   docs/                    docs/datos/ se queda; docs/ci-cd/ nuevo
   infra/terraform/         bootstrap, modules, envs/{shared,dev,prod}
   deploy/                  docker-compose.yml, user-data.sh, deploy.sh
   scripts/                 github/, runner/, db/
   ```
3. **Tabla de mapeo** origen → destino para cada carpeta o archivo de `datos/`, más los cambios de imports y rutas que implica. Prefiere el cambio **menos invasivo**: si una tool ya está bien implementada en el paquete, el servidor MCP solo la envuelve; no la reescribas.
4. **Detente y espera aprobación** de Juan Pablo (que lo valida con Iris y Mario).
5. Con la aprobación, en **un solo PR**:
   - Mueve con `git mv` para conservar el historial.
   - Actualiza imports, rutas, configuración de pruebas y la documentación afectada.
   - Conserva las reglas de `.gitattributes` (los PDF e imágenes de prueba son binarios).

**Orden de integración:**
1. Juan Pablo crea `dev` desde `main` (tú solo propones el comando).
2. Cada una de las cuatro ramas se integra a `dev` **tal como está**, por PR de su dueño. Propón el orden que genere menos conflictos y señala qué rama está a medias. Si alguna no está lista, su dueño decide si espera; en ese caso tendrá que actualizarse después de la reorganización.
3. El PR de reorganización va después, hacia `dev`, con todo lo integrado.
4. Avisa a Juan Pablo para que el equipo actualice sus ramas desde `dev`.

- **Listo cuando:** la estructura coincide con la propuesta aprobada, las 227 pruebas (o las que existan) siguen pasando y nadie tiene que reescribir su lógica.

### Fase 1: entorno local

- `.gitignore`, `.gitattributes` (LF y binarios), `.env.example` con todas las variables documentadas y sin valores reales.
- **Variables:**
  - `DATABASE_URL` (`steward_backend`), `MCP_DATABASE_URL` (`steward_mcp`), `CONSULTAS_DATABASE_URL` (`steward_consultas`), `MIGRACIONES_DATABASE_URL` (`steward_migraciones`) y `CARGA_DATABASE_URL` (`steward_carga`);
  - `AUTH_MODE`, `OLLAMA_BASE_URL`, `MCP_URL`, `CORS_ORIGINS`;
  - `S3_BUCKET`, `S3_ENDPOINT_URL` (solo local), `AWS_REGION`;
  - `COGNITO_USER_POOL_ID`, `COGNITO_CLIENT_ID`.
- `db/roles/`: el SQL de roles y grupos de la sección 3, **el mismo** que se usará en RDS, para que local se comporte igual. Idempotente.
- `docker-compose.dev.yml`:
  - `postgres` con `pgvector/pgvector:pg16`, volumen, healthcheck y scripts de inicio que crean la extensión `vector` y los roles (con contraseñas locales tomadas del `.env`).
  - `minio` como S3 local, con un servicio que crea el bucket.
  - `backend` y `mcp`, con build local y recarga en caliente, `depends_on` con condición de salud.
  - El frontend corre con `npm run dev` fuera de Docker.
- `backend/Dockerfile` y `mcp/Dockerfile`: multi-stage, Python slim, usuario no root, `HEALTHCHECK`. El contexto de build es la raíz del repo, porque ambos necesitan `libs/steward_datos`.
- `Makefile`:
  - `up`, `down`, `logs`;
  - `migrate` (como `steward_migraciones`);
  - `datos` (semillas, como `steward_carga`);
  - `reset-db` (borra el volumen, migra y carga datos);
  - `test`, `lint`, `fmt`.
- Sección "Levantar en local" en el `README.md`: de clonar a tener datos, en el menor número de pasos. Explica cómo apuntar `OLLAMA_BASE_URL` a una laptop con GPU o a un Ollama local. Junto a cada comando de `make`, pon el equivalente con `docker compose` para quien trabaje en Windows sin WSL.
- **Listo cuando:** en una laptop limpia, `make up && make migrate && make datos` deja todo funcionando, `/api/health` responde 200 y las pruebas pasan.

### Fase 2: CI y reglas del repo

- `.github/workflows/ci.yml`, en `pull_request` hacia `dev` y `main`, y en `push` a `dev`:
  - `changes`: `dorny/paths-filter` para saber qué carpetas cambiaron.
  - `python`: ruff, mypy y pytest de `backend/`, `mcp/`, `libs/` y `db/`, con un service container `pgvector/pgvector:pg16` y los roles de `db/roles/` aplicados.
  - `frontend`: `npm ci`, eslint, `tsc --noEmit`, vitest y `vite build`.
  - `contracts`: regenera los tipos de TypeScript desde el OpenAPI (`openapi-typescript`) y falla con `git diff --exit-code`.
  - `docker-build`: buildx sin push, con caché de GitHub Actions.
  - `secrets`: gitleaks.
  - `origen-main`: solo en PR a `main`; falla si `github.head_ref` no es `dev`.
  - `ci-ok`: job final con `if: always()` que falla si algún job necesario falló. **Es el único check obligatorio**, para que los jobs saltados por el filtro no bloqueen.
- `.github/dependabot.yml`: pip, npm, github-actions y docker, semanal, con `target-branch: dev`.
- `.github/CODEOWNERS` por carpeta (con marcadores de usuario; Juan Pablo los llena) y `.github/pull_request_template.md`.
- `scripts/github/configurar-repo.sh` con `gh api`, **para que Juan Pablo lo ejecute** después de revisarlo:
  - Crear `dev` desde `main` si no existe.
  - Ruleset de `dev`: PR obligatorio sin aprobaciones, check `ci-ok`, rama al día, solo squash, sin force push ni borrado.
  - Ruleset de `main`: PR obligatorio con 1 aprobación, revisión de code owners, descartar aprobaciones viejas, check `ci-ok`, solo merge commit, sin force push ni borrado.
  - Environments `dev` y `prod`, sin aprobación.
- **Listo cuando:** un PR de prueba a `dev` corre el CI y un PR de una rama distinta de `dev` hacia `main` queda bloqueado.

### Fase 3: infraestructura con Terraform

Estructura:
- `infra/terraform/bootstrap`: solo el bucket del estado; su propio estado es local.
- `envs/shared`: VPC, security groups, ALB, certificado de ACM, RDS y Budgets.
- `envs/dev` y `envs/prod`: EC2, target group y regla del ALB, bucket S3 y parámetros de SSM. Leen `shared` con `terraform_remote_state`.
- Backend del estado: S3 con `use_lockfile = true`.

Módulos:
- **network:** VPC /16, 2 zonas, 2 subredes públicas y 2 privadas, Internet Gateway, **sin NAT**, VPC Gateway Endpoint de S3.
- **security:**
  - SG del ALB: 443 y 80 desde `var.allowed_cidrs`.
  - SG de las EC2: 8000 solo desde el SG del ALB; salida libre.
  - SG de RDS: 5432 desde el SG de las EC2 **y** desde `var.db_allowed_cidrs` (por defecto `["0.0.0.0/0"]` mientras sea pública).
- **alb:** listener 80 que redirige a 443; listener 443 con el certificado y respuesta 404 por defecto; idle timeout de 300 s; reglas por `host_header` hacia el target group de cada ambiente, con health check en `/api/health`.
- **acm:** certificado para `api.<DOMINIO>` y `api-dev.<DOMINIO>`, validado por DNS. Saca como output los registros de validación para copiarlos a mano en el registrador.
- **rds:**
  - PostgreSQL 16, `db.t4g.micro`, cifrado, `manage_master_user_password = true` y respaldo de 1 día.
  - `publicly_accessible = var.db_publica` (por defecto `true`) y subnet group con las subredes públicas.
  - Parameter group con `rds.force_ssl = 1`.
  - **El cierre del 24 de noviembre debe ser solo cambiar `db_publica` y `db_allowed_cidrs`.**
- **s3:** un bucket por ambiente, bloqueo de acceso público, cifrado SSE-S3 y CORS (`PUT` y `GET` desde el dominio del frontend del ambiente y `http://localhost:5173`).
- **ec2:** Amazon Linux 2023 **x86_64** (`t3.small` por defecto, para no construir imágenes multiarquitectura), subred pública con IP pública, IMDSv2 obligatorio, `LabInstanceProfile`, disco gp3 de 30 GB, etiquetas `Env` y `Runner=true` (solo dev) y `user_data` desde una plantilla. **Sin ASG por ahora.**
- **ssm:** parámetros `/dsa/<env>/...` creados con el valor `CAMBIAR` y `lifecycle { ignore_changes = [value] }`; los valores reales los pone Juan Pablo con la CLI.
- **budget:** límite mensual con alertas por correo al 50, 80 y 100 %.
- **cognito** (detrás de `var.enable_cognito`, para la última semana): user pool con login por correo, grupos según los roles del producto y cliente sin secreto con las URLs de callback del frontend.

- **Listo cuando:** `terraform plan` sale limpio en las tres raíces, no hay recursos de IAM y los outputs incluyen el DNS del ALB, el endpoint de RDS y los registros de validación del certificado.

### Fase 4: instancias y base en AWS

- `scripts/db/crear-bases.sh`: se ejecuta **una vez**, con el usuario maestro y **antes de cualquier migración**.
  - Crea `dsa_dev` y `dsa_prod` y la extensión `vector` en ambas.
  - Aplica el SQL de `db/roles/`: roles de la aplicación, grupos y un usuario por integrante, con permisos por base y permisos por defecto para las tablas futuras.
  - Genera contraseñas largas y las guarda como SecureString en SSM (`/dsa/shared/db/<usuario>`). **Nunca** las imprime ni las escribe en archivos.
  - Es idempotente: si un rol ya existe, no falla.
- `deploy/docker-compose.yml`:
  - Servicios `backend` (publica el 8000) y `mcp` (solo red interna).
  - Imágenes `ghcr.io/<org>/<repo>/backend:${IMAGE_TAG}` y `.../mcp:${IMAGE_TAG}`, en minúsculas.
  - `restart: unless-stopped`, `env_file: /opt/dsa/.env`, healthchecks y rotación de logs.
- `deploy/user-data.sh`:
  - Instala Docker y el plugin de Compose.
  - Instala Tailscale y se une con la key de `/dsa/shared/tailscale_authkey`, hostname `dsa-<env>` y `tag:aws`, solo si no está unido.
  - Crea el servicio de systemd `dsa-arranque`: en cada arranque regenera `/opt/dsa/.env` desde SSM y levanta Compose con el `image_tag` vigente.
- `deploy/deploy.sh <tag> <env> [--sin-migraciones]`:
  1. Regenera `.env` desde SSM y guarda el tag anterior.
  2. `docker compose pull`.
  3. Corre las migraciones como `steward_migraciones`.
  4. `docker compose up -d` y revisa `localhost:8000/api/health` con reintentos.
  5. Si funciona, escribe el tag en `/dsa/<env>/image_tag`. Si falla, regresa al tag anterior y termina con error.
- `scripts/runner/registrar.sh`: instala el runner en `/opt/actions-runner` como servicio, con un usuario `runner` en el grupo `docker` y las etiquetas `self-hosted,linux,dsa-dev`. Juan Pablo lo ejecuta una vez por Session Manager, porque el token de registro caduca pronto.
- **En la primera migración contra `dsa_dev`:** revisa si aparece el `WARNING` de la migración `0003` sobre `set_config`. En RDS el usuario maestro no es superusuario y ese `REVOKE` puede no aplicar. Avisa a Juan Pablo del resultado.
- **Listo cuando:** después de reiniciar el lab la app vuelve a levantarse sola; `deploy.sh` con un tag inexistente regresa a la versión anterior; cada integrante puede conectarse a RDS con su usuario y `sslmode=require`.

### Fase 5: pipelines de despliegue

**Secretos de GitHub necesarios:** `VERCEL_TOKEN`, `VERCEL_ORG_ID` y `VERCEL_PROJECT_ID`. Nada de AWS.

**`.github/workflows/deploy-dev.yml`** (en `push` a `dev` y `workflow_dispatch`; `concurrency: deploy-dev`):
1. `build`: matriz `backend` y `mcp` con `docker/build-push-action`; publica en GHCR los tags `<sha>` y `dev`.
2. `deploy-backend`: `runs-on: [self-hosted, dsa-dev]`, `environment: dev` (URL `https://api-dev.<DOMINIO>`). Ejecuta `/opt/dsa/deploy.sh <sha> dev`.
3. `deploy-frontend`: `vercel pull`, `vercel build` con `VITE_API_URL=https://api-dev.<DOMINIO>`, `vercel deploy --prebuilt` y `vercel alias set` hacia `dev.<DOMINIO>`.

**`.github/workflows/deploy-prod.yml`** (en `push` a `main` y `workflow_dispatch` con el input `version` para rollback; `concurrency: deploy-prod` sin cancelar en curso):
1. `verificar`:
   - Checkout con `fetch-depth: 2` y `DEV_SHA=$(git rev-parse HEAD^2)`; si no hay segundo padre, falla.
   - Revisa que existan las imágenes con `docker manifest inspect`.
   - Revisa con `gh api` que el último despliegue al environment `dev` de ese SHA terminó en `success`.
   - Calcula la versión siguiente (patch del último tag `v*`).
2. `promover`: `docker buildx imagetools create` agrega los tags `<version>` y `prod` a las imágenes de `DEV_SHA`.
3. `deploy-backend`: `runs-on: [self-hosted, dsa-dev]`, `environment: prod`.
   - `aws ssm send-command` con `AWS-RunShellScript` hacia `Key=tag:Env,Values=prod`, ejecutando `/opt/dsa/deploy.sh <version> prod`.
   - Espera el resultado y falla si no es `Success`.
4. `deploy-frontend`: checkout de `DEV_SHA`, build con `VITE_API_URL=https://api.<DOMINIO>` y `vercel deploy --prebuilt --prod` (`app.<DOMINIO>`).
5. `release`: `gh release create <version> --target <sha del merge> --generate-notes`.
6. **Rollback:** con `workflow_dispatch` y una `version` existente, salta `verificar` y `promover` y despliega esa versión.

**Seguridad:**
- Ningún workflow que use `self-hosted` se dispara con `pull_request`.
- Permisos mínimos por workflow: `contents: read`; `packages: write` solo en build; `deployments: write` donde haga falta.

- **Listo cuando:** un push a `dev` despliega solo; un PR de `dev` a `main` con merge commit despliega a prod la misma imagen; el rollback funciona.

### Fase 6: documentación

- `docs/ci-cd/flujo-de-ramas.md`: una página corta para el equipo sobre cómo trabajar con ramas por tarea, el PR a `dev` y el paso a `main`.
- `docs/ci-cd/acceso-base.md`: cómo conectarse a la base local y a RDS con DBeaver o pgAdmin (`sslmode=require`), qué puede hacer cada grupo y la regla de oro (estructura solo con migraciones; en prod nadie escribe a mano). Sin host ni contraseñas.
- `docs/ci-cd/runbook.md`:
  - Encender el lab y verificar la salud; ventanas de integración.
  - Cargar las credenciales del lab para Terraform.
  - Relanzar un despliegue que se quedó en cola.
  - Hacer rollback.
  - Cargar datos a dev y luego a prod con `make datos`.
  - Renovar la key de Tailscale y volver a registrar el runner.
  - Recrear todo si la cuenta del lab se reinicia, y en qué orden.
  - **Cierre del 24 de noviembre:** RDS privada, Cognito (`AUTH_MODE=cognito`) y quitar la restricción por IP del ALB de prod.

---

## 6. Pasos manuales de Juan Pablo

Claude Code no puede hacerlos; solo prepara scripts e instrucciones.

- Aprobar la reorganización de la Fase 0 con Iris y Mario.
- Comprar el dominio y crear en el registrador los CNAME: validación de ACM, `api` y `api-dev` hacia el ALB, `app` y `dev` hacia Vercel.
- Pegar las credenciales del lab para Terraform en cada sesión.
- Generar la auth key de Tailscale (reutilizable, no efímera, `tag:aws`), configurar la ACL `tag:aws → tag:gpu:11434` y guardar la key en SSM.
- Ejecutar `scripts/db/crear-bases.sh` y repartir por mensaje privado las contraseñas personales.
- Registrar el runner self-hosted.
- Crear el proyecto en Vercel y los secretos `VERCEL_*` en GitHub.
- Hacer públicos los paquetes de GHCR después del primer push.
- Revisar y ejecutar `scripts/github/configurar-repo.sh`.
- Verificar en el lab que ACM, Cognito y SSM Run Command funcionan, y qué cobra con el lab apagado.

## 7. Calendario

| Semana | Fases | Meta |
|---|---|---|
| 10 al 16 de nov | 0, 1, 2 y el inicio de la 3 | Repo reorganizado, entorno local para todos, CI y reglas; dominio comprado |
| 17 al 23 de nov | 3, 4 y 5 | AWS completo, base con usuarios, despliegue automático a dev y prod |
| 24 al 30 de nov | 6 y cierre | Cognito, RDS privada, documentación; código congelado alrededor del 27 |
