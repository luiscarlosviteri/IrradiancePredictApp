# Landsat CRISP-DM · Aplicación web

Aplicación Flask para construir modelos de regresión con SVR y kernels de Belanche, aplicando la metodología CRISP-DM sobre datos Landsat. Permite cargar un CSV de muestras y un shapefile del territorio, preparar los datos, entrenar y comparar modelos, generar mapas por kriging y publicarlos.

Interfaz en español con el estilo institucional de UNIR (texto negro, Plus Jakarta Sans, cabecera blanca con el logotipo oficial, franja azul, barra de navegación negra y pie negro).

## Requisitos

- Python 3.11 o superior.
- Conexión a internet para cargar Bootstrap, Font Awesome, Highcharts, la tipografía y Google Maps.
- Un administrador con correo y contraseña (ver «Crear el administrador»).
- Clave de la API de Google Maps JavaScript (opcional en desarrollo; sin ella el mapa muestra un aviso).

## Instalación

### Windows (PowerShell)

```powershell
cd app_web
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

Si PowerShell bloquea la activación del entorno, ejecute una vez `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

### Linux (y macOS)

```bash
cd app_web
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Las dependencias geoespaciales (`rasterio`, `pyogrio`, `pyproj`, `shapely`) se instalan como ruedas precompiladas. No se requiere GDAL del sistema ni `osgeo`.

## Configuración del archivo .env

Edite `.env` con estos valores:

| Variable | Uso |
|---|---|
| `SECRET_KEY` | Clave larga y aleatoria de Flask. Obligatoria fuera de desarrollo. |
| `JWT_SECRET` | Clave que firma los tokens (HS256). Al menos 32 bytes; obligatoria fuera de `DEBUG`. Genérela con `python -c "import secrets; print(secrets.token_urlsafe(48))"`. |
| `JWT_EXPIRES_HOURS` | Duración de la sesión en horas (8 por defecto). |
| `JWT_ISSUER` | Emisor de los tokens (`landsat-unir` por defecto). |
| `COOKIE_SECURE` | `true` envía la cookie de sesión solo por HTTPS. Vacío equivale a `true` fuera de `DEBUG`. |
| `TRUST_PROXY` | `true` si la aplicación está detrás de un proxy inverso que reenvía la IP real del cliente. |
| `LOGIN_MAX_ATTEMPTS` y `LOGIN_WINDOW_MIN` | Intentos fallidos permitidos (5 por defecto) dentro de la ventana en minutos (15 por defecto), por correo y por IP. |
| `ADMIN_EMAIL` y `ADMIN_PASSWORD` | Administrador inicial. Se crea al arrancar solo si no existe ningún usuario con contraseña. |
| `DEBUG` | `true` activa el modo de desarrollo. En producción use `false`. |
| `GOOGLE_MAPS_API_KEY` | Clave de la API de Google Maps JavaScript. |
| `DATABASE_URL` | Vacío usa SQLite en `instance/app.db`. Acepta otra URL de SQLAlchemy. |
| `MAX_UPLOAD_MB` | Tamaño máximo de cualquier subida (por defecto 50). |
| `MAX_CSV_MB` | Tamaño máximo de un CSV (por defecto 20). |
| `JOB_EXECUTOR` | `process` (producción) o `thread`. |
| `JOB_WORKERS` | Procesos de cálculo en paralelo (por defecto 2). |
| `APP_NAME` | Nombre que aparece en la barra superior. |

### Crear el administrador

El acceso es con correo y contraseña. Hay dos formas de crear el primer administrador:

- **Orden de línea (recomendado)**, con el entorno activado:

  ```bash
  flask --app wsgi crear-admin --email admin@unir.net --nombre "Nombre Apellido"
  ```

  La contraseña se pide de forma oculta y con confirmación (mínimo 10 caracteres). Si el correo ya existe, se actualiza la contraseña y se cierran todas sus sesiones. `--nombre` es opcional.

- **Variables `ADMIN_EMAIL` y `ADMIN_PASSWORD`** en `.env`: al arrancar, si no hay ningún usuario con contraseña, se crea ese administrador. Fuera de `DEBUG` no se crea si la contraseña empieza por `cambie`.

### Acceso y sesión

- La entrada está en `/auth/login`. El token JWT se guarda en la cookie `access_token` (HttpOnly, SameSite=Lax) durante `JWT_EXPIRES_HOURS` horas.
- **Cerrar sesión** revoca el token. **Cambiar contraseña** (`/auth/password`) cierra las demás sesiones.
- Para clientes externos existe un token Bearer:

  ```bash
  curl -X POST http://127.0.0.1:5000/api/auth/token -H "Content-Type: application/json" \
       -d '{"email":"admin@unir.net","password":"su-contraseña"}'
  ```

  La respuesta trae `access_token`; úselo en la cabecera `Authorization: Bearer <token>`. Las peticiones con Bearer no necesitan token CSRF.

Las cuentas creadas antes de este cambio (inicio con Google) no tienen contraseña: cree una con `crear-admin` antes de entrar.

### Clave de Google Maps

1. En Google Cloud, habilite **Maps JavaScript API** y cree una clave de API.
2. Restrinja la clave por **referente HTTP** con, por ejemplo, `http://127.0.0.1:5000/*` y el dominio de producción.
3. Copie la clave a `GOOGLE_MAPS_API_KEY`.

