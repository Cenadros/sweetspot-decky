# Guía de trabajo en la consola con Claude

Usa el [plan de implementación](PLAN_OPTIMIZACION.es.md). Se puede trabajar íntegramente en SteamOS. Para combinar equipos, un único agente modifica cada bloque y el otro valida el mismo commit. Antes de intercambiar cambios, revisar en los dos clones la rama, el commit y las modificaciones locales. El ZIP del plan se integra en la raíz del clon. Extraer primero en un directorio temporal, comparar y fusionar archivos existentes, especialmente CLAUDE.md. Conservar la estructura docs/ y tools/. No instalar este ZIP en Decky.

**Orden de sesiones** · 00 → 00B → U1 → U2 → U3 → U4 → 01 → 02 → 03 → 04 → 05 → 06 → 07 → 08 → 09 → 10. Aplicar la matriz de 09 desde el principio. Si el bloque 00 anterior ya se hizo, completar sus nuevos casos de instalación limpia antes de U1.

## Primer mensaje para Claude

```text
Lee CLAUDE.md, docs/AUDITORIA_INSTALACION_LIMPIA.es.md y las secciones 00 y U1–U4 de docs/PLAN_OPTIMIZACION.es.md. Ejecuta solo el bloque 00. Comprueba rama, cambios locales y diferencias respecto a bb44113. No reviertas trabajo existente.
Revisa tools/check_clean.py y los dobles de tests/test_device.py antes de ejecutarlos. Verifica que solo usan datos temporales. Reproduce los nueve escenarios en Ally X y Steam Deck LCD simuladas. Registra diferencias con la auditoría. Convierte el diagnóstico en pruebas independientes con aserciones y añade variantes sin perfiles, con índice distribuido si está disponible y con historial. Simula la ausencia de red, Panel y Claude. Incluye un juego sin gráficos editables, un acceso directo con otro ID y un archivo señuelo que nunca se deba modificar.
Comprueba también los casos de 55/60 FPS, bajos inestables, fallo parcial y aprendizaje entre sesiones. Distingue defectos reproducidos de hipótesis. No modifiques aún el algoritmo ni uses datos reales del jugador. No instales ni publiques nada.
Entrega diff resumido, pruebas ejecutadas con resultados, casos que todavía requieren hardware, riesgos y un mensaje breve para la siguiente sesión. Si el entorno bloquea una prueba, continúa con las independientes. No des por hecha ninguna medición.
```

## Sesiones de generalización

Añadir la fila correspondiente al mensaje de continuación. En cada entrega comprobar que un juego ajeno a los perfiles funciona y que el caso incompatible permanece protegido.

| Bloque | Encargo para Claude |
|---|---|
| 00B | Protege los archivos del jugador: plantillas y copias nunca elegidas sin evidencia, escrituras de todo o nada con recuperación, errores estructurados. Sin cambios de interfaz. |
| U1 | Separa las capacidades del backend y del panel. Demuestra los casos sin gráficos, sin límite de FPS y sin acciones posibles. Verifica que no se muestra éxito por ausencia de acciones. |
| U2 | Separa registro, evaluación energética y aprendizaje gráfico. Compara sesiones controladas con gráficos opacos. Prueba que se conserva la telemetría y que no se reduce potencia ante incertidumbre. |
| U3 | Compara el contenido del paquete con los requisitos anunciados. Resuelve la diferencia de ia_local con consentimiento explícito o documenta su carácter experimental. Prueba el funcionamiento sin Claude. |
| U4 | Corrige búsqueda nativa y compatibilidad entre instalaciones externas. Prueba dos IDs compatibles, un homónimo incompatible y una ruta señuelo. Comprueba la restauración. |

Al cerrar U4, revisar la [matriz de cobertura](cobertura_instalacion.csv.example) frente a 00. Crear una copia local con `cp -n docs/cobertura_instalacion.csv.example cobertura_local.csv`. Usar sí, no, pendiente o no aplica en cada capacidad. Registrar motivo de cada exclusión. Identificar simulaciones en la columna grupo y mantener separados los juegos reservados para validación física. Si se desconoce la estabilidad, no presentar una configuración como verificada.

## Siguientes sesiones

```text
Ejecuta solo el bloque NN de docs/PLAN_OPTIMIZACION.es.md en la revisión actual. Lee su salida esperada, el resumen anterior y las funciones implicadas. Comprueba primero que siga aplicando. Añade un caso que reproduzca cada defecto antes de corregirlo. Mantén compatibilidad con datos antiguos y traducciones ES/EN. No cambies otros bloques ni publiques. Ejecuta pruebas específicas, suite completa y validaciones del cliente si lo tocas. Revisa el diff buscando fallos parciales y regresiones. Resume qué está demostrado, qué falta medir y cómo volver atrás.
```

Sustituir NN por el identificador del bloque, por ejemplo U1 o 01. Si hay demasiado trabajo para una sesión, dividir por resultados verificables. Para 01, primero clasificador puro, después agregación de ventanas y por último integración de aprendizaje. Para 02, primero resultados por componente, luego cola y por último estados de pantalla. Evitar sesiones que mezclen migración, ajuste de umbrales y rediseño.

Usaría el modelo Opus que ya tienes configurado, con esfuerzo medio para cambios acotados. Si tu cliente ofrece esfuerzo alto, reservarlo para revisar migración, concurrencia, recuperación y cambios del algoritmo. El plan no depende del identificador exacto del modelo. Cerrar cada sesión con este registro breve.

```text
Bloque y revisión base / revisión probada:
Cambios y archivos:
Pruebas que pasan / fallan / no ejecutadas:
Datos físicos y ubicación local de la evidencia:
Decisiones, hipótesis pendientes y riesgos:
Cómo revertir y siguiente tarea:
```

