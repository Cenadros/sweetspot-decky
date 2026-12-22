# Auditoría de instalación limpia · SweetSpot 0.1.6

Revisión bb44113. El motor funciona fuera del catálogo. La combinación de funciones disponibles depende demasiado de encontrar un archivo editable, de cómo se instaló el juego y de datos exclusivos del entorno de desarrollo.

## Reproducción

Desde la raíz del clon con el diagnóstico incluido en el plan actualizado, ejecutar en un entorno de desarrollo sin privilegios:

```bash
python3 tools/check_clean.py rog_ally_x
python3 tools/check_clean.py steam_deck_lcd
```

El diagnóstico usa tests/test_device.py con directorios temporales, Decky y dispositivos simulados, consultas HTTP desactivadas y presencia simulada de Claude. Crea manifiestos, prefijos y archivos ficticios. Ejecuta get_game, apply_graphics y restore_last para los casos genéricos aplicables. Es un diagnóstico que imprime resultados, no una prueba con aserciones de CI. No se instaló el ZIP publicado. El clon no incluye el índice generado de Ludusavi. Los juegos ficticios representan títulos sin entrada conocida. No se midieron FPS reales, persistencia al reiniciar un juego, rendimiento ni navegación de la interfaz.

| Entrada sintética sin perfil | Detección inicial | Resultado en Equilibrado en ambos dispositivos |
|---|---|---|
| INI con niveles de texto | Sí | 5 claves, escritura y restauración idéntica byte a byte |
| JSON con niveles de texto | Sí | 4 claves, escritura y restauración idéntica |
| Unreal con grupos sg.* | Sí | 17 entradas propuestas, escritura y restauración idéntica |
| Acceso directo no Steam con INI | Sí | 5 claves y restauración idéntica. Límite FPS no disponible |
| INI con niveles numéricos sin escala | Sí | Modo manual, sin propuesta gráfica |
| Solo dos claves sin pista externa | No | El umbral conservador evita confundir el archivo |
| Binario o sin archivo (dos casos) | No | Sin propuesta gráfica |
| Nativo sin prefijo, INI en instalación | No | El buscador directo sí halló un candidato |

Sobre estos nueve escenarios elegidos para cubrir ramas del programa, cuatro permitieron aplicar y restaurar. No son una muestra representativa de Steam. Los cuatro recibieron la misma potencia por defecto dentro de cada dispositivo, 18 W en Ally X y 9 W en Deck LCD. Son valores iniciales, no mediciones.

## Cambios que priorizaría antes del bloque 01 del plan

1. **Separar capacidades.** Revisar main.py (_optimized_preset, _learn_context, _learn_from), src/index.tsx (gState, optimizedNow, recTdp, doOptimize). Sin perfil y con límite guardado igual al objetivo y panel marcado como optimizado, _learn_context devolvió vacío. El aprendizaje requiere gráficos comprobables. Permitir medir y aprender potencia cuando haya telemetría y límites fiables, aunque los gráficos sean manuales. Marcar los cambios externos como contexto incierto. Mostrar qué se aplicó y qué no se puede evaluar. Nunca etiquetar un juego como optimizado simplemente por no quedar acciones disponibles.
2. **Resolver las diferencias de distribución.** main.py exige settings/ia_local además de Claude y un archivo detectado. Con el ejecutable simulado disponible, la misma ficha INI pasó de investigación deshabilitada a habilitada al crear el marcador. Conservar la activación voluntaria. Documentar el requisito o retirar la promesa pública hasta tener un control visible. No incluir el marcador activado en el paquete.
3. **Separar perfil, permiso y archivo existente.** Con el mismo LocalPrefs.txt sintético, Diablo IV Steam (2344520) presentó 28 filas pero rechazó la aplicación por adaptador sin verificar. El acceso directo 2446852746 sí permitió escribir. Con otro ID se perdió el perfil incluido. Forza sin archivo ofreció 22 filas y permiso de aplicación, pero falló al escribir. No habilitar adaptadores a ciegas. Identificar versiones compatibles por evidencia del juego y formato, comprobar que el archivo existe y separar consejos manuales de acciones ejecutables. Revisar textos como «tu Ally X» y «tu configuración actual».
4. **Corregir detección nativa.** main.py en _auto_detect y en el seguimiento de apertura y cierre descarta rutas sin prefijo en casos sin pistas. Evaluar la instalación conocida y rutas nativas acotadas aunque no exista Proton. Probar también archivos señuelo para evitar escribir en ejemplos, plantillas o partidas.
5. **Hacer de la instalación limpia una prueba de entrega.** Convertir el diagnóstico en casos independientes de tests/ con aserciones. Probar el mismo paquete de publicación con índice Ludusavi, sin historial, sin Panel, sin Claude y sin red. Repetir con Panel y con un perfil del usuario. Mantener un grupo de juegos ajenos al desarrollo, sin crear excepciones antes de medir. Registrar por separado detección, valores interpretados, aplicación, persistencia tras reinicio, restauración, sesiones útiles y objetivo alcanzado. Publicar denominadores y motivos de los fallos por plataforma.

