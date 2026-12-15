# Plan de Ally Advisor (dic 2026)

Objetivo: dejar de aplicar recomendaciones genéricas y **medir en el propio Ally X** qué funciona mejor en cada juego.
Regla fija: todo es por juego, nunca global, y nada se aplica solo al arrancar sin que el usuario lo pida.

## Fase 1 — Autonomía en horas  ✓ hecho (14-dic)
- Leer la batería real (capacidad actual, no la de fábrica) desde /sys/class/power_supply/BAT0.
- Medir el consumo real de la batería mientras se juega sin enchufar, por juego y perfil.
- Estimar el consumo de los perfiles aún no medidos: base del sistema (pantalla, RAM…) + TDP del perfil
  (o lo que el juego realmente gasta, según la telemetría de Panel).
- Mostrar «≈ 4 h 20 min» en cada perfil y una tabla en Energía; marcar «medido» o «estimado».

## Fase 2 — Laboratorio de perfiles  ✓ hecho · probado conduciendo en Forza (14-dic)
- Arreglado tras la prueba real: cuenta atrás de 15 s (los juegos se pausan al abrir el menú de Steam), una sola búsqueda a la vez,
  partidas sin los 4 primeros minutos (portada/menús) y con mediana de FPS.
- Pendiente: repetir la comparación Equilibrado/Batería en Forza con los arreglos.
- ✓ FPS reales: lector de gamescope de Panel (get_kiosk_live). No hace falta MangoHud.
- ✓ «Buscar el TDP mínimo» (probado en Fields of Mistria: 60 FPS hasta 8 W).
- ✓ Registro por partida (≥5 min): FPS de Panel cada 30 s + vatios del APU (amdgpu PPT); tabla «Tus partidas» con FPS/W y recomendación; la autonomía usa esos vatios.
- Pendiente (opcional): resaltar el perfil recomendado por datos en la cuadrícula de perfiles.
- Fuente de FPS: MangoHud con registro a archivo (opción de arranque, fusionada sin pisar otras) o el HUD de Panel.
- «Probar perfiles»: en la partida, aplicar cada perfil N minutos y medir FPS medios, 1 % bajos, vatios y temperatura.
  (Los ajustes gráficos solo cambian al reiniciar el juego → probar entre sesiones; el TDP sí se puede variar en vivo.)
- Búsqueda del TDP mínimo que mantiene el objetivo de FPS (variando el TDP en vivo vía Panel).
- Recomendación con datos: FPS por vatio, horas de batería y estabilidad.

## Fase 2b — Revisar el diseño del panel  ✓ pestañas Perfil · Energía · Medir · Juego (14-dic); ✓ probado con navegación de mando (flechas/A): Medir no se podía bajar → tabla e historial enfocables
- Hay demasiada información en una sola columna: repartir en pestañas o apartados (p. ej. Perfil · Energía · Laboratorio · Compatibilidad).
- Lo importante arriba (perfil + Optimizar); el detalle, plegado o en su pestaña.
- Revisar primero en el lienzo de diseño y después en la consola.

## Prueba real Forza (14-dic, conduciendo, enchufada, mismo punto de salida)
- Equilibrado a 25 W: 59.9 FPS (mín. 58.1), 26.6 W de APU, 79 °C (máx. 85) → cumple 60.
- Batería a 13 W: 35.1 FPS (mín. 27.1), 12.9 W, 68 °C (máx. 73) → no llega a 40. Decidir: tope de 30 FPS o subir TDP.
- Decisión del usuario: 60 FPS también en Batería. Laboratorio conduciendo con gráficos de Batería: 60 FPS hasta 17 W
  (15 W → 50). Partida de comprobación a 17 W: 59.9 FPS (mín. 53.3). Perfil: Batería = objetivo 60, 17 W.
- Panel apaga su lector de FPS 10 s tras la última consulta → el medidor de partidas ahora lo despierta 1,5 s antes de medir.

## Pestaña Perfil en 3 pasos (14-dic, a partir del feedback del usuario) ✓
- «¿Qué quieres?»: FPS (30/40/45/60/90) y, opcional, horas con batería (2/3/4 h) → last.json goal.
- «¿Se puede?»: una sola respuesta con lo medido (pasos del laboratorio = FPS a cada TDP; partidas ≥5 min):
  Sí → «Aplicar <perfil> a X W» (+ alternativa menos consumo/mejor imagen, + probar mejor imagen sin medir);
  No → techo medido + «Quedarme con N FPS»; Aún no lo sé → medir el aplicado o probar otro.
  Enchufada: mejor imagen que llega; con batería u horas: lo que menos gasta. Aplicar fija también el objetivo del perfil.