## Ejecución

Desarrollo:

```bash
python run.py
```

Abra `http://127.0.0.1:5000/auth/login` e ingrese con el correo y la contraseña del administrador creado.

Producción:

- Linux: `gunicorn -w 2 -b 0.0.0.0:8000 wsgi:app`
- Windows: `waitress-serve --listen=0.0.0.0:8000 wsgi:app`

Pruebas automáticas:

```bash
python -m pytest
```

## Uso paso a paso

La barra de fases de cada proyecto guía el flujo. Cada fase se completa antes de avanzar a la siguiente.

### 1. Entendimiento del negocio

1. Entre con su cuenta de administrador y pulse **Nuevo proyecto**.
2. Indique el nombre (único), la variable objetivo, las unidades y el territorio.
3. En la ficha del proyecto puede editarlo, archivarlo y revisar la bitácora.

### 2. Entendimiento de los datos

Use las pestañas de la página:

1. **CSV**: suba el archivo de muestras (separador `,` o `;`). Se muestra una vista previa de 20 filas.
2. **Mapeo**: revise las columnas X/Y detectadas automáticamente, el SRS (EPSG:3857 en metros o EPSG:4326 en grados), la variable objetivo y las variables predictoras. Pulse **Confirmar mapeo**. Si aparece el aviso de nombres invertidos, verifique que X corresponda a la longitud o al este.
3. **Shape**: suba el shapefile del territorio como `.zip` o como los archivos `.shp`, `.shx`, `.dbf` y `.prj` sueltos. Si falta el `.prj`, indique el EPSG de las coordenadas.
4. **Malla**: puede subir un CSV de malla de predicción o generar una malla regular dentro del shape indicando la resolución en metros. Una malla de más de 250 000 puntos genera una advertencia de tiempo de cálculo.
5. **EDA**: estadística descriptiva, histogramas, boxplots, correlación y dispersión frente al objetivo.
6. **Mapa**: muestre el polígono, las muestras y, si lo desea, una submuestra de la malla.

### 3. Preparación de los datos

1. Elija las variables predictoras.
2. Defina el tratamiento de nulos (eliminar, imputar media o mediana), de outliers (ninguno, IQR o z-score), el escalador por defecto, la proporción de prueba y la semilla.
3. Pulse **Preparar datos**. Cada ejecución crea una versión nueva. Puede activar cualquier versión anterior desde la tabla.

El escalador no se aplica en esta fase. Se ajusta solo dentro del entrenamiento para evitar fuga de datos.

### 4. Modelado

Tres formas de crear modelos:

- **Manual**: elija escalador, kernel y parámetros (C, gamma, coef0, degree, epsilon). Para el caso de referencia use escalador `minmax`, kernel `triangle`, `C = 7742.64` y `gamma = 78.476`. El campo de ayuda indica qué parámetros usa cada kernel.
- **Búsqueda aleatoria**: elija escaladores, kernels, número de iteraciones y pliegues de validación cruzada. La búsqueda se ejecuta en segundo plano con barra de progreso y botón **Cancelar**. Los kernels que no son válidos con los datos escalados se omiten y se registran en la bitácora del trabajo.
- **Importar CSV**: cargue el `regresor_search.csv` generado por el notebook. Los modelos importados no tienen archivo entrenado; puede reentrenarlos desde la tabla.