## Criterio de aceptación

Cada juego debe explicar qué puede hacer SweetSpot hoy, qué falta para ofrecer más y qué resultado pudo comprobar. No exigir soporte gráfico universal. Exigir que un archivo desconocido no provoque escrituras dudosas ni bloquee otras funciones independientes. Los casos que necesitan hardware siguen pendientes hasta reproducirlos en una instalación limpia real.

## Verificación en consola · bloque 00 (21-dic-2026)

Revisión `bb44113` en ROG Ally X con SteamOS, Python 3.14.6, Node 26.15, pnpm 9.15.9. Rama `phase-00-clean-install`. Sin instalar ni publicar nada. Inspección y simulación: ninguna medición física.

**Línea base.** 123/123 comprobaciones Python (8 + 26 + 13 + 40 + 30 + 6), `tsc` y `pnpm build` correctos, `release_notes.py --check` correcto. Coincide con el recuento de esta auditoría.

**Reproducción.** `tools/check_clean.py` en Ally X y Deck LCD simuladas da exactamente la tabla anterior: mismos cuatro casos editables, 5/4/17/5 claves, 18 W y 9 W, restauración idéntica, investigación activada solo con el marcador, `_learn_context` vacío y los cuatro resultados de Diablo IV y Forza. Se ejecutó con `subprocess` bloqueado: ninguna llamada. Las causas citadas están en el código: `_optimized_preset` exige gráficos comprobables (`_learn_context`), `RESEARCH_LOCAL` en `get_game` y `research_game`, `if not prefix.exists() and not hints["files"]` en `_auto_detect` (y también en `learn_start` y en el cierre pasivo) y «Verificado en tu Ally X» en los perfiles 2446852746 y 2483190.

**Pruebas nuevas.** `tests/test_clean_install.py` con `tests/clean_env.py` convierte el diagnóstico en aserciones. Un proceso por dispositivo y variante: `bare` (sin perfiles, sin catálogo por ID y sin índice Ludusavi, comprobado: 0 entradas), `dist` (lo que lleva el ZIP; el índice es generado y no está en Git, así que en CI tampoco lo hay) e `history` (dos pasadas, la segunda con los datos de la primera). `HOME` y los directorios de Decky apuntan a temporales antes de importar nada, sin red (socket bloqueado), sin procesos externos, sin Panel ni Claude, y con `_situation` fijo para no leer el cargador y las pantallas reales. 19 requisitos pasan y 13 defectos quedan marcados como conocidos: la prueba afirma lo deseado, se informa como KNOWN y hace fallar la ejecución en cuanto se corrige, para moverla a requisito. Mismo resultado con temporales en tmpfs y en ext4. Dos ejecuciones completas dan JSON idénticos, y los datos reales del plugin no cambian. Un agente independiente revisó las pruebas; sus hallazgos (orden de directorio en el señuelo, índice real leído desde `~/homebrew`, aserción que fijaba «no aprende nada») están corregidos.

