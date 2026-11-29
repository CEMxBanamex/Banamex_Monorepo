# Contenido común: presentación de la demo (25 nov. 2026)

Brief compartido por las 5 versiones. Todas usan **el mismo contenido** y cambian solo el diseño.
Idioma: **español de México**. Público: socio formador (banco) y profesores del Tec. Modo: **speaker-led / baja densidad** (una idea por lámina, texto grande, pocas viñetas). Duración objetivo: 12 a 15 min con demo en vivo.

## Reglas para quien genere una versión
- Sigue la skill `frontend-slides` (Phase 3): un solo HTML autocontenido, escenario fijo 1920×1080, incluye **completo** `viewport-base.css` de la skill, lee `html-template.md` y `animation-patterns.md`.
- Las imágenes viven en `recursos/` y se referencian **con ruta relativa** (`recursos/archivo.png`). No las conviertas a base64.
- **Logos obligatorios** (Banamex y Tec), integrados a la estética:
  - `recursos/banamex-logo.svg`: logo actual completo (símbolo rojo `#ff1b44` + palabra en `#003746`). Para fondo oscuro, usa `filter: brightness(0) invert(1)` (blanco) o pon el logo sobre una placa clara.
  - `recursos/banamex-simbolo.png`: solo el símbolo rojo (sirve como elemento gráfico grande, marca de agua o viñeta).
  - `recursos/tec-logo.svg`: antorcha del Tec en círculo azul `#0658a6` (cuadrado). En fondo oscuro, el mismo filtro a blanco o déjalo a color sobre placa.
  - Mínimo: en la portada y en el cierre ambos logos, con el mismo peso visual. Opcional: versión pequeña en el pie de las láminas de contenido.
- Capturas reales de la app (modo oscuro, 1900×~930):
  - `recursos/captura-login.png`: pantalla de inicio.
  - `recursos/captura-bandeja-chat.png`: bandeja de casos con el asistente abierto.
  - `recursos/captura-subir-caso.png`: subir caso (XML, PDF, JPG, PNG).
  - `recursos/captura-detalle-hallazgos.png`: detalle del caso: documento original y hallazgos con regla, versión y política.
  - Muéstralas dentro de un marco de navegador o dispositivo hecho en CSS, con la barra de URL `dev.cem-steward.online`.
- `recursos/arquitectura.webp`: diagrama del **diseño inicial** (ALB, ASG, Cognito, Nginx, LSTM). **Ya no es la arquitectura actual.** Úsalo solo si haces la lámina opcional "Diseño inicial → lo que construimos"; el diagrama de la arquitectura actual se dibuja en HTML/SVG con los datos de abajo.
- **No inventes cifras.** Usa solo los números de este documento. Donde dice `⟨por medir⟩`, ponlo en la lámina tal cual, con un estilo discreto que se note que falta (el equipo lo edita con la edición en línea, tecla E).
- Notas del presentador: ponlas como comentario HTML `<!-- NOTAS: ... -->` dentro de cada lámina.
- No pongas en las láminas nada sobre la rúbrica, "versión A", el nombre del estilo ni rutas de archivos.
- Verifica con capturas reales (Playwright) que nada se desborde ni se encime, en 1920×1080 y en 1280×720.

