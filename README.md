# 🎁 Amigo Secreto · Steam Edition

Aplicación web para organizar un **amigo secreto entre jugadores de Steam**: los participantes se
inscriben con un formulario, reciben por correo sus credenciales, y cada uno consulta en la web a
quién le regala, junto con su perfil de Steam, su wishlist y los géneros que disfruta.

🔗 **Demo en producción:** <https://amigo-secreto-4gmz.onrender.com/>
📦 **Repositorio:** <https://github.com/otakurux/amigo-secreto>

> La demo corre en el plan gratuito de Render: si nadie la visita durante un rato, la primera carga
> puede tardar alrededor de un minuto mientras el servicio se reactiva.

---

## Contenido

1. [Qué hace](#qué-hace)
2. [Flujo de trabajo](#flujo-de-trabajo)
3. [Servicios y tecnologías](#servicios-y-tecnologías)
4. [Estructura del proyecto](#estructura-del-proyecto)
5. [Modelo de datos y sorteo](#modelo-de-datos-y-sorteo)
6. [Seguridad](#seguridad)
7. [API](#api)
8. [Variables de entorno](#variables-de-entorno)
9. [Ejecución local](#ejecución-local)
10. [Despliegue en Render](#despliegue-en-render)
11. [Tests](#tests)
12. [Limitaciones conocidas](#limitaciones-conocidas)

---

## Qué hace

**Para los participantes** (`/`)
- Inician sesión con su **usuario, código único y PIN** (los reciben por correo).
- Ven el nombre de su amigo secreto, su usuario y perfil de Steam, el enlace a su wishlist, sus
  géneros favoritos y lo que **no** quiere recibir (`/gift`).

**Para el organizador** (`/admin`, protegido con un token)
- Ver estadísticas y la lista de participantes, sin que el panel exponga quién regala a quién.
- **Procesar** las respuestas del formulario, **cargarlas** a PostgreSQL y recrear las tablas si hace falta.
- Agregar participantes por **CSV** o de forma manual.
- **Ejecutar o reiniciar el sorteo** y verificar su integridad.
- **Enviar las credenciales por correo** a todos, solo a los pendientes o a un participante.

**Reglas del evento** (las que muestra la página): presupuesto de **5 a 6 USD**, compra solo durante
la llamada grupal en vivo y regalo anónimo hasta el final.

---

## Flujo de trabajo

```mermaid
flowchart LR
    A["Google Forms"] --> B["Google Sheets"]
    B -->|"exporta .xlsx"| C["Procesar: validar y generar credenciales"]
    C -->|"CSV"| D["Cargar a PostgreSQL (PIN hasheado y cifrado)"]
    D --> E["Enviar credenciales por correo"]
    D --> F["Ejecutar sorteo"]
    E --> G["El participante consulta su amigo secreto"]
    F --> G
```

El organizador puede hacer cada paso desde el panel `/admin` o desde la terminal
(ver [Ejecución local](#ejecución-local)).

---

## Servicios y tecnologías

### Servicios externos

| Servicio | Para qué se usa |
|---|---|
| **Render · Web Service** (Python, plan gratuito) | Aloja la API y el frontend. Se despliega con `render.yaml` y usa `/api/health` como health check. |
| **Render · PostgreSQL** (plan gratuito, región Oregon) | Guarda participantes, asignaciones y metadatos del sorteo. |
| **Google Forms + Google Sheets** | Formulario de inscripción. La hoja de respuestas se descarga como `.xlsx` desde su URL de exportación, por lo que debe estar compartida como *"cualquiera con el enlace puede ver"*. |
| **Gmail (SMTP)** | Envío de credenciales por defecto: `smtp.gmail.com:587` con STARTTLS y una *contraseña de aplicación*. |
| **Brevo (API HTTPS)** | Alternativa opcional al SMTP, se activa con `BREVO_API_KEY`. Necesaria en Render gratis, que bloquea los puertos SMTP 25, 465 y 587. |

Steam **no se consulta por API**: el perfil y la wishlist se guardan como enlaces que escribe cada participante en el formulario.

### Tecnologías

| Capa | Tecnología |
|---|---|
| Backend | Python 3, **FastAPI**, **Uvicorn** |
| Base de datos | **PostgreSQL 16**, cliente `psycopg` 3 |
| Procesamiento de datos | **pandas**, **openpyxl** |
| Autenticación | **PyJWT** (sesiones), `hashlib` SHA-256 (verificación de PIN) |
| Cifrado | **cryptography** (Fernet) para el PIN que se reenvía por correo |
| Frontend | HTML, CSS y JavaScript sin framework ni paso de build (`static/`) |
| Desarrollo local | **Docker Compose** (PostgreSQL) y `python-dotenv` |
| Pruebas | **pytest**, `pytest-mock`, `pytest-cov`, `httpx` |

---

## Estructura del proyecto

```
amigo-secreto/
├── src/
│   ├── api/
│   │   ├── app.py             # App FastAPI + páginas estáticas (/, /gift, /admin)
│   │   ├── deps.py            # Dependencias: BD y usuario/admin autenticado
│   │   ├── security.py        # Emisión y verificación de JWT
│   │   └── routes/            # auth.py · participant.py · admin.py
│   ├── admin.py               # Lógica del panel (estadísticas, integridad, altas)
│   ├── config.py              # Lectura de variables de entorno
│   ├── crypto.py              # Cifrado Fernet del PIN
│   ├── db.py                  # Conexión a PostgreSQL
│   ├── loader.py              # CSV → PostgreSQL (crea el esquema y la vista del admin)
│   ├── mailer.py              # Envío de credenciales (SMTP o API de Brevo)
│   ├── processor.py           # Excel → validación → CSV con credenciales
│   └── sorteo.py              # Algoritmo del sorteo
├── static/                    # Frontend: index.html, gift.html, admin.html, css/, js/
├── test/                      # Suite de pytest
├── data-processing.py         # CLI: procesar el Excel
├── data-load.py               # CLI: cargar a PostgreSQL (--recreate)
├── sorteo.py                  # CLI: sorteo (--info, --reset)
├── email-sender.py            # CLI: enviar credenciales
├── check_db.py                # Diagnóstico rápido de la base de datos
├── run.py                     # Servidor local con recarga automática
├── docker-compose.yml         # PostgreSQL 16 para desarrollo
├── render.yaml                # Blueprint de despliegue en Render
└── .env.example               # Plantilla de configuración
```

---

## Modelo de datos y sorteo

**Tablas**
- `participantes`: usuario, nombre, email, WhatsApp, datos de Steam, géneros, `no_recibir`,
  `ampliacion` (cuánto estaría dispuesto a subir el presupuesto), `codigo`, `pin_hash`,
  `pin_encrypted`, `asignado_a` y `email_sent_at`.
- `sorteo_meta`: fecha, total de participantes y semilla del último sorteo.
- Vista `admin_participants_view`: lo que ve el panel. **Excluye** `asignado_a` y los datos del PIN;
  solo indica con un booleano si ya hay asignación.

**Cómo se hace el sorteo** (`src/sorteo.py`)
1. Toma los usuarios ordenados y los mezcla con una semilla aleatoria (`secrets.token_hex(32)`).
2. Cada persona regala a la siguiente en la lista mezclada, y la última a la primera, formando un
   **ciclo único**. Así nadie se toca a sí mismo y cada uno da y recibe exactamente un regalo.
3. Guarda las asignaciones y la semilla. Si ya existen asignaciones, no deja sortear de nuevo hasta
   reiniciarlas. Se necesitan al menos 2 participantes.

**Credenciales** (`src/processor.py`)
- Usuario derivado de la parte del correo anterior al `@` (en minúsculas y solo letras y números), con sufijo numérico si se repite.
- Código único de 8 caracteres con formato `XXXX-XXXX`, sin letras ambiguas (`0/O`, `1/I`).
- PIN de 4 dígitos generado con `secrets`.

---

## Seguridad

- **Participantes:** usuario + código + PIN. La sesión es un JWT que dura 24 horas.
- **Organizador:** token de administrador comparado con `hmac.compare_digest`. La sesión es un JWT de 8 horas.
- **PIN:** se guarda su hash SHA-256 para validar el acceso y una copia cifrada con **Fernet**
  (`PIN_ENCRYPTION_KEY`) únicamente para poder reenviar el correo.
- **Privacidad del sorteo:** el panel no muestra las asignaciones. La consulta de credenciales de un
  participante está desactivada por defecto (`ALLOW_ADMIN_PREVIEW=false`).
- **Secretos:** se leen solo de variables de entorno; `.env` está en `.gitignore`.
- **`credenciales.csv`:** contiene los PINs en texto plano. Repártelos por un canal privado y **bórralo**
  después.

---

## API

Documentación interactiva de FastAPI en `/docs`.

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/api/health` | Health check |
| POST | `/api/auth/participant/login` | Login de participante (usuario, código, PIN) |
| POST | `/api/auth/admin/login` | Login del organizador (token) |
| GET | `/api/me/assignment` | Mi amigo secreto *(participante)* |
| GET | `/api/admin/stats` | Estadísticas *(admin)* |
| GET | `/api/admin/participants` · `/{usuario}` | Lista y detalle *(admin)* |
| GET | `/api/admin/integrity` | Verificación de integridad del sorteo *(admin)* |
| POST | `/api/admin/sorteo/run` · `/reset` | Ejecutar o reiniciar el sorteo *(admin)* |
| POST | `/api/admin/emails/send` | Enviar credenciales: `mode` = `all`, `pending` u `one`, con `dry_run` opcional *(admin)* |
| POST | `/api/admin/data/process` | Ejecuta `data-processing.py` *(admin)* |
| POST | `/api/admin/data/load` | Ejecuta `data-load.py`; con `{"recreate": true}` borra y recrea las tablas *(admin)* |
| POST | `/api/admin/participants/upload` · `/upload-csv` | Alta manual o por CSV *(admin)* |
| GET | `/api/admin/credentials/{usuario}` | Ver credenciales; requiere `ALLOW_ADMIN_PREVIEW=true` *(admin)* |

---

## Variables de entorno

Copia `.env.example` a `.env` y complétalo. En Render se cargan en *Environment*.

| Variable | Obligatoria | Descripción |
|---|:---:|---|
| `DATABASE_URL` | ✅ | Cadena de conexión a PostgreSQL. En Render se enlaza sola desde `render.yaml`. |
| `JWT_SECRET` | ✅ | Secreto para firmar los JWT, de al menos 64 caracteres. Render lo genera. |
| `ADMIN_TOKEN` | ✅ | Token para entrar al panel `/admin`. |
| `PIN_ENCRYPTION_KEY` | ✅ | Clave Fernet de 44 caracteres. **No la cambies** después de cargar datos o los PINs cifrados no podrán descifrarse. |
| `FILE_ID` | ✅ | ID de la hoja de Google Sheets con las respuestas. |
| `EXPORT_FORMAT` | | Formato de descarga. Por defecto `xlsx`. |
| `APP_URL` | ✅ | URL pública, usada en el enlace de los correos. Si falta, el enlace apunta a `localhost`. |
| `EMAIL_ENABLED` | | `true` para enviar correos reales. Por defecto `false`. |
| `SMTP_HOST` · `SMTP_PORT` · `SMTP_USE_TLS` | | Servidor SMTP. Por defecto `smtp.gmail.com`, `587` y `true`. |
| `SMTP_USER` · `SMTP_PASSWORD` | | Cuenta SMTP. En Gmail usa una *contraseña de aplicación*. |
| `SMTP_FROM` | ✅ | Remitente: `correo@x.com` o `Nombre <correo@x.com>`. Con Brevo debe ser un remitente verificado. |
| `BREVO_API_KEY` | | Si está definida, se envía por la API de Brevo en lugar de SMTP. |
| `ALLOW_ADMIN_PREVIEW` | | `true` habilita ver credenciales desde el panel. Por defecto `false`. |
| `DATA_DIR` | | Carpeta de los CSV. `data` en local, `/tmp/data` en Render. |

Para generar las claves:

```bash
# PIN_ENCRYPTION_KEY
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
# JWT_SECRET
python -c "import secrets; print(secrets.token_urlsafe(64))"
```

---

## Ejecución local

**Requisitos:** Python 3.10 o superior y Docker (para PostgreSQL).

```bash
git clone https://github.com/otakurux/amigo-secreto.git
cd amigo-secreto

python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env               # edita el .env con tus valores
docker compose up -d               # PostgreSQL local en el puerto 5432
```

En el `.env`, la base local del `docker-compose.yml` corresponde a:

```
DATABASE_URL=postgresql://amigo:amigo_dev_pass@localhost:5432/amigo_secreto
```

Con la base de datos arriba, cada paso se puede hacer por terminal o desde el panel:

```bash
python data-processing.py          # Excel de Google Sheets → CSV con credenciales
python data-load.py                # CSV → PostgreSQL (crea el esquema)
python data-load.py --recreate     # borra y recrea las tablas antes de cargar
python email-sender.py --dry-run   # simula el envío (sin --dry-run envía de verdad)
python sorteo.py                   # ejecuta el sorteo (--info para ver el estado, --reset para reiniciar)
python run.py                      # levanta la web en http://localhost:8000
```

Opciones de `email-sender.py`: `--to <correo>` (un solo destinatario), `--all` (incluye a quienes ya
recibieron), `--limit N` y `--no-mark` (no marca como enviado).

> `data-load.py` sin `--recreate` falla si los participantes ya existen. Usa `--recreate` para
> reemplazarlos, teniendo en cuenta que también borra el sorteo ya hecho.

---

## Despliegue en Render

1. Sube el repositorio a GitHub.
2. En Render: **New → Blueprint** y selecciona el repo. `render.yaml` crea el servicio web y la base
   PostgreSQL, y conecta `DATABASE_URL` automáticamente.
3. En el servicio, en **Environment**, completa las variables marcadas con `sync: false`:
   `ADMIN_TOKEN`, `PIN_ENCRYPTION_KEY`, `FILE_ID`, `APP_URL`, `SMTP_FROM` y los datos de envío
   (`SMTP_USER` y `SMTP_PASSWORD`, o `BREVO_API_KEY`).
4. Entra a `https://<tu-servicio>.onrender.com/admin` y sigue este orden: **Procesar → Cargar →
   Ejecutar sorteo → Enviar credenciales**.

### Qué implica el plan gratuito de Render

- **El servicio se duerme tras 15 minutos sin tráfico** y tarda cerca de un minuto en reactivarse.
- **El sistema de archivos es efímero:** por eso `DATA_DIR=/tmp/data`. Los CSV se pierden al reiniciar;
  la fuente de verdad es PostgreSQL.
- **La base gratuita expira a los 30 días de creada**, con 14 días de gracia para pasarla a un plan de
  pago antes de que se borre. Planifica la fecha del evento con eso en mente.
- **Los puertos SMTP están bloqueados** (25, 465 y 587). Para enviar correos desde Render gratis usa
  `BREVO_API_KEY`, o envía desde tu computadora con `python email-sender.py` apuntando a la base.

Más detalles en la [documentación de Render](https://render.com/docs/free).

---

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest -q
```

La suite (más de 130 tests) cubre el procesamiento del Excel, la carga, el sorteo, el panel de
administración, el envío de correos y la API. Usa mocks, así que no necesita una base de datos real.

---

## Limitaciones conocidas

- **Pensado para grupos pequeños y de confianza.** El PIN es de 4 dígitos y se guarda con SHA-256 sin
  sal, así que no protege frente a alguien con acceso directo a la base de datos. Esa persona también
  podría ver las asignaciones, porque el panel las oculta pero la base de datos las contiene.
- **Los encabezados del formulario deben coincidir exactamente** con los de `COLUMNS_MAP` en
  `src/processor.py`. Si cambias las preguntas del formulario, actualiza ese mapa.
- **Un sorteo por evento.** Para repetirlo hay que reiniciar las asignaciones; *Recrear y cargar*
  borra además todos los datos.
- **Solo se lee la primera hoja** del Excel exportado.