**Diferencias con esta auditoría (defectos nuevos, reproducidos)**

1. **Plantilla elegida.** Si junto al `settings.ini` del juego hay un `DefaultSettings.ini` con más claves gráficas, la detección elige la plantilla y escribe en ella: nada penaliza nombres de plantilla o por defecto. Con el mismo número de claves el resultado depende del orden del directorio. Restaurar la devuelve intacta. Va a U4.
2. **Error de escritura.** Con la carpeta de copias o la del juego sin permiso, el archivo del juego queda intacto (correcto), pero `apply_graphics` lanza `PermissionError` en vez de devolver `{ok: false, error}`, y si falla la escritura del juego queda una copia «optimize» huérfana que ocupa un hueco y será el destino del siguiente «Restaurar». Va a 02.
3. **Sesión sin vatios.** `_close_session` descartaba la sesión entera si el dispositivo no daba vatios APU (`apu_n`), aunque hubiera FPS. Resuelto en U2 (`fps_recorded_without_watts`, obligatoria; ver docs/EVIDENCE.md).
4. **Ahorro con el objetivo fallado, de extremo a extremo.** Juego ficticio en Batería con 15 W legibles: dos sesiones al 92 % del objetivo con GPU al 60 % bajan el límite a 13 W. En `learn.py`: 55/60 FPS cuenta como alcanzado (`MISS = 0,90`); con GPU al 95 % tres sesiones lo dan por estable; dos sesiones a 53 FPS con GPU al 80 % se declaran limitadas por CPU; los bajos no intervienen (60 FPS con bajos de 28 se trata como margen). Hoy no existe el estado «verificado»: hacen falta tres sesiones para «estable».
5. **58 → 60 FPS (hipótesis, no defecto actual).** `check_step` juzga solo por la ganancia del 6 %, pero hoy un paso gráfico solo se prueba por debajo del 90 % del objetivo, así que el caso no se da. Aparecerá si 01 sube `MISS`.

**Correcciones a la auditoría**

- El diagnóstico depende del equipo: `_situation()` lee `/sys/class/drm` y `/sys/class/power_supply` del anfitrión, y `ludusavi.FRESH` y los marcadores nativos usan el `HOME` real, así que en la consola del autor la variante «sin índice» leía su copia en `~/homebrew/settings/sweetspot`. `check_clean.py` tampoco bloquea red ni procesos; el flujo de sesiones intenta `busctl --user`. Las pruebas nuevas aíslan todo ello.
- Las variantes `bare` y `dist` dan el mismo resultado para los juegos ficticios: el índice y los perfiles solo afectan a juegos que figuran en ellos. Medir su efecto exige un caso real del índice, todavía pendiente.
- U4 nativo: quitar la salida temprana de `_auto_detect` no basta. Los juegos nativos suelen guardar en `~/.config` o `~/.local/share`, que `discovery.search_roots` no recorre; la prueba solo cubre un INI en la carpeta de instalación.

**Revisión de Codex.** El propietario revisó la fase 00 con Codex y la dio por completada como línea base de software, con la validación física pendiente. Aceptó las correcciones de esta sección.

## Fase 00B (21-dic-2026)

Resueltos y convertidos en requisitos: el señuelo (`decoy_files_are_never_written`), el error de escritura sin resultado y la copia huérfana (`a_failed_write_leaves_everything_as_it_was`, que sustituye a la comprobación anterior más débil). Nuevos requisitos: recuperación de una escritura interrumpida, detección antigua sobre una plantilla y funcionamiento sin `CLOCK_BOOTTIME`. `tests/test_filesafe.py` cubre la elección del archivo y la escritura de varios archivos. Quedan 10 defectos conocidos, todos de U1, U2, U4 y 01; el ejecutor solo los cuenta como conocidos si falla una aserción.