## Datos verificados (fuentes: vault del proyecto y repo, 25 nov.)
- App en dev: `https://dev.cem-steward.online` (funciona de punta a punta con datos sintéticos).
- Flujo: subir a S3 → lectura con **Qwen3-VL 4B** (imagen o PDF) o **con código** (XML CFDI 4.0, sin modelo) → **21 reglas deterministas** (15 de facturas, 6 de registros) + políticas por RAG → hallazgos explicados → **decide el analista** → bitácora.
- **16 s** por factura de punta a punta en dev (95 s la primera, cuando carga el modelo). XML CFDI: **5 s**.
- Lectura con Qwen3-VL en 39 facturas: **precisión 95.8 %**, **recuperación 91.3 %**, mediana **18.7 s**. Gemma3 4B (el modelo anterior): 68.3 % y 59.6 %.
- RAG de políticas: **acierto@1 94 %**, **acierto@5 97 %**.
- Validador de reglas: **39 de 39** casos de evaluación correctos.
- Asistente (chat): **8 de 8** preguntas del guion respondidas con su herramienta y su fuente, en **2 a 5 s**.
- Arquitectura actual:
  - Frontend React (Vite) en **Vercel**.
  - **EC2** con Docker Compose y **Caddy** (HTTPS): API **FastAPI** con dos grafos **LangGraph**:
    - Grafo de casos: **extractor → validador → redactor**, con pausa (checkpoint) para la decisión humana.
    - Grafo del chat: un **agente que planea** (el modelo elige la herramienta, el código valida, el modelo redacta solo con el resultado) y atiende gobernanza, casos y analista de datos.
  - Servidor **MCP** con **8 herramientas de solo lectura** (consultar_caso, buscar_facturas, consultar_bitacora, buscar_politicas, consultar_glosario, consultar_calidad, obtener_metrica, extraer_campos_factura), con identidad firmada en cada llamada.
  - **RDS PostgreSQL + pgvector** (datos, bitácora, embeddings, seguridad por fila) y **S3** (archivos, subida directa con URL prefirmada).
  - Modelos **locales** con **Ollama** en laptops del equipo con GPU, por **Tailscale**: `qwen3-vl:4b-instruct` (visión y chat) y `embeddinggemma:300m` (embeddings).
  - CI/CD: GitHub Actions, imágenes en GHCR, Terraform, ramas tarea → dev → main.
- Costo real del piloto en AWS: **11 a 13 USD** del 17 al 30 de nov. (presupuesto con alertas en 8, 14 y 20 USD).
- Políticas fundamentadas en normas públicas del SAT: **CFF art. 29-A**, **Anexo 20 (CFDI 4.0)** y **lista 69-B** (emisores con operaciones simuladas). Gobernanza basada en DAMA-DMBOK.
- Equipo 1: Juan Pablo, Iris, Mario, Carlos Delgado, Carlos Ramos, Yael y Mauricio.

## Guion de láminas (14)

### 1. Portada
- Título: **Data Steward Agéntico**
- Subtítulo: *Revisión de facturas con IA que recomienda. La persona decide.*
- Línea: Equipo 1 · Tecnológico de Monterrey × Banamex · 25 de noviembre de 2026
- Logos de Banamex y Tec.
<!-- NOTAS: Presentarse en 10 s y pasar al problema. -->

### 2. El problema
- Titular: **Revisar facturas a mano es lento, se escapan errores y no deja rastro.**
- 3 o 4 ejemplos breves de lo que se escapa: el total no cuadra con subtotal + IVA · tasa de IVA no válida · falta el RFC del emisor · factura duplicada · proveedor en la lista 69-B del SAT.
- Pie: Cada factura debe cumplir el CFF art. 29-A y el Anexo 20 del SAT.

### 3. Impacto para el banco
- Número grande: **16 s** por factura, de la carga a la recomendación (medido en dev).
- Comparación: revisión manual **⟨por medir⟩ min** por factura.
- Escenario ilustrativo (marcarlo como *supuesto*): con **10,000 facturas al mes**, cada minuto ahorrado por factura libera **≈ 167 horas de analista al mes**.
- Además: 21 reglas aplicadas siempre igual y cada decisión con su evidencia en la bitácora.
<!-- NOTAS: El tiempo manual se mide hoy: 2 o 3 personas cronometran 5 facturas. Si no da tiempo, decir que la línea base es el primer paso del piloto. -->

### 4. La solución en una frase
- Frase grande: **El agente recomienda. La persona decide.**
- Tres puntos: Cada hallazgo trae evidencia, regla y versión · Todo queda en la bitácora · El agente no puede liberar pagos (no existe esa herramienta).

### 5. Cómo funciona
- Flujo de 6 pasos en línea: **Subir** (S3) → **Leer** (Qwen3-VL o XML sin modelo) → **Validar** (21 reglas + políticas) → **Explicar** (redactor) → **Decidir** (analista) → **Auditar** (bitácora).
- Imagen: `captura-subir-caso.png` en marco de navegador.

### 6. Arquitectura
- Diagrama propio (HTML/SVG) de la arquitectura actual, en capas: Usuario → Frontend (Vercel) → API FastAPI + LangGraph (2 grafos) → MCP (8 herramientas de solo lectura) → PostgreSQL + pgvector · S3; al lado, Modelos locales (Ollama: Qwen3-VL 4B, embeddinggemma) por Tailscale. Pequeña franja: Terraform · GitHub Actions · GHCR.
- Etiqueta con el enlace `dev.cem-steward.online`.

