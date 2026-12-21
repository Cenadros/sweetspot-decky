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
3. **Sesión sin vatios.** `_close_session` descarta la sesión entera si el dispositivo no da vatios APU (`apu_n`), aunque haya FPS. Va a U2.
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

Limitaciones: la detección de plantillas es por palabras del nombre del archivo (*default*, *template*, *example*, *backup*, *old*…) y por carpetas con ese nombre exacto; un juego cuyo archivo real se llame así queda sin propuesta gráfica hasta usar Aprender. Dos copias con los mismos ajustes escritas con menos de un minuto de diferencia también quedan en abstención. `_drop_wrong_file` aún olvida una detección débil antigua cuando la búsqueda espera al archivo que conoce el índice (comportamiento previo, sin escritura). Sin prueba automática: el aprendizaje pasivo al cerrar (solo su selección, `passive_pick`, está probada). Una operación interrumpida justo después de su última sustitución se deshace al recuperarla (queda como si no se hubiera aplicado). No se ha probado en macOS real ni en Python 3.11 local (lo cubre la CI).

**Pendiente de hardware.** Persistencia tras reiniciar el juego, FPS y vatios reales, navegación con mando, Panel de Control instalado, Deck LCD física. No hay línea base física conforme al protocolo A/B: la medición previa de Cyberpunk 2077 (13 W, 13,9 → 24,9 FPS) fue con 0.1.5 y una sola repetición.