Una revisión independiente de la primera versión encontró, y quedaron corregidos con pruebas: palabras dentro de carpetas de juego, estudio o perfil («Divinity Original Sin 2», «My Games/OldWorld», «Profiles/Default») marcaban como plantilla el archivo real (ahora una carpeta solo cuenta si su nombre entero es de copia: Templates, Backup, Defaults…); un diario irrecuperable bloqueaba Optimizar y Restaurar para siempre (ahora se aparta como `journal.failed.json`, Optimizar lo avisa una vez y Restaurar sigue funcionando); la recuperación tardía podía pisar cambios del jugador (ahora el diario guarda la huella de lo escrito y solo se deshace lo que sigue igual; además se recupera al arrancar el plugin si el juego está cerrado, y nunca recrea carpetas de un juego desinstalado); dos operaciones simultáneas sobre un juego compartían diario (ahora hay un cerrojo por juego, y la prueba falla si se quita); el aprendizaje pasivo al cerrar aceptaba plantillas (ahora solo el modo Aprender, donde el jugador cambia los gráficos a propósito, puede demostrar que una plantilla está en uso); y una búsqueda que se abstiene ya no borra la detección anterior.

Una segunda revisión independiente encontró, y quedaron corregidos con pruebas: la recuperación daba por deshecha una operación aunque hubiera saltado archivos (tarjeta sin montar, juego que reescribe su archivo al salir, archivo ilegible) y borraba la única copia con los ajustes originales. Ahora la copia solo se borra si todos los archivos quedaron como en ella; un archivo cambiado por el jugador se respeta y la copia se conserva; una carpeta ausente deja el diario pendiente hasta que vuelva; un archivo ilegible cuenta como fallo. También: una huella imposible de calcular ya no deja copia huérfana; la recuperación al arrancar toma el cerrojo del juego, vuelve a comprobar que esté cerrado e ignora diarios de menos de un minuto (pueden ser de otro proceso del plugin aún escribiendo tras una recarga); cada diario apartado se conserva con su fecha; y una carpeta como `Backup_2023`, `Config.bak` o `settings_backup` también cuenta como copia.

Una tercera revisión independiente encontró, y quedaron corregidos con pruebas: un error de E/S no previsto tras escribir (disco en solo lectura) hacía borrar la copia aunque los archivos ya tuvieran lo nuevo (ahora solo `filesafe` decide si todo quedó como antes; cualquier otro error conserva la copia); la recuperación podía lanzar excepciones con una carpeta inaccesible y bloquear Restaurar (ahora nunca lanza, y un archivo inaccesible cuenta como fallo, no como cambio del jugador); un diario que espera una carpeta ausente bloqueaba Optimizar para siempre (ahora pasa a `journal.waiting-*.json`, no bloquea, se reintenta en cada operación y al arrancar, y se aparta tras 30 días; un archivo que la operación creó en una carpeta ya borrada cuenta como restaurado); y la ventana de un minuto podía saltarse una recuperación real tras un corte de luz (ahora el diario guarda el arranque y el proceso que escribe, y solo se deja si es de otro proceso vivo del plugin en este mismo arranque).

Revisión de Codex sobre 7081df8 (178/178 obligatorias y 10 conocidas en macOS) con cuatro problemas reproducidos, comprobados de forma independiente aquí antes de corregirlos y ahora cubiertos por pruebas de extremo a extremo:

1. **Instalaciones actualizadas.** Una detección guardada por una versión anterior en `Backup/settings.ini` se seguía escribiendo: `_drop_wrong_file` solo revisaba detecciones débiles y la comprobación final de `apply_graphics` usaba `looks_template(p)` sin raíz, que no mira las carpetas. Ahora una detección automática anterior a 00B (sin `rev`) se juzga con los criterios actuales: si está en una carpeta de plantillas o copias, o si es una copia que la evidencia muestra sin uso (otra copia está en uso, o nada las distingue), se aparta en `discovered/superseded/` (no se borra). La comprobación final usa `discovery.template_at` con la raíz de búsqueda. Se conservan las copias, el registro de lo aplicado, las capturas del jugador y lo elegido en Aprender o a mano.
2. **Ambigüedad en el aprendizaje.** Al cerrar el juego, `passive_pick` adoptaba el primero de dos perfiles iguales cambiados en la sesión, y `learn_finish` tomaba `res[0]`. Los tres caminos (búsqueda, cierre y Aprender) usan ahora `in_use`: copias rivales o archivos con la misma puntuación se distinguen por evidencia o no se elige ninguno (Aprender devuelve `code: "ambiguous"`). Dos archivos distintos empatados también se abstienen, aunque antes decidía el orden.
3. **Copia huérfana antes del diario.** Una copia queda provisional (`manifest.pending.json`, sin listar, nunca destino de Restaurar) hasta que `commit` la confirma tras escribir, o cuando hace falta como vuelta atrás (fallo parcial, recuperación que no deja los archivos como la copia, error no previsto). Una copia provisional sin diario que la nombre se borra solo si tiene más de una hora y todos los diarios de la carpeta se pueden leer. Pruebas de parada en cada límite: tras la copia, tras el diario, tras los archivos y tras confirmar la copia.
4. **Fallo posterior a la escritura.** Si falla el registro de lo aplicado o del estado (u olvidar la optimización tras Restaurar), los registros vuelven a su contenido anterior y la escritura se deshace con el mismo mecanismo con diario (`code: "write_failed"`, `rolled_back: true`). Si no se puede deshacer, se devuelve `partial`, con los archivos tal como se escribieron y la copia listada para Restaurar. Borrar copias antiguas va después y su fallo no afecta al resultado.

Segunda revisión de Codex sobre 00afb65 (187/187 obligatorias, 10 conocidas, macOS, Python 3.14.7): tres problemas de coherencia transaccional reproducidos aquí con su script antes de corregirlos:

1. **Reversión interrumpida.** `_undo` deshacía con un `commit` nuevo cuyo diario sustituía al original; si se cortaba tras el primer archivo, la recuperación veía el segundo como «cambiado por el jugador», devolvía `rolled_back` y borraba el diario.
2. **Registros sin restaurar.** `_put_meta` ignoraba sus fallos y el resultado decía `rolled_back: true` con los registros nuevos.
3. **Corte entre escritura y registro.** El diario desaparecía antes de registrar: un corte dejaba archivos nuevos con registros antiguos y nada pendiente.

Solución única y más sencilla: una operación es una sola transacción con un solo diario, que dura hasta el final (copia → escritura → registro → confirmación de la copia → fin del diario). El diario guarda además los registros del juego (`applied` y `last`) tal como estaban. Si el registro falla, o algo se corta antes del final, la recuperación de siempre devuelve archivos y registros; el diario solo desaparece cuando todo ha vuelto, así que una recuperación cortada se completa en la siguiente y repetirla no cambia nada. Un registro que no se puede devolver cuenta como fallo: nunca se informa de reversión completa. `_undo`, `_after_write` y su restauración aparte de los registros se eliminan. Una revisión propia independiente de esa solución encontró, y quedaron corregidos con pruebas: la recuperación devolvía los registros enteros y borraba lo escrito en ellos después (objetivo, límite de FPS, confirmaciones del vigilante); ahora el diario guarda también los registros tal como los dejó la operación y solo se deshacen sus propios cambios, conservando lo posterior (como un archivo que cambió el jugador), bajo el mismo bloqueo que usa el vigilante. Los registros ya no vuelven mientras un archivo no pueda volver (ilegible, o en una tarjeta sin montar), de modo que registros y archivos dicen lo mismo, y al reintentar una espera se conservan los registros de operaciones posteriores. Un diario mal formado se aparta sin lanzar excepciones. Los diarios del formato intermedio de `_undo` no se tratan aparte: esa versión nunca se instaló.
Tercera revisión de Codex sobre 70ca3c1 (194/194 obligatorias en macOS, CI verde): una operación cortada antes de anotar sus registros, recuperada después de que el jugador cancelara la optimización pendiente y eligiera otro objetivo y otro límite de FPS, devolvía las elecciones antiguas y reactivaba la cola cancelada (sin `meta_after`, todo lo distinto del estado anterior se tomaba como propio). Reproducido aquí con su script. Solución: la operación calcula sus registros nuevos y los anota en el diario antes de escribir ninguno, todo bajo el bloqueo de los registros; un diario sin esa anotación significa que no escribió registros, y la recuperación los deja intactos. Prueba de regresión para Optimizar y Restaurar, repitiendo la recuperación.