### 7. Por qué la diseñamos así
Tabla o tarjetas *decisión → por qué*:
- **Reglas en código, no en el modelo** → resultados repetibles y auditables (39/39 en evaluación).
- **Datos solo a través del MCP** → el modelo nunca toca la base; cada llamada lleva la identidad del usuario.
- **Modelos locales** → las facturas no salen de la infraestructura; sin costo por token.
- **Qwen3-VL en lugar de Gemma3** → se eligió por medición: 95.8 % contra 68.3 % de precisión.
- **El modelo planea, el código valida** → el asistente no inventa datos: solo redacta con lo que devuelve la herramienta.
- **Pausa para la decisión humana** → el grafo se detiene hasta que el analista decide.

### 8. (Opcional) Diseño inicial → lo que construimos
- `arquitectura.webp` pequeño a la izquierda con la etiqueta "Diseño inicial (octubre)"; a la derecha, 3 cambios: ALB → Caddy con IP elástica (ahorro de créditos) · LSTM eliminada (cambio de alcance del socio formador) · Gemma3 → Qwen3-VL (medido).
- Si la versión queda larga, omite esta lámina.

### 9. Demo en vivo
- Lámina de sección: **Demo en vivo** · `dev.cem-steward.online` · imagen `captura-bandeja-chat.png`.
- Recorrido: factura correcta · total que no cuadra · campo faltante · decisión y bitácora · preguntas al asistente.
<!-- NOTAS: Usar facturas que no se hayan subido (R-015 marca duplicados). Plan B: video de respaldo. -->

### 10. Cada hallazgo se puede verificar
- Imagen: `captura-detalle-hallazgos.png`.
- 3 anotaciones: documento original al lado · regla y versión (por ejemplo R-011 v2.0 · P-002 v3.0 §4: IVA de 10 % no admitido) · factura duplicada detectada (R-015).

### 11. Resultados medidos
Tarjetas de métricas:
- **95.8 %** precisión de lectura (Qwen3-VL, 39 facturas) · Gemma3: 68.3 %
- **91.3 %** recuperación de campos
- **16 s** de punta a punta · **5 s** con XML CFDI
- **94 %** acierto@1 del buscador de políticas (97 % @5)
- **39/39** casos del validador
- **8/8** preguntas del asistente con fuente, en 2 a 5 s
- Pie: datos sintéticos; 39 facturas de evaluación.

### 12. Seguridad y uso responsable
Tres columnas:
- **Alucinaciones:** los datos solo salen de herramientas · reglas deterministas · cada respuesta cita su fuente y versión · sin confianza suficiente → revisión humana.
- **Privacidad:** seguridad por fila (cada analista ve solo sus entidades) · RFC enmascarado · el rol sale de la sesión, no del texto ("soy administrador" no funciona) · modelos locales · solo datos sintéticos.
- **Regulación:** reglas basadas en CFF 29-A, Anexo 20 y lista 69-B · bitácora de cada paso y decisión · ninguna herramienta puede liberar pagos.
- Franja "En curso": login con Cognito y JWT · prueba de instrucciones inyectadas en documentos.

### 13. Viabilidad y costo
- Piloto: **11 a 13 USD** en AWS (2 semanas).
- Producción (estimación con precios públicos de AWS, por validar):

| Componente | Supuesto | USD/mes aprox. |
|---|---|---|
| GPU para modelos (g5.xlarge) | 10 h × 22 días | ≈ 220 |
| API y MCP (EC2 t3.medium) | 24/7 | ≈ 30 |
| PostgreSQL (RDS pequeño) + S3 | 24/7 | ≈ 25 |
| **Total** | | **≈ 275** |

- Alternativa: los mismos modelos en servidores propios del banco (los datos no salen).
- Fases: Piloto controlado con analistas → línea base y metas → integración con el ERP → producción.

### 14. Cierre: mensaje para el Chief
- Frase: **Cada factura revisada en segundos, con evidencia y rastro de auditoría. La IA no decide: ayuda a decidir mejor.**
- Petición: un piloto con analistas de cuentas por pagar y facturas reales autorizadas.
- Enlace `dev.cem-steward.online` · nombres del equipo · logos de Banamex y Tec · "Gracias".
