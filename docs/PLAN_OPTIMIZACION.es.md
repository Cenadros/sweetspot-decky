# SweetSpot · Plan de optimización verificable

Propuesta para la versión base 0.1.6, commit `bb44113`. Estado inicial pendiente de implementación. Este documento amplía [el plan histórico](PLAN.md) y [el recorrido de usuario](USER_JOURNEY.md). Si la consola está más adelantada, comparar primero su rama, conservar cambios locales y anotar qué tareas ya resuelve. Los identificadores de funciones son más fiables que los números de línea.

## Prioridad de esta revisión

La [auditoría de instalación limpia](AUDITORIA_INSTALACION_LIMPIA.es.md) encontró cuatro escenarios editables de nueve casos sintéticos por dispositivo. Sirven para detectar regresiones, no para calcular cobertura de Steam. Primero hay que demostrar utilidad sin la biblioteca del autor. Los bloques U1–U4 se intercalan antes de 01 para conservar los identificadores originales.

| Entrega | Qué debe poder hacer un usuario nuevo |
|---|---|
| 00, 00B y U1–U4 | Conocer las capacidades disponibles, medir sin perfiles y usar funciones opcionales sin depender de datos privados |
| 01–04 | Entender si alcanza sus FPS, aplicar con resultados comprobables y conservar evidencia separada por contexto |
| 05–08 | Recibir y mejorar propuestas de gráficos y energía adaptadas a su dispositivo |
| 09 y 10 | Comprobar resultados en juegos independientes y ampliar el catálogo sin que sea un requisito del núcleo |

## Resultado que queremos

El jugador elige una prioridad y los FPS. Ve qué cambios se proponen, qué está medido, qué sigue siendo una estimación y qué ocurrió al aplicar. Después de jugar sabrá si se alcanzó el objetivo y si merece la pena cambiar algo. La primera partida sigue siendo útil sin red, sin Claude y sin tener que ejecutar un benchmark.

1. Proteger las preferencias manuales y respetar los límites del dispositivo. Nada se aplica sin una acción explícita. Los cambios aplazados pertenecen al juego y a la propuesta aceptada.
2. Exigir fluidez antes de ahorrar energía o aumentar calidad. Si no se alcanza el objetivo, explicar la evidencia y ofrecer alternativas sin modificar los FPS por iniciativa propia.
3. En Batería, elegir el menor consumo total medido entre opciones válidas. En Imagen, la mayor calidad compatible con el objetivo. En Equilibrado, descartar opciones peores en calidad y consumo y favorecer una mejora visible si el coste es pequeño. Usar el orden de calidad del juego, respetar ajustes fijados y explicar los empates. Si las diferencias entran en el ruido, conservar lo actual.
4. Reservar «Verificado» para la configuración exacta observada. «Mejor opción medida» se refiere a las alternativas probadas. No prometer un óptimo universal.

## Cómo repartir el trabajo

- Un responsable por rama y tarea. Recomiendo desarrollar aquí los módulos puros y las pruebas, y usar Claude en la consola para integración con Decky, telemetría y pruebas físicas. También se puede ejecutar todo allí siguiendo [la guía de sesiones](CLAUDE_CONSOLA.es.md).
- Una entrega por bloque numerado. Registrar commit base, cambios, pruebas, incertidumbres y siguiente bloque en la descripción de la revisión. Sincronizar la misma revisión antes de probar. No editar simultáneamente los mismos archivos en dos clones.
- Orden recomendado: 00 → 00B → U1 → U2 → U3 → U4 → 01 → 02 → 03 → 04 → 05 → 06 → 07 → 08 → 09 → 10. Registrar una línea base física en 00 si hay consola disponible. Repetir tras U4 y cada cambio relevante. La matriz de 09 se actualiza en cada bloque. El catálogo y el intercambio son independientes del lanzamiento del núcleo.
- Primer hito publicable tras 04 y pruebas de regresión de 09. Segundo tras 06. Activar la búsqueda de 07 y 08 solo después de comprobar en hardware que no empeora el objetivo. Preparar una vía para volver al motor anterior conservando datos y preferencias.

## 00 · Congelar el comportamiento actual y crear un banco de pruebas

**Dónde** · `tests/fixtures.py`, `tests/test_learn.py`, `tests/test_device.py`, nuevos `tests/test_optimizer_flow.py` y casos en `tests/golden/`.

- Repetir la CI de [la guía](CLAUDE_CONSOLA.es.md). La base aquí pasó 123 comprobaciones Python, TypeScript y Rollup. Comparar resultados, sin exigir el mismo recuento en otra revisión.
- Construir un escenario reproducible con directorio temporal, reloj controlado, Decky simulado y adaptadores falsos de Steam, Panel, archivos y sensores. Simular apertura, muestras, cierre, lectura de recomendación, aplicación y siguiente arranque. Prohibir escrituras reales desde estas pruebas.
- Guardar entradas sintéticas separadas de capturas reales anonimizadas. Cubrir Forza 2483190, un Unreal, juego sin archivo editable y acceso directo no Steam. Extraer de docs/PLAN.md los puntos 15 W/50 FPS y 17 W/59,9 FPS como referencias históricas, sin inventar trazas de frames.
- Caracterizar los fallos de 01 y 02 y demostrar que los casos los detectan antes de corregir. No dejar la rama compartida con CI roja. Documentar el comando real de pruebas en lugar de depender de `pnpm test`, que actualmente es un marcador vacío.