Pruebas: corte antes de confirmar, reversión cortada tras el primer archivo, recuperación cortada a medias, cambio del jugador antes de recuperar (se respeta, copia conservada y listada), registro imposible de devolver; cada una repite la recuperación para comprobar que es idempotente.

Limitaciones: la detección de plantillas es por palabras del nombre del archivo (*default*, *template*, *example*, *backup*, *old*…) y por carpetas con ese nombre exacto; un juego cuyo archivo real se llame así queda sin propuesta gráfica hasta usar Aprender (decisión aceptada: integridad antes que cobertura). Dos copias con los mismos ajustes, o dos archivos con la misma puntuación, escritos con menos de un minuto de diferencia quedan en abstención. Una detección débil (sea cual sea su versión) aún se olvida cuando la búsqueda espera al archivo que conoce el índice (comportamiento previo, sin escritura). Una operación interrumpida justo después de su última sustitución se deshace al recuperarla. Deshacer tras un fallo del registro no tiene su propia prueba de interrupción. Una copia provisional queda en disco mientras exista en la carpeta un diario apartado ilegible. No se ha probado en Python 3.11 local (lo cubre la CI) ni en consola física.

**Pendiente de hardware.** Persistencia tras reiniciar el juego, FPS y vatios reales, navegación con mando, Panel de Control instalado, Deck LCD física. No hay línea base física conforme al protocolo A/B: la medición previa de Cyberpunk 2077 (13 W, 13,9 → 24,9 FPS) fue con 0.1.5 y una sola repetición.

## U3 · Instalación pública frente a desarrollo (21-dic-2026)

**Método.** Inspección del código y de `scripts/package.sh`, auditoría con `tools/audit_package.py` de un montaje simulado del paquete (mismos archivos que copia `package.sh`, licencia del índice sustituida por un marcador) y, en solo lectura, del ZIP de desarrollo que había en `out/` (20-dic). Ejecución de `tests/clean_env.py` importando el backend y todos sus módulos desde el paquete montado, sin red ni procesos (`tests/test_package.py`). No se instaló ni publicó nada, no se descargó el índice ni su licencia, no se ejecutó ninguna investigación real y no se usaron datos del jugador.

**Inventario.**

| Elemento | Dónde | Clase | Estado tras U3 |
|---|---|---|---|
| `dist/`, `main.py`, `plugin.json`, `package.json`, `LICENSE`, `py_modules/`, `profiles/` | paquete | distribuido | exigidos por `package.sh`; auditados |
| Índice Ludusavi `ludusavi.json.gz` | generado al publicar (no está en Git) | distribuido, opcional para el núcleo | el plugin arranca sin él (variante `bare` y paquete sin índice); Ajustes avanzados mostrará si está |
| Licencia `ludusavi-manifest.LICENSE` | descargada por `release.yml` | distribuido | **defecto corregido**: `package.sh` no la exigía; un ZIP local llevaba el índice sin licencia. Ahora la exige y la auditoría falla sin ella |
| Copia refrescada del índice en `settings/ludusavi.json.gz` | temporizador de usuario `sweetspot-ludusavi` | exclusivo de desarrollo | solo existe en la consola del autor; el plugin no lo instala. Un usuario nuevo usa el índice del paquete |
| Marcador `settings/ia_local` | creado a mano | exclusivo de desarrollo | **ya no activa nada**: dato de migración que solo muestra un aviso |
| Consentimiento `settings/research.json` | creado por el jugador | opcional | versión del aviso, proveedor, fecha, número de investigaciones |
| Claude Code (`~/.local/bin/claude`) | instalado por el jugador | opcional | se detecta sin red; ausente no cambia el núcleo |
| ProtonDB, versiones de GitHub | red | opcional | ya documentados; sin red el núcleo sigue |
| Perfiles del jugador, capturas, sesiones, copias | `settings/` | datos del jugador | nunca en el paquete (la auditoría lo comprueba) |
| Atribuciones «Verificado en tu Ally X» / «en este equipo» | perfil 2446852746 | **defecto corregido** | sustituidas por «Comprobado en una ROG Ally X de pruebas»; cada perfil lleva `provenance` |