- «O elige a mano»: los 4 perfiles. Quitadas la sugerencia de situación suelta y la Propuesta separada.
- También: el TDP del laboratorio entra en Optimizar; niveles legibles (no «Nivel N»); Investigar en todos los juegos.
- Funcionalidad 1 y 2 cubiertas aquí. Quedan la 3 (avisos durante la partida) y la 5 (límite FPS/Hz de Steam).

## Funcionalidad 5 — Límite de FPS (14-dic) ✓ probado en juego
- Primer intento con el perfil de rendimiento de Steam (SystemPerfStore.UpdateSettings): se guarda, pero en la Ally X
  NO actúa (msgLimits.disable_refresh_rate_management = true: Steam no gestiona esta pantalla; Panel tampoco lo ofrece).
  Mistria seguía a 120 FPS. Deshecho en Forza, Ep I Racer y Mistria.
- Ahora: `gamescopectl debug_set_fps_limit N` (backend, como deck, con XDG_RUNTIME_DIR). Cualquier valor (40, 45…):
  Mistria 120 → 45/40/30 clavados. last.json fps_cap; se pone al abrir el juego y se quita al cerrar (marca fps_cap_on;
  también se quita al cargar el plugin si quedó puesto). Si el juego ya está abierto, al momento.
- Al Aplicar/Optimizar el límite = objetivo de FPS; «Restaurar copia» lo quita. Frecuencia de pantalla: no tocamos.

## Funcionalidad 3 — Avisos durante la partida (14-dic) ✓ (pruebas unitarias)
- live_check(appid, fps) desde el muestreo de 30 s; _live_warnings: FPS < 90 % del objetivo de media 3 min; Tctl ≥ 94 °C ~2 min;
  con objetivo de horas, si no se llega; batería ≤ 20 %. Una vez por partida; nada en los 3 primeros minutos ni durante el laboratorio.
- Toast; pulsar abre Ally Advisor (Perfil, o Energía si es temperatura). Falta verlo en una partida real.

## Fase 3 — Detectar cierres y arreglarlos  ✓ hecho (14-dic)
- ✓ Señales: procesos de informe de fallos (CrashReportClient, winedbg, WerFault…), logs de Unity/Unreal escritos en la partida,
  y dos cierres seguidos en menos de 60 s. (Steam no guarda la salida del juego y el código de salida casi siempre es 0.)
- ✓ Aviso al cerrar + tarjeta «Estabilidad» en la pestaña Juego: probar otra versión de Proton (sin repetir las que fallaron).
- ✓ Recuerda la versión con la que aguantó 10 min seguidos.
- ✓ Si falta GE-Proton, indica instalarla con Wine Cellar (ya instalado). Instalar directamente: pendiente (su API no es pública).
- Sesión muy corta o error en el registro de Proton → aviso con causa probable.
- Proponer otra versión de Proton u opción de arranque; probar y recordar la que funciona.
- Instalar GE-Proton con un toque si es la recomendada y falta.

## Fase 4 — Un perfil para cualquier juego  ✓ IA hecha (14-dic)
- ✓ «Investigar este juego» (pestaña Perfil, si hay archivo de ajustes y no hay perfil incluido): Claude Code del usuario
  en modo seguro, solo WebSearch/WebFetch, salida JSON con esquema. Envía solo nombre, motor y claves gráficas (sin rutas).
  Se validan claves y tipos; guarda en settings/profiles/<appid>.json (copia .bak si ya existía). Probado con Moonlighter 2:
  59 s, 4 perfiles, confianza baja → solo FPS y resolución automáticos, resto «hazlo tú en el juego».
- Pendiente: adaptadores Source, RE Engine, Frostbite, Godot. No hay ningún juego instalado con esos motores para probarlos.

## Fase 5 — Perfiles según la situación  ✓ hecho (14-dic)
- Perfil distinto para batería, enchufado y TV. Solo como sugerencia («Estás enchufado: ¿cambio a Calidad?»).
- ✓ Situación: TV (conector DRM externo conectado) > enchufada (fuente Mains online) > batería.
- ✓ Aprende: lo que aplicas en cada situación queda como preferencia (applied/<appid>.last.json → situ). «Me quedo así» también.
- ✓ Sin preferencia, solo sugiere si el perfil actual se eligió en otra situación (batería→Equilibrado, enchufada/TV→Calidad).
- Pendiente: probar TV de verdad con un dock/cable; los perfiles aplicados antes de hoy no tienen situación y no sugieren nada.