- Ejecutar `tools/check_clean.py` en ambos dispositivos simulados y convertir sus casos en pruebas con aserciones. Aislar HOME, directorios de Decky, índice y catálogo. Comparar tres variantes en directorios temporales: sin perfiles ni catálogo de escalas por ID, distribución normal con índice generado y entorno con datos previos. Añadir la variante sin red ni servicios opcionales. No modificar perfiles reales para simular su ausencia.
- Para cada variante registrar detección, interpretación, operaciones posibles, escritura, lectura posterior, restauración y elegibilidad para aprender. Marcar las limitaciones conocidas como tales. Evitar fijar resultados defectuosos como requisitos. Añadir controles negativos para claves no gráficas y archivos de otros juegos.

**Salida** · dos ejecuciones con los mismos resultados funcionales, sin tocar datos de Decky. Registrar una medición de referencia anterior a cualquier cambio en consola.

**Estado (21-dic-2026)** · hecho en simulación en `tests/test_clean_install.py` (19 requisitos, 13 defectos conocidos con su bloque). Resultados y diferencias con la auditoría en [su sección de verificación](AUDITORIA_INSTALACION_LIMPIA.es.md#verificación-en-consola--bloque-00-21-dic-2026). Falta la línea base física. Los nombres `test_optimizer_flow.py` y `golden/` no se usaron.

## 00B · Proteger los archivos del jugador y el banco de pruebas

Fase intermedia decidida tras 00: corrige antes de U1 los defectos que afectan a la integridad de los archivos del usuario. Sin cambios de interfaz.

**Dónde** · `discovery.py` (`choose`, `discover`, `learn`), nuevo `py_modules/advisor/filesafe.py`, `main.py` en `apply_graphics`, `_restore`, `restore_last`, `_snapshot`; `tests/clean_env.py`, `tests/test_clean_install.py`, nuevo `tests/test_filesafe.py`.

- **Plantillas.** Un archivo cuyo nombre o carpeta (por debajo de la del juego) indica copia por defecto, plantilla, ejemplo o respaldo nunca se elige en la búsqueda. Entre dos copias de los mismos ajustes decide la evidencia de uso: ubicación conocida por el índice, carpeta del usuario frente a la de instalación y última escritura. Si nada las distingue, abstenerse. Solo se acepta una plantilla si se observó al juego modificarla (aprendizaje). Una detección de una versión anterior se juzga de nuevo con estos criterios y, si no los cumple, se aparta (sin borrar copias, registros ni elecciones del jugador). Búsqueda, aprendizaje al cerrar y Aprender resuelven la ambigüedad igual. El orden del directorio o el nombre nunca deciden.
- **Escrituras.** Comprobación previa de permisos y espacio, copia verificada con manifiesto al final, archivos temporales para todos los destinos, diario de la operación y sustitución. Si una sustitución falla se devuelven los archivos ya cambiados; si eso también falla, se conservan copia y diario. Una operación interrumpida se recupera antes de la siguiente sobre ese juego. La copia es provisional hasta que la operación se confirma: la de una operación fallida, deshecha o interrumpida antes de su diario nunca es destino de Restaurar. Escritura, registro y confirmación forman una sola transacción con un solo diario, que guarda también los registros anteriores: si algo falla o se corta antes del final, la recuperación devuelve archivos y registros, se puede repetir sin efectos y nunca declara una reversión completa que no lo fue. Las copias antiguas se podan solo tras el éxito. Los errores llegan como `{ok: false, code, error}`, nunca como excepción.
- **Banco de pruebas.** Reloj de arranque simulado solo en pruebas cuando falta `time.CLOCK_BOOTTIME` (macOS). Los casos KNOWN solo absorben `AssertionError`; cualquier otra excepción es un error.

**Salida** · pruebas de nombres, formatos, ubicaciones, órdenes de directorio y señuelos; permisos, fallo de copia, de escritura, de sustitución, falta de espacio e interrupción, con varios archivos. Las 123 pruebas originales y las obligatorias de instalación limpia siguen pasando.

**Estado (21-dic-2026)** · hecho en simulación, con las correcciones de la revisión de Codex (actualizaciones, ambigüedad, ciclo de la copia y fallos posteriores a la escritura). Validación física pendiente antes de publicar. Ver [la auditoría](AUDITORIA_INSTALACION_LIMPIA.es.md#fase-00b-21-dic-2026).

## U1 · Separar las capacidades desde el primer arranque

**Dónde** · `main.py` en `get_game`, `_has_goals`, `_optimized_preset`, `_launch_notice`; nuevo módulo puro de capacidades en `py_modules/advisor/`; `src/index.tsx` en `gState`, `recTdp`, `capTodo`, `optimizedNow`, panel y biblioteca.

- Definir por componente si existe, se puede leer, se puede modificar y se puede verificar. Devolver motivo estable, fuente, próxima acción y estado pendiente cuando falte una lectura. Diferenciar un permiso del adaptador de la existencia del archivo y del estado real. Tratar «desconocido» por separado de «no compatible».
- Evaluar FPS, sensores de potencia y batería, límite de FPS, control de potencia, gráficos, Proton e investigación por separado. Mostrar solo acciones ejecutables y conservar un resumen útil cuando no haya ninguna escritura disponible. Evitar el éxito por lista de tareas vacía. Mantener el contrato anterior de Decky durante la transición.
- Cuando no haya perfil, permitir fijar el objetivo de medición aunque no se pueda imponer el límite. Mostrar telemetría y comparación con el objetivo. Si la potencia es externa, indicarlo. Si no existen lecturas útiles, explicar el impedimento y cómo volver a comprobarlo.
- Probar desde el backend hasta los estados del panel. Para cada componente simular ausencia, solo lectura, escritura pendiente y fallo. Incluir panel cerrado, juego no Steam, juego sin archivo, adaptador sin verificar y cambio rápido de título.

**Salida** · con perfiles desactivados, historial vacío y sin servicios opcionales, un juego binario con sensores puede medir, un acceso directo con ajustes editables puede aplicar gráficos sin límite de FPS y un juego sin capacidades no aparece como optimizado. Cada resultado muestra sus límites reales.

## U2 · Obtener evidencia energética sin exigir gráficos editables

**Dónde** · `_learn_context`, `_close_session`, `_learn_from`, `_fps_now`, `_steam_or_saved`, `learn.py` y estado de Medir. Usar las capacidades de U1.

- Sustituir el filtro global que exige coincidencia gráfica y estado del panel por criterios independientes. El registro de FPS no exige vatios APU. Comparar FPS medidos con un objetivo explícito aunque no haya límite verificable. No atribuir una mejora a un ajuste desconocido.
- Separar observaciones, muestras aptas para comparar potencia y muestras aptas para aprender gráficos. Solo estas últimas exigen confirmar los parámetros gráficos. Para comparar energía exigir telemetría válida, contexto equivalente y potencia efectiva conocida. Cuando los gráficos sean opacos, permitir ensayos controlados con escena y ajustes constantes confirmados por el jugador. Marcar menor confianza y abstenerse ante cambios o dudas.
- Registrar origen de límites, foco, alimentación y objetivo real al inicio y cierre. No tomar un valor pendiente como lectura efectiva. Con Auto-TDP externo conservar la medición sin competir por el control. Si no hay sensor de descarga, omitir afirmaciones de autonomía medida.
- Mantener las nuevas propuestas en modo observación hasta validar fluidez en 01, resultados de aplicación en 02 y persistencia por contexto en 03. No heredar una reducción de potencia del flujo anterior al saltarse la comprobación gráfica.

**Salida** · dos sesiones controladas sin perfil y con gráficos manuales producen una comparación energética trazable. Con solo FPS se conserva el historial útil. Si cambia un límite o no hay cobertura, no se aprende de esa comparación. El caso 55/60 nunca propone ahorrar.

## U3 · Igualar la instalación pública y la de desarrollo

**Decisión del propietario (21-dic-2026).** La investigación mediante IA será una función opcional, visible, experimental y desactivada por defecto. Cada usuario la activa expresamente desde los ajustes avanzados cuando disponga de Claude Code. Antes de activarla se informa de los requisitos, los datos enviados y el posible consumo de cuota. Solo se ejecuta bajo demanda, juego a juego, y nunca aplica directamente configuraciones generadas por IA: su resultado pasa por la misma validación y la misma acción explícita que cualquier otra propuesta. El funcionamiento principal de SweetSpot es completamente independiente de Claude, de internet y de cualquier proveedor de IA. La integración con Claude queda separada del motor de optimización tras una interfaz de proveedor que permita añadir otros en el futuro, sin implementarlos todavía. El marcador `ia_local` actual se trata como dato de migración y no activa la función por sí solo. Backend, pruebas y auditoría del paquete implementados (U3); interfaz pendiente de validar el diseño (docs/design/u3).

**Dónde** · `main.py` en `RESEARCH_LOCAL`, `get_game`, `research_game`; ajustes e i18n del cliente, README en español e inglés, scripts de empaquetado y perfiles.

- Inventariar marcadores, archivos generados, servicios externos, rutas locales y permisos. Clasificar cada uno como distribuido, opcional o exclusivo de desarrollo. Comparar el contenido del ZIP y una instalación limpia con el entorno del autor. Revisar índice y licencia de Ludusavi. El plugin debe arrancar sin el índice y explicar la menor cobertura.
- Mantener la investigación desactivada por defecto. Si se ofrece públicamente, añadir un control visible de consentimiento y revocación, describir datos enviados y uso de la cuenta del usuario, y comprobar disponibilidad tanto en el cliente como en el backend. No enviar nada al activar el control. Exigir acción por juego. Tratar el marcador previo como dato de migración, sin activar cuentas nuevas automáticamente. Si sigue siendo experimental, identificarlo expresamente en ambos README y ocultar la promesa general.
- Sustituir referencias al propietario por datos de procedencia. Identificar cuándo un perfil es específico de hardware, de una edición o de una prueba de adaptador. No atribuir al usuario una medición ajena.

**Salida** · ejecutar con Claude ausente, simulado sin consentimiento, autorizado y revocado, sin peticiones reales. En todos los casos permanece disponible el núcleo. El ZIP no contiene el marcador privado, cuentas, historial ni rutas del autor. Un usuario nuevo puede seguir la documentación sin conocer archivos ocultos.

## U4 · Descubrir juegos nativos y externos sin depender del ID del autor

**Dónde** · `_find_app`, `_hints`, `_auto_detect`, seguimiento al abrir y cerrar, `_read_profile_file`, `discovery.py`, `ludusavi.py`, `apply_graphics` y perfiles.

- Permitir búsqueda acotada en instalación conocida y rutas nativas de configuración identificadas aunque falte el prefijo. Reutilizar la misma selección al consultar, abrir y cerrar. No recorrer todo el directorio personal. Validar destino, formato y claves. Ante archivos ambiguos, plantillas, partidas guardadas o enlaces fuera del ámbito permitido, abstenerse.
- Usar el ID de Steam cuando identifique la edición. Para accesos directos, comprobar ejecutable, plataforma, edición y firma de configuración antes de reutilizar un adaptador. El nombre solo propone candidatos. Nunca compartir rutas, historial ni copias entre dos instalaciones. Si falta evidencia, volver al descubrimiento genérico.
- Usar las dos ediciones de Diablo IV como regresión y un título ficticio con dos IDs para demostrar generalización. No cambiar `adapter_verified` para forzar éxito. En Forza sin archivo, mostrar el requisito de abrir el juego antes de poder escribir. Mantener formatos numéricos ambiguos en modo manual hasta conocer la escala.

**Salida** · la búsqueda nativa encuentra el INI de prueba sin prefijo y descarta señuelos. Cambiar el ID de un acceso directo compatible no obliga a crear otro perfil. Un título homónimo incompatible nunca recibe su adaptador. Validar copia y restauración en la ruta correcta.

## 01 · Medir si se cumple el objetivo y proteger la fluidez

**Dónde** · nuevo `py_modules/advisor/performance.py`, `learn.classify/decide/check_step`, `main.py` en `_close_session`, `_learn_from`, `_live_warnings`, `fpsprobe.py` y `src/lab.ts`.

- Separar el veredicto de rendimiento de la explicación probable. Devolver estado, motivos, cobertura, fuente, FPS representativos, proporción de ventanas deficientes e indicador de estabilidad. Unificar interpretación entre Medir, aprendizaje y avisos, manteniendo avisos temporales separados del veredicto final.
- Conservar la mediana actual para comparar versiones. Hoy el lector propio calcula el 1 % bajo de su ventana y el cierre agrega los bajos de varias muestras. Panel ofrece otra granularidad. Identificar cada fuente y unidad. Nunca presentar el percentil de ventanas como 1 % bajo de la sesión. Sin datos equivalentes, marcar estabilidad desconocida.
- Propuesta inicial para probar, con constantes centralizadas: mantener 240 s de calentamiento y exigir al menos cinco ventanas válidas posteriores, repartidas en dos minutos o más. Si faltan, guardar la sesión como informativa. Excluir suspensión, pérdida de foco, cambio de límite, configuración o fuente incompatible. Evitar el retorno actual a muestras de calentamiento para verificar.
- Ensayar mediana ≥ 98 % del objetivo, al menos 90 % de ventanas ≥ 95 % del objetivo y, cuando haya bajos comparables, percentil 10 de bajos por ventana ≥ 80 % del objetivo. Para 60 FPS equivalen a 58,8, 57 y 48. Son hipótesis de producto que se calibrarán en 09. Si ya falla la mediana, registrar el fallo aunque falte otra métrica. Exigir estabilidad conocida para verificar o gastar el margen.
- Permitir un ensayo de ahorro o de subida gráfica después de dos sesiones válidas comparables. La GPU poco ocupada por sí sola no acredita margen. Si falta rendimiento, considerar saturación, potencia, límites del motor y temperatura. Con señales ambiguas informar «causa pendiente». No diagnosticar CPU solo por GPU < 85 % o por una bajada gráfica que no ayudó.
- Revisar `settled` ante dos regresiones comparables o un cambio de contexto. Evitar que una sesión desconocida mezcle pares incompatibles o que `fpss` y `kinds` se desalineen. Comprobar la mejora de un paso también cuando alcanza el objetivo con menos del 6 % de ganancia.

**Casos de aceptación** (sesiones sintéticas, objetivo 60 salvo indicación distinta)

| Entrada | Resultado obligatorio |
|---|---|
| 55 FPS, GPU 60 %, 15 W de límite, dos sesiones en Batería | No bajar a 14 W |
| 55 FPS, GPU 95 %, tres sesiones | No estabilizar ni verificar |
| 53 FPS, GPU 80 %, sin más evidencia | No afirmar límite de CPU |
| 60 FPS, bajos repetidos de 28 FPS | Detectar inestabilidad y no gastar margen |
| 59,9 FPS, bajos de 53,3, ventanas suficientes estables | Puede verificar tras dos sesiones con la misma configuración |
| 58 → 60 FPS estables tras bajar sombras | Conservar el éxito aunque la mejora sea inferior al 6 % |
| Solo menú, datos incompletos, cambio de límite o suspensión sin cobertura suficiente | Sin decisión automática |

**Salida** · pruebas unitarias en 30, 40, 45, 60, 90 y 120 FPS, incluidos límites exactos, nulos y ventanas vacías. Ninguna regresión se convierte en ahorro.

**Estado (23-dic-2026)** · hecho en simulación: `performance.py` y su integración en aprendizaje, Medir, estado del juego y aviso durante la partida ([EVIDENCE.md](EVIDENCE.md#the-performance-verdict-block-01)). Los siete casos de la tabla pasan en los dos dispositivos simulados. **Sin validar en consola**: los casos físicos están en [TESTING.md](TESTING.md#block-01-physical-validation-pending). Diferencias y decisiones:

- Los umbrales son los propuestos y siguen siendo hipótesis para 09. El margen de Medir pasa del 97 % al 98 %.
- Los bajos son el medio segundo más lento de cada lectura de 4 s, y solo se juzgan los de gamescope. Con Panel de Control la estabilidad queda sin conocer y no se gasta margen.
- Entre el 90 % y el 98 % no se propone bajar gráficos: se deja como estaba y queda como decisión para 09.
- «Procesador» desaparece como diagnóstico: pasa a «causa pendiente».
- Añadido: lo que SweetSpot gastó (vatios o gráficos) se devuelve si deja de cumplirse, y una propuesta de ahorro sin aplicar se retira.
- Mostrar «inestable» y «verificado» en Medir necesita diseño: [propuesta](design/b01/README.md).

## 02 · Aplicar sin mensajes de éxito falsos

**Dónde** · `src/index.tsx` en `doOptimize`, `doFpsCap`, `doSaveTdp`, `doFpsTarget`, `optimizedNow`, etiquetas y lista. Revisar `main.py` en `apply_graphics`, `_apply_queued`, `_learn_context`, `keeper.py`, traducciones ES/EN.

- Crear un resultado por componente (gráficos, potencia, límite de FPS) con estado sin cambios, aplicado, pendiente, no compatible o fallido y motivo. Distinguir valor solicitado, guardado y leído en el dispositivo. Si un adaptador solo confirma envío, mantener pendiente hasta poder comprobarlo.
- Capturar excepciones y retornos falsos, incluyendo una cola rechazada. Conservar resultados parciales, mostrar qué pudo cambiar y permitir reintentar solo lo pendiente. Si falla la copia de seguridad, abortar la escritura gráfica. No tocar ajustes externos para deshacer cambios propios.
- Esperar a que se guarde el último FPS seleccionado antes de aplicar. Vincular la operación a juego, prioridad, objetivo y versión de la propuesta. Evitar doble pulsación, respuestas tardías de otro juego y reaplicación de una cola obsoleta. Validar al cierre y en el siguiente arranque.
- Separar estado de instalación (recomendado, pendiente, parcial, aplicado) y evidencia (sin medir, midiendo, verificado, inestable, por debajo). «Mejora disponible» puede coexistir con una configuración válida. Reservar «sin alternativa viable medida» para candidatos ensayados. Mostrar qué parte es manual si no hay archivo editable.
- Migrar conjuntamente el estado que guarda el panel y el filtro de `_learn_context`. Hoy acepta `optimized/improve`. Si se renombra solo en React, se perderá aprendizaje. Aceptar una configuración aplicada para empezar a medir sin exigir verificación previa.

**Salida** · probar éxito, fallo de cada componente, rechazo de cola, juego abierto, falta de soporte, cambio rápido de FPS y restauración. En consola, comparar archivo antes y después de restaurar, comprobar potencia y límite anteriores y navegar por panel y biblioteca con mando en ambos idiomas.

**Estado (23-dic-2026)** · hecho en simulación ([CAPABILITIES.md](CAPABILITIES.md#applying-block-02)). **Sin validar en consola**: casos pendientes en [TESTING.md](TESTING.md#block-02-physical-validation-pending). U1 y U2 ya habían resuelto el resultado por componente, la confirmación del límite de FPS, la cola rechazada y el filtro de `_learn_context`. Faltaba, y se ha corregido:

- La potencia se daba por aplicada al enviarla, y el Auto-TDP siempre. Ahora se relee.
- Lo que esperaba al cierre o a la apertura se escribía aunque el jugador hubiera cambiado de prioridad, objetivo o ajustes. Ahora se comprueba al escribir, también tras reiniciar el plugin.
- Una excepción en una parte perdía el resultado de las demás, y dos pulsaciones rápidas podían lanzar dos operaciones.
- Estado de instalación y evidencia van separados en los datos. Enseñarlos como tales necesita diseño: [propuesta](design/b02/README.md).

## 03 · Identificar exactamente qué se está midiendo

**Dónde** · `_fps_stop`, `_tune_get`, `_update_tune`, `_tune_inherit`, `_apply_tune`, `_learn_context`, `datastore.py`. Proponer un almacén versionado separado para evidencias nuevas.

- Registrar al inicio y comprobar al cierre juego, build, dispositivo/APU, resolución efectiva, prioridad, FPS exactos, modo de alimentación, backend de potencia, límite real y huella estable de ajustes efectivos. Marcar los campos desconocidos. No confiar solo en la última vista del panel.
- Separar familia de búsqueda (juego, build, dispositivo, resolución, alimentación, prioridad y FPS) y candidato (gráficos y control de potencia). Registrar además versión del algoritmo, origen, fecha, cobertura y motivo de decisión. No incluir rutas personales. Invalidar una verificación si cambia un campo relevante.
- Mantener la escalera de FPS para sugerir alternativas. Usar vecinos como estimaciones únicamente. 46 y 60 FPS no comparten confirmación, vatios definitivos ni marca de CPU. Si cambia un ajuste fuera de SweetSpot, iniciar una comparación nueva.
- Leer `tune.json`, `lab.json` y `sessions.json` antiguos como evidencia histórica de confianza limitada. Conservar originales, capturas, overrides, restauraciones y juegos no Steam. Escritura atómica bajo bloqueo, migración idempotente y recuperación si el archivo nuevo es ilegible. Limitar muestras antiguas por candidato conservando resúmenes y mejor resultado válido.

**Salida** · cambiar cada dimensión de contexto aisladamente rompe la verificación. Simular migración doble, escritura interrumpida, archivo corrupto, arranque sin historial, downgrade y sesión mixta. Ningún ajuste manual se pierde.

**Estado (23-dic-2026)** · hecho en simulación, en rama propia ([EVIDENCE.md](EVIDENCE.md#what-a-verification-is-tied-to-block-03)). **Sin validar en consola**. Decisiones del propietario:

- Una resolución desconocida se agrupa con otras desconocidas de la misma pantalla para historial y estimaciones. No verifica ni permite gastar margen, y el estado del juego lo explica. No se deduce de la pantalla.
- El historial anterior queda intacto, como estimación. Hacen falta dos sesiones nuevas comparables para verificar.
- Aprendizaje y recomendación van separados por pantalla, resolución y alimentación. Sin evidencia propia se parte de una estimación identificada, sin márgenes, límites ni fallos de otro contexto.

Limitaciones: muchos juegos no declaran su resolución de forma legible y quedan «Aplicado · sin comprobar». No se ve la resolución de juego que fija Steam. Dos pantallas externas cuentan como una. `lab.json` se lee como antes, sin migrarlo.

## 04 · Una sola propuesta para mostrar, aplicar y comprobar

**Dónde** · nuevo `py_modules/advisor/recommendation.py`, `main.py` en `_load_profile`, `_optimal_table`, `_diff_rows`; `src/index.tsx` en `labFor`, `keepMine`, `recTdp`. Adaptar `src/pdc.ts` y `src/steamperf.ts` sin mover las llamadas exclusivas de Steam fuera del cliente.

- Definir una función pura que reciba contexto, capacidades, ajustes actuales, preferencias y evidencia. Devolver identificador, propuesta por componente, origen, motivo, confianza, requisitos de reinicio, diferencias y estado. Enviar al backend las observaciones que solo conoce el cliente.
- Orden de decisión propuesto: respetar bloqueos y valores manuales, aplicar restricciones de hardware, preferir resultados locales válidos, luego perfil compatible, por último heurística. No sobreescribir un control de potencia externo. Registrar desacuerdos entre fuentes y cuál prevalece.
- Generar tabla, vista previa, operación y comparación posterior desde los mismos valores. Recalcular y pedir nueva acción si cambia la propuesta antes de escribir. Comparar temporalmente la salida nueva y anterior en modo de solo lectura.
- Extraer gradualmente orquestación de sesiones y persistencia de `main.py`. Dividir el cliente en adaptadores, estado de aplicación, panel de recomendaciones y vista de mediciones. Mantener compatibilidad de las llamadas Decky durante la transición. Añadir pruebas del agregador de resultados TypeScript con un ejecutor reproducible en CI.

**Salida** · en fixtures manuales, automáticos y aprendidos, cada valor mostrado coincide con el escrito o indica su incompatibilidad. Probar sin Panel, con Panel fijo y con Auto-TDP. No mezclar una refactorización de interfaz con un cambio de umbral.

**Estado (23-dic-2026)** · hecho en simulación ([diseño](design/b04/README.md)). **Sin validar en consola**. Acordado con el propietario:

- El laboratorio antiguo es solo una estimación, a sus propios FPS.
- La sugerencia de Panel de bajar vatios informa y no se aplica: nadie ha verificado ese margen.
- El límite manual se respeta siempre. Uno anterior a este bloque cuenta como del jugador, porque no se sabe quién lo puso.

Queda fuera, para no mezclarlo con un cambio de recomendación: sacar sesiones y persistencia de `main.py` y dividir el cliente. Pendiente de diseño: un botón para ceder a SweetSpot el límite de Panel.

## 05 · Ajustar la primera recomendación al juego y al dispositivo

**Dónde** · `optimal.py`, `autoprofile.py`, `engines.py`, `device.py`, `_fit_device`, `_goal_fps`, `_scale_watts`, `profiles/`.

- Separar FPS solicitados, objetivo automático, referencia original del perfil y FPS observados. No reutilizar la potencia de referencia con un denominador distinto al que se midió. Si el usuario elige 60, conservar 60 aunque el perfil sea de 45. En automático, proponer la referencia compatible cuando esté documentada y explicar cualquier cambio respecto al comportamiento previo.
- Generar candidatos desde valores legales del archivo y escalas conocidas. Incluir configuración actual, perfil compatible y variantes conservadoras. Al subir los FPS priorizar cambios con beneficio medido y menor pérdida visual. Al bajarlos considerar más calidad en Imagen y menos consumo en Batería. Si no hay evidencia suficiente, ofrecer una estimación con su motivo. No inventar niveles ni subir texturas si no se conoce el margen de memoria.
- Modelar por separado resolución interna, modo de reescalado y generación de frames cuando sea identificable. No equiparar FPS generados con FPS renderizados. Respetar dependencias del motor, claves duplicadas de Unreal y opciones ocultas.
- Mantener límites por dispositivo, pasos admitidos, Hz y capacidades reales. Un perfil de Ally X acotado a los vatios de una Deck es una semilla sin validar. Para hardware desconocido limitarse a lo que pueda leerse y aplicarse con fiabilidad.

**Salida** · Forza Imagen conserva su referencia de 45 FPS. Forza Batería conserva el dato de 60 FPS a 17 W en la Ally X. Comparar 30/40/60/90 en un mismo juego. Justificar diferencias o la ausencia de ellas. Simular Deck LCD, Ally X y equipo desconocido sin atribuirles mediciones ajenas.

**Estado (23-dic-2026)** · primera parte hecha en simulación: FPS y vatios de partida, migración y equipos desconocidos ([diseño](design/b05/README.md)). **Sin validar en consola**. Decidido por el propietario:

- La referencia documentada solo fija el objetivo inicial con FPS automáticos. Al actualizar no se mueve ningún objetivo ni límite en uso.
- Forza Batería, 60 FPS a 17 W; Calidad, 45 FPS. A otros FPS los vatios son una estimación, con su motivo.
- En un equipo desconocido no se proponen vatios sin base fiable.

Solo Batería y Equilibrado de Forza están medidos; el resto de referencias son documentales y no se presentan como medición. **Segunda parte**, hecha en simulación en su propia rama ([diseño](design/b05/GRAPHICS.md)): gráficos de partida según los FPS pedidos, solo desde otra prioridad medida a ese objetivo; resolución interna, reescalado y generación de fotogramas por separado; con esta última activada o dudosa no se verifica nada.

## 06 · Aprender qué ajustes merecen la pena

**Dónde** · `learn.py`, `optimal.shift`, `_check_session`, nuevo módulo de comparación de candidatos.

- Proponer un solo cambio efectivo por ensayo. Agrupar claves inseparables del motor. Mantener el resto fijo, incluido el límite de potencia. Guardar hipótesis, referencia, intervención, resultado y confianza.
- Pedir dos sesiones comparables por candidato. Si discrepan, pedir otra antes de concluir. Con FPS limitados buscar diferencia de consumo y estabilidad, evitando atribuir una ganancia de FPS oculta por el límite. Comparaciones entre escenas distintas sirven como indicio débil.
- Registrar cambio de FPS, bajos comparables, consumo, temperatura y coste visual ordinal. Priorizar beneficios repetibles frente al ruido observado al repetir la misma configuración. Anular una sugerencia que empeore la experiencia, ofrecer volver al último candidato válido y evitar ciclos A→B→A. No cambiar archivos en segundo plano.
- En Equilibrado, construir primero el conjunto de candidatos válidos que ninguna otra opción supere a la vez en consumo y calidad. Como hipótesis, aceptar un nivel visual adicional por hasta 5 % de consumo extra sobre el candidato eficiente si supera el ruido de medición. Revisar esta preferencia en 09. Nunca mezclar vatios APU con descarga total de batería.

**Salida** · simular sombras sin efecto y reflejos con ganancia clara. La siguiente recomendación debe priorizar reflejos en ese contexto, conservar overrides y olvidar la preferencia al cambiar de build hasta reconfirmarla.

## 07 · Encontrar el mínimo estable sin recuperar la antigua pestaña Lab

**Dónde** · `main.py` en control nativo y restauración, `src/pdc.ts`, `src/lab.ts` y propuestas de aprendizaje. El laboratorio descrito en PLAN.md se retiró en v11. Sus resultados persistidos siguen accesibles por `get_lab`.

1. Empezar por búsqueda entre partidas. Solo sugerir bajar un paso si el candidato actual cumple 01. Si ya falla, buscar el siguiente paso superior permitido o una variante gráfica. Respetar el control externo y los límites manuales.
2. Mantener por contexto el menor límite verificado y el mayor límite inferior que falló. Explorar pasos admitidos entre ambos. Repetir si los resultados se contradicen. Con límite inferior fallido y superior válido adyacentes, mostrar «menor límite estable probado». Sin fallo inferior solo se conoce el menor medido.
3. No equiparar límite configurado con consumo real. En batería comparar descarga del sistema mientras está desenchufado, controlando brillo, refresco y escenario. Estimar horas solo con capacidad disponible y consumo de sistema medido o una estimación identificada.
4. Si se desea acelerar más adelante, separar un ensayo en vivo de activación explícita. Guardar estado original antes de cambiar nada. Cancelar ante pérdida de telemetría, cambio de foco, temperatura de aviso, suspensión o cambio de juego. Restaurar al cancelar, cerrar, recargar o recuperarse de un fallo. No competir con Auto-TDP. Mantenerlo desactivado hasta superar esas pruebas.

**Salida** · con 15 W insuficientes y 17 W válidos en un dispositivo de pasos de 2 W, recomendar 17 W. Probar también el límite inferior, ausencia de lectura, Auto-TDP, fallo al escribir y recuperación. Si no hay backend escribible, mostrar instrucciones y no afirmar aplicación.

## 08 · Integración, diagnóstico y mantenimiento

- Mostrar en la primera pantalla objetivo, estado, siguiente acción y una explicación breve basada en datos, por ejemplo «55 de 60 FPS en dos partidas. Prueba a bajar reflejos». Bajo detalles incluir medición, fuente, antigüedad y ajustes bloqueados. Evitar etiquetas de éxito para juegos sin nada verificable.
- Conservar navegación con cruceta, foco al recargar, texto legible en pantalla pequeña y traducciones ES/EN. Revisar avisos, biblioteca y accesos no Steam. Evitar que una respuesta asíncrona de otro juego cambie el panel.
- Añadir diagnóstico local exportable por acción explícita con versión de esquema, razones y métricas agregadas. Excluir nombres de usuario, rutas, identificadores de cuenta y opciones de arranque privadas. Limitar tamaño, evitar escritura por frame y medir coste con y sin plugin.
- Eliminar cálculos duplicados cuando pasen las pruebas de equivalencia de 04. Actualizar README en ambos idiomas, USER_JOURNEY, TESTING, CHANGELOG y CI. Mantener instrucciones y etiquetas de la interfaz alineadas con lo que se mide.

**Salida** · el usuario entiende qué cambió y por qué, puede volver a la configuración anterior y puede consultar evidencia sin abrir una terminal.

## 09 · Validación física y decisión de lanzamiento

Aplicar el protocolo de [la guía de consola](CLAUDE_CONSOLA.es.md) desde 00. Usar [la plantilla CSV](validacion_optimizacion.csv.example) en una copia local. Marcar los casos no ejecutados como pendientes. No extrapolar un modelo de consola a otro.

| Caso | Qué comprobar | Criterio |
|---|---|---|
| Forza Horizon 6, Ally X, ruta reproducible | 60 FPS con dos límites admisibles próximos a 15/17 W | Comparar con datos actuales. Rechazar cualquier ahorro que rompa fluidez |
| Fields of Mistria o juego ligero | 40, 45, 60 FPS y cambio a mitad de sesión | No mezclar objetivos ni aprender del tramo mixto |
| Galactic Racer u otro Unreal | Grupos gráficos, duplicados, reinicio | El juego conserva los valores anunciados o se informa de la diferencia |
| Juego de configuración desconocida | Archivo sin escala y sin perfil | No escribir parámetros desconocidos. Ofrecer solo funciones compatibles |
| Juego no Steam disponible | Lectura propia, Panel ausente y pérdida de muestras | Sin etiquetas verificadas con datos insuficientes |
| Batería y cargador | Misma ruta, brillo, Hz y resolución | Separar resultados y fuente de vatios. Sin autonomía medida si está enchufado |
| Steam Deck LCD si se dispone de ella | 30/40/60, límites, refresco y restauración | Verificación independiente de la Ally X |
| Fallos simulados e interrupciones | Cola, cambio de juego, error parcial, suspensión, reinicio | Sin cambios cruzados ni pérdidas de configuración |

### Prueba independiente de la biblioteca de desarrollo

- Reservar antes de ajustar el algoritmo varios títulos que no se hayan usado en perfiles, reglas ni pruebas de desarrollo. Procurar incluir Proton, Linux nativo, acceso directo externo y un juego con gráficos opacos. Si faltan títulos, registrar qué queda pendiente. No construir excepciones para el grupo reservado antes de medir.
- Comparar el ZIP candidato en un entorno limpio con el mismo código sin perfiles en una copia de pruebas. Registrar diferencias frente a la consola habitual. Probar sin red, sin Claude y sin Panel. Añadir dependencias opcionales de una en una. No tocar el historial real del usuario.
- Usar [la matriz de cobertura](cobertura_instalacion.csv.example) por juego, variante y dispositivo. Informar por separado cuántos pudieron medirse, comparar energía, editar gráficos, conservar cambios al reiniciar, restaurar y verificar el objetivo. Publicar numerador, denominador y motivos de exclusión. Informar los fallos incluso si los gráficos eran ineditables.
- Si se corrige un fallo de un título reservado, incorporarlo a regresión y reservar otro para la siguiente evaluación. Las mediciones realizadas exclusivamente en los juegos del autor no permiten afirmar compatibilidad general.

**Criterios de publicación propuestos**

- Todas las pruebas automáticas, de instalación limpia y de migración pasan. El núcleo sigue siendo útil sin perfiles incluidos y la documentación coincide con las funciones distribuidas. Cero casos conocidos de pérdida de ajustes, éxito falso o escritura en otro juego. Restauración comprobada tras reinicio.
- Para afirmar una mejora, comparar contra la versión base y contra la configuración habitual. Informar número de repeticiones, mediana, dispersión y casos desfavorables. Batería requiere menor descarga fuera del ruido sin perder fluidez. Imagen requiere una mejora visual revisada en la misma escena. Equilibrado requiere justificar la elección entre ambas.
- Separar mejoras de fiabilidad de las afirmaciones de rendimiento. Si un juego no mejora, conservar la referencia y documentarlo. Si solo se dispone de una consola, limitar las conclusiones de hardware a esa consola y mantener estimaciones en las demás.
- Si aparece una regresión, desactivar el motor nuevo, restaurar la versión conocida y los ajustes guardados, conservar diagnósticos y convertir el caso en prueba antes de reintentar.

## 10 · Catálogo y perfiles compartidos, después del núcleo

- Versionar el esquema de perfiles. Indicar juego, build, hardware, resolución, prioridad, objetivo, fuente, número de pruebas y resultados. Distinguir archivo editable comprobado de rendimiento verificado. Auditar los nueve JSON actuales, incluidos los dos de Diablo IV.
- Añadir un validador para tipos, escalas, límites, claves permitidas, traducciones y referencias contradictorias. Priorizar nuevos perfiles por fallos de detección y diversidad de motores. Una sugerencia de Claude requiere la misma validación local que otra fuente.
- Empezar por exportación e importación local con vista previa y consentimiento. Solo datos declarativos compatibles con adaptadores conocidos. Rechazar rutas arbitrarias, comandos, claves fuera del esquema y perfiles incompatibles. Una importación no adquiere verificación local.
- Para compartir, usar primero contribuciones revisadas al repositorio, con ejemplos anonimizados y controles de CI. Dejar cualquier envío o servicio remoto para una decisión separada. No subir telemetría automáticamente.

**Salida** · exportar, reimportar, rechazar un archivo malformado y comprobar que la importación nunca escribe en el juego sin confirmación. El núcleo sigue funcionando sin conexión.