**Permisos.** El paquete no lleva enlaces, setuid ni archivos escribibles por otros. El plugin no pide permisos nuevos en U3; la investigación lanza un proceso del usuario en su propio grupo, que se termina entero al cancelar o revocar.

**Procedencia de perfiles.** `provenance` en cada perfil incluido: origen `bundled`, dispositivo para el que se eligieron los valores, alcance (`hardware` siempre; `edition` para accesos directos, que corresponden a una tienda concreta; `adapter_test` cuando la correspondencia entre archivo y menú se comprobó) y el dispositivo y fecha de la comprobación. Las propuestas de la IA llevan `provenance.source = ai_research`, `adapter_verified = false`, y pasan por las mismas comprobaciones de plantilla que un archivo descubierto.

**Documentación.** El README decía que el plugin consulta el manifiesto de Ludusavi en GitHub: no es así, el índice va en el paquete. También decía que solo se envían los nombres de los ajustes: se envían con sus valores. Ambos corregidos en ES/EN.

**Investigación opcional (decisión del propietario).** `py_modules/advisor/aiprovider.py` separa consentimiento y proveedor del motor; Claude Code es el único proveedor. El backend comprueba consentimiento y proveedor en `research_game`, no solo la interfaz. Simulado sin red: ausente, marcador antiguo con y sin Claude Code, sin consentimiento, consentimiento de un aviso anterior, autorizado (no envía nada al activar), revocado durante una investigación (respuesta descartada), revocado desde ajustes (proceso detenido), borrado de propuestas (conserva perfiles propios). En todos los casos el estado de gráficos y la posibilidad de aplicar no cambian.

**Revisión de Codex sobre 77264cd.** Corregido: la plaza de investigación se reserva antes de la primera espera, y una compuerta por investigación hace atómicos el arranque del proveedor, el guardado y la parada; revocar o reactivar invalida solicitudes en preparación; cancelar conserva la plaza hasta que termina el hilo del proveedor. La petición se construye una sola vez (`research.payload`), solo con ajustes gráficos reconocidos por su nombre corto y valores simples, sin prefijos de sección ni de cuenta; la vista previa es esa misma petición y la investigación exige su resumen, así que un archivo cambiado no se envía. El borrado masivo y el descarte encuentran las copias reales (`N.AAAAMMDD-HHMMSS[.n].bak`), devuelven el último perfil propio con un solo renombrado, no sobrescriben copias del mismo segundo, conservan el perfil si falla una escritura e informan de fallos por juego.

**Revisión de Codex sobre af8f6e8.** Corregido: guardar, descartar y borrar propuestas comparten un cerrojo desde la primera lectura hasta el último renombrado, y en el backend la limpieza y la investigación se excluyen en ambos sentidos (`cleanup_running`, `research_running`), así que un borrado ya no puede eliminar el perfil propio que otro acaba de restaurar. Una investigación cancelada o revocada antes de que su tarea empiece libera su plaza al terminar la tarea, solo la suya. Una palabra se envía solo si es una opción gráfica conocida o la lista un perfil comprobado del juego (nunca uno hecho por la IA); los números del registro (`dword`, `qword`) se validan aparte y las listas de bytes, que pueden contener texto, no se envían. Las regresiones nuevas fallan con el código anterior (escenario ejecutado contra af8f6e8 en una copia temporal).