La tabla de modelos permite reentrenar o eliminar cada entrada.

### 5. Evaluación

1. Ordene la tabla comparativa pulsando los encabezados (R², RMSE, MAE, tiempo, etc.).
2. Elija un modelo en el selector para ver real frente a predicho, residuos, histograma de residuos y el mapa de predicción en las muestras.
3. Pulse **Seleccionar** en el modelo que usará el despliegue. Solo se pueden seleccionar modelos con archivo entrenado.

### 6. Despliegue

1. Marque las capas que desea generar: **Predicho** (predicción del modelo sobre la malla) y/o **Original** (kriging de los valores medidos).
2. Elija el variograma, el número de intervalos (nlags) y el tamaño de bloque. Pulse **Ejecutar kriging**. El cálculo se hace en segundo plano y puede cancelarse.
3. Cuando termine, seleccione la capa en el mapa y ajuste la opacidad. Revise el variograma ajustado y la diferencia media entre ambas capas.
4. Descargue cada capa en **PNG**, **GeoTIFF EPSG:3857**, **GeoTIFF EPSG:4326** o **KMZ** (para Google Earth).
5. Para publicar, indique título y descripción y pulse **Publicar**. Aparece el enlace `/p/<slug>`, que cualquier persona puede abrir sin iniciar sesión. Use **Despublicar** para retirarlo.

## Seguridad

- **Contraseñas**: se guardan con hash (scrypt, o PBKDF2 si el sistema no lo soporta). Mínimo 10 caracteres.
- **Tokens JWT** (HS256) con `iss`, `exp`, `jti`, `csrf` y `ver`. Se aceptan desde la cookie o desde `Authorization: Bearer`. Los tokens firmados con otra clave, alterados, caducados o sin claims obligatorios se rechazan.
- **Revocación**: al cerrar sesión se registra el `jti` del token. Al cambiar la contraseña se incrementa `token_version` y todos los tokens anteriores dejan de valer. Un usuario desactivado (`is_active` falso) no puede usar ningún token.
- **Cookie**: HttpOnly y SameSite=Lax. Con `COOKIE_SECURE=true` (por defecto fuera de `DEBUG`) solo viaja por HTTPS. **En producción use HTTPS obligatoriamente.**
- **CSRF**: cada formulario y cada petición que modifica datos envía un token (cabecera `X-CSRF-Token` o campo `csrf_token`). Las peticiones con Bearer quedan exentas.
- **Límite de intentos**: tras `LOGIN_MAX_ATTEMPTS` fallos por correo e IP dentro de `LOGIN_WINDOW_MIN` minutos, la respuesta es 429. El error de credenciales es genérico y no revela si el correo existe.
- **Secretos**: fuera de `DEBUG` la aplicación no arranca si `JWT_SECRET` tiene menos de 32 bytes o es el valor de ejemplo.
- **Cabeceras**: `X-Frame-Options: DENY` salvo en el mapa público (`SAMEORIGIN`), `Referrer-Policy: same-origin` y `Cache-Control: no-store` en las páginas de administración.
- **Proxy inverso**: con `TRUST_PROXY=true` se usa la IP reenviada para el límite de intentos. Actívelo solo detrás de un proxy de confianza.
- **Actualización desde la versión con Google**: haga una copia de `instance/app.db` antes de arrancar. La aplicación añade automáticamente las columnas nuevas; después cree el administrador con `crear-admin`.

## Estructura del proyecto

- `app/`: paquete de la aplicación (blueprints, servicios, modelos, trabajos en segundo plano, plantillas y estáticos).
- `app/ml/`: kernels de Belanche, estimador `KSVR`, preparación, métricas y búsqueda.
- `app/geo/`: CRS, shapes, autodetección de mapeo, malla, kriging, colores, raster y exportación.
- `instance/projects/<id>/`: archivos de cada proyecto (crudos, datos preparados, modelos, mapas).
- `tests/`: pruebas automáticas.

## Notas

- Los datos y modelos se guardan en `instance/`. Haga copias de seguridad de esa carpeta y de la base de datos.
- Los gráficos usan Highcharts, que tiene licencia no comercial y académica. El uso comercial requiere una licencia de Highsoft.