## Fase 6 — Historial por juego  ✓ hecho (14-dic)
- Cronología por partida: perfil, vatios, FPS, temperatura, batería gastada; aviso si una actualización empeora.
- ✓ Cada partida (≥5 min) guarda además: temperatura media/máx (k10temp, tras el calentamiento), % de batería gastado
  (solo si empezó y acabó sin enchufar), buildid de Steam, versión de Proton y situación.
- ✓ Pestaña Medir → «Historial»: últimas 8 partidas y cierres inesperados; marca «tras actualizar».
- ✓ Aviso si con el mismo perfil la versión nueva da <90 % de los FPS de la anterior (≥10 min en cada una).
- Pendiente: verlo con partidas reales (sessions.json está vacío desde la limpieza de las mediciones de menús).

## Fase 7 — Compartir y publicar  ⏸ aplazada (14-dic): sin git todavía
- Decisión: la versión publicada NO lleva «Investigar» (usaría la cuenta de Claude de cada consola). Opción A: los perfiles
  que se investiguen y prueben aquí se incluyen como perfiles fijos en profiles/. Ya preparado: la función solo se activa
  si existe settings/ally-advisor/ia_local (creado a mano en esta consola).
- Más adelante, opcional: clave de API propia de cada persona.
- Exportar/importar perfiles; repositorio común de perfiles verificados en Ally X.
- Soporte de otros equipos (Ally, Legion Go, Steam Deck) y publicación en la tienda de Decky. Requiere git.

## Convivencia con Panel de Control (14-dic)
Panel complementa, no es requisito.

| Qué | Quién lo hace | Sin Panel |
|---|---|---|
| FPS | Ally Advisor: `py_modules/advisor/fpsprobe.py` (protocolo gamescope_control, proceso aparte). Panel solo como respaldo si gamescope no responde | Funciona |
| Gráficos, Proton, opciones de arranque, límite de FPS (gamescope) | Ally Advisor | Funciona |
| Partidas medidas, autonomía, avisos | Ally Advisor | Funciona (sin vatios reales: usa los del perfil) |
| Cambiar TDP, laboratorio de TDP mínimo | Panel (root, es el dueño de la energía) | TDP propio (ROG Ally): por juego, al abrir se aplica y al cerrar se restaura; laboratorio incluido. Sin Auto-TDP |

Reglas para no chocar con Panel:
- El TDP se escribe solo por la API de Panel, siempre con `context_appid` y ámbito «game».
- No se pisa un TDP que el usuario puso a mano en Panel (regla keepMine).
- Si Panel tiene Auto-TDP para el juego, el límite de FPS no baja de su objetivo de FPS (si no, Panel subiría vatios).
- Pruebas: `localStorage["ally-advisor:sin-panel"]="1"` simula que Panel no está.

### TDP propio sin Panel (14-dic)
- `plugin.json` lleva el flag `root`, pero al importar `main.py` (`_drop_root`) el plugin lanza
  `py_modules/advisor/tdp_helper.py` (único código como root: solo escribe `ppt_pl1_spl/pl2_sppt/pl3_fppt` de
  asus-armoury, entero y dentro de min/max, los tres al mismo valor como Panel), devuelve a `deck` sus carpetas y
  baja a `deck` para todo lo demás (archivos de juegos, Steam, Claude, gamescope). Ayudante por stdin/stdout; muere al cerrarse la tubería.
- Nunca escribe si Panel está instalado y no desactivado (`loader.json` → `disabled_plugins`).
- `native_tdp.json` {appid: W}. Al abrir el juego se aplica; al cerrarlo (o descargar el plugin) vuelve el TDP de antes.
- Frontend: `pdcTdp()` devuelve el mismo objeto con `native: true`; la interfaz no cambia salvo textos y sin Auto-TDP.
- Probado en Forza con Panel desactivado: 25/20/15/10 W → consumo APU 25,0/20,0/15,0/10,0 W; laboratorio completo
  desde la interfaz (Equilibrado: 17 W para 60 FPS, igual que con Panel); al cerrar volvió a 13/15/15.
- Ojo Decky: tras desactivar/activar un plugin, el menú de Decky se quedó pintando la versión vieja de Ally Advisor
  (incluso tras reinstalar). Se arregla recargando la interfaz de Steam. Añadido respaldo: el panel revisa cada 1,5 s si cambió el juego.