**Pendiente.** Interfaz de Ajustes avanzados y de la tarjeta del juego, tras validar el diseño (docs/design/u3). Comprobar en consola el aviso con mando. Validar el paquete real publicado (con el índice y la licencia descargados) cuando se autorice publicar.

## U4 · Juegos nativos y externos (22-dic-2026)

**Método.** Diseño previo en docs/design/u4, 85 pruebas nuevas con títulos ficticios (`tests/test_installs.py`) y simulación completa de instalación limpia. Diablo IV y Forza aparecen solo como regresiones, con archivos inventados. No se instaló nada ni se leyeron ni tocaron juegos o datos reales. Ninguna medición física.

**Cobertura frente a 00** (los mismos nueve escenarios sintéticos, no una muestra de Steam; igual en Ally X y Deck LCD simuladas):

| Escenario | Fase 00 | U4 |
|---|---|---|
| INI, JSON y Unreal con Proton; acceso directo con INI | detecta, aplica y restaura | igual |
| INI con números sin escala | manual | igual |
| Dos claves; binario; sin archivo | sin propuesta | igual |
| Nativo sin prefijo, INI en su instalación | no detectado | detecta, aplica y restaura idéntico |

**Casos nuevos.** Carpetas nativas del jugador por nombre exacto (`~/.config`, `~/.local/share`, Unreal, Godot, Unity); señuelos, partidas y enlaces; dos instalaciones homónimas; dos accesos directos con ID distinto y un mismo perfil, sin compartir archivo, copia ni registro; homónimos incompatibles por programa, formato, claves o tipo de valor; copia y restauración en la ruta de cada uno.

**Revisiones.** La primera versión pasaba sus 34 pruebas y tenía defectos reproducidos por una revisión independiente: escribía en archivos de otros juegos si el acceso directo abría un programa en una carpeta compartida, mezclaba dos accesos al mismo programa, dejaba de reconocer juegos nativos que además llevan un `.exe` y tardaba 24 s con 400 accesos directos.

La versión siguiente (c1c802d) también falló, en la revisión del propietario y en una segunda independiente: si la carpeta de un juego se sustituía por un enlace a la de otro, Restaurar sobrescribía el otro; si un acceso directo pasaba a abrir otro programa, sus copias antiguas seguían disponibles y modificaban el juego anterior, y la cola y la propuesta de IA pasaban al nuevo; el nombre de un motor (`love`, `dosbox`) llevaba a su carpeta compartida. Además, una prueba tomaba una copia cualquiera y fallaba según el orden del directorio (CI con Python 3.14).

Solución: cada copia registra a qué carpeta llevaba y un único control la comprueba antes de cualquier escritura; los datos de un acceso directo pertenecen al programa que abre y se guardan aparte, enteros, cuando cambia.

La revisión de esa solución (a06ae47) encontró dos inferencias sin prueba: bastaba con que la carpeta enlazada se llamara igual, y con que el programa nuevo estuviera en el prefijo del acceso directo. Ahora la continuidad se demuestra con los mismos inodos o con un contenido que SweetSpot conoce, y el prefijo no prueba nada: lo que dejó en él el programa anterior sigue siendo suyo hasta que algo lo reescribe. Una tercera revisión independiente de ese cambio, antes de subirlo, reprodujo doce casos más, corregidos con su prueba: un juego de Windows con el prefijo en duda pasaba por nativo, un AppImage suelto bloqueaba las bibliotecas enlazadas, mover un juego a otra biblioteca desde Steam lo dejaba en espera, un archivo detectado al cerrar cruzaba de programa y el disco lleno impedía abrir el panel. Diecinueve pruebas fallan sobre a06ae47.

**Pendiente de hardware.** Un juego nativo real y uno añadido a mano: detección, detección de juego abierto por `SteamGameId`, persistencia al reiniciar y restauración. El perfil de Diablo IV (Battle.net) exige ahora encontrar `Diablo IV.exe` en su prefijo, sin comprobar en la consola.