## Comandos de referencia

Desde la raíz, usar un entorno de desarrollo y respetar las instrucciones locales del clon. Los comandos muestran herramientas estándar para que funcionen también sin RTK. En este Mac se usa el prefijo rtk. La CI de referencia usa Python 3.11 y 3.14 en Linux, Node 22 y pnpm 9. Basta con documentar qué versiones se han probado localmente y dejar la matriz restante a CI.

```bash
git status --short --branch
git rev-parse HEAD
python3 --version
python3 tools/check_clean.py rog_ally_x
python3 tools/check_clean.py steam_deck_lcd
node --version
pnpm --version
pnpm install --frozen-lockfile
bash -ec 'for f in tests/test_*.py; do echo "$f"; python3 "$f"; done'
pnpm exec tsc --noEmit -p . --skipLibCheck
pnpm build
git diff --check
git status --short
```

Para empaquetar una versión de prueba, seguir .github/workflows/release.yml. El índice de Ludusavi es generado y está excluido de Git. Si falta, usar un entorno virtual temporal con PyYAML. Este paso descarga el manifiesto y su licencia. Mantener el mismo índice en las dos variantes de la prueba.

```bash
(
  set -e
  entorno=$(mktemp -d)
  python3 -m venv "$entorno/venv"
  "$entorno/venv/bin/python" -m pip install pyyaml
  "$entorno/venv/bin/python" -I tools/build_ludusavi.py
  curl -fsSL https://raw.githubusercontent.com/mtkennerly/ludusavi-manifest/master/LICENSE -o py_modules/advisor/data/ludusavi-manifest.LICENSE
  bash scripts/package.sh
  unzip -t out/sweetspot.zip
  sha256sum out/sweetspot.zip
)
```

El ZIP de salida se sobrescribe al empaquetar. Conservar antes el ZIP estable fuera de out, su suma y una copia de los datos del plugin y de los ajustes del juego con el juego cerrado. Verificar que la copia sea legible. No copiar partidas guardadas al repositorio.

## Instalación y acceso

- **Trabajo local sin SSH.** En la consola, instalar el ZIP de prueba desde Decky cuando toque la validación. Comprobar la versión cargada y el identificador de la compilación. Si varias variantes conservan versión, registrar también el hash del ZIP y verificar el código instalado. Evitar actualizaciones entre A y B.
- **Trabajo remoto opcional.** Con SSH configurado por el propietario, identificar el destino y verificar la clave del host. Para comprobar solo acceso usar `ssh -o BatchMode=yes -o ConnectTimeout=8 ALIAS 'hostname && uname -s'`. No compartir secretos. SSH basta para comandos y registros. Para instalar mediante `bash scripts/actualizar.sh --host ALIAS --zip RUTA` se necesitan además autenticación por clave, Steam y depuración CEF de Decky. El script crea un túnel y confirma la instalación automáticamente. No usarlo para probar conectividad. Revisar la disponibilidad de herramientas locales antes de usarlo desde macOS. No abrir el puerto de depuración a Internet.
- **Alcance de la automatización.** Un agente puede leer registros, comparar archivos y comprobar la interfaz si está accesible. Para validar una ruta jugada, calidad visual, mando, desconexión del cargador y escenarios con inicio de sesión hace falta intervención del jugador salvo benchmark reproducible integrado. No usar una pantalla de menú como sustituto.

## Protocolo A/B

1. Copiar la plantilla local con `cp -n docs/validacion_optimizacion.csv.example validacion_local.csv`. Guardar una fila por sesión. La columna de ventanas bajo el 95 % expresa un porcentaje de 0 a 100. Dejar vacíos los datos que no se midieron. Anotar fuente y definición de bajos. Evitar publicar datos personales.
2. Registrar A (versión estable), B (candidata) y, si difiere, configuración habitual. Mantener build del juego, Proton, escena, ruta, brillo, Hz, resolución, alimentación, ajustes no estudiados y temperatura inicial comparables. Cerrar el proceso de desarrollo y compilaciones durante la medición. Separar pruebas con y sin Panel.
3. Repetir A–B–B–A para reducir el efecto del orden. En cada partida descartar al menos los primeros cuatro minutos y jugar después unos diez minutos de una ruta repetible. Para autonomía usar tramos de 20–30 minutos desenchufado y condiciones comparables. Si la dispersión supera la diferencia, repetir y comunicar resultado inconcluyente.
4. Capturar configuración solicitada y efectiva, FPS, bajos, consumo APU, descarga total si procede, temperatura, avisos y calidad visual. Al probar aprendizaje entre sesiones mantener el historial de ese experimento. Al comparar motores aislar sus historiales partiendo de copias equivalentes. No borrar los originales.
5. Comparar por contexto y candidato. Primero descartar degradaciones de fluidez. Después comparar consumo y calidad. Una bajada de 2 W de límite sin reducción de descarga no demuestra más autonomía. Un resultado negativo también se registra.
6. Cerrar el juego, restaurar desde el plugin, verificar archivos, límite anterior y control externo. Si el juego reescribe el archivo, comparar también claves semánticas y anotar diferencias. Ante una regresión, detener ensayos, reinstalar el ZIP estable y recuperar la copia correspondiente con el plugin detenido antes de volver a jugar.

## Mensaje para la sesión de validación

```text
Estamos validando el bloque NN en hardware. Comprueba qué revisión está instalada y qué copia de vuelta atrás existe. Sigue la matriz de 09 y el protocolo A/B. Identifica qué puedes observar por software y qué debo hacer yo con el mando. Espera al tramo de juego real para recoger datos. No cambies más de una variable por ensayo. Entrega la tabla de resultados, las incidencias, el estado de restauración y una recomendación de continuar o corregir, con sus evidencias.
```
