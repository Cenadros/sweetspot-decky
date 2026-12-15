# Plan de pruebas — Ally Advisor (14-dic-2026)

Estado: ⬜ pendiente · ✅ bien · ❌ fallo (con nota) · ➖ no aplica

## Juegos disponibles y qué cubre cada uno

| Juego | Perfil | Gráficos | Sirve para probar |
|---|---|---|---|
| Fields of Mistria (2142790) | automático (aprendido) | ✓ 2 archivos | Ligero y rápido: laboratorio, partidas, avisos, límite Steam, cierres |
| Forza Horizon 6 (2483190) | incluido, medido | ✓ 22 ajustes | Juego exigente: partidas, límite Steam 60 en juego, aviso de FPS |
| STAR WARS: Galactic Racer (4078430) | incluido (Unreal) | ✓ 32 ajustes | Unreal; medir Equilibrado a 45 FPS |
| STAR WARS Episode I Racer (808910) | incluido | ✓ 5 ajustes | Juego antiguo, TDP muy bajo (7–10 W) |
| Moonlighter 2 (no Steam) | investigado con IA | ✓ 1 ajuste | Perfil hecho por IA |
| Diablo IV (Battle.net, no Steam) | incluido | ✓ 28 ajustes | Necesita tu sesión de Battle.net → lo juegas tú |
| Diablo IV (Steam) | incluido | sin archivo | Solo Proton/TDP |
| NFS Hot Pursuit R., REPLACED, Spider-Man R., Metro 2033 R. | incluido | sin archivo | Optimizar sin gráficos: Proton + opciones de arranque + TDP |
| BALL x PIT (2062430) | ninguno | — | Juego desconocido: qué muestra, aprender ajustes |

## A. Sin abrir juegos (lo hago yo)
| # | Prueba | Juegos | Estado |
|---|---|---|---|
| A1 | El panel abre sin errores en las 4 pestañas | todos (12) | ✅ sin errores. Arreglado: al cambiar de juego se veían unos segundos datos de Panel del juego anterior. Diablo IV (Steam) ➖: Steam no lo tiene en la biblioteca |
| A2 | Textos legibles: sin «Nivel N», sin claves internas, sin undefined/NaN | todos | ✅ tras arreglar: decimales con coma, «Preajuste 8» → «Personalizado», Ep I Racer ya no dice «ponlo en Steam» |
| A3 | «¿Qué quieres? / ¿Se puede?» da una respuesta coherente con lo medido | Forza, GR, Mistria | ✅ Forza «Sí, Equilibrado 25 W»; GR/Ep I «Aún no lo sé, mide el que tienes» |
| A4 | Optimizar: el diálogo dice exactamente lo que va a cambiar | NFS, Metro, Ep I Racer | ✅ (añadido: también menciona el límite de FPS) |
| A5 | Aplicar gráficos → copia de seguridad → «Deshacer» deja el archivo idéntico | Ep I Racer | ✅ mismo hash. Ahora «Restaurar» también quita el límite de FPS |
| A6 | Proton recomendado y opciones de arranque se aplican y se ven en Steam | juegos sin archivo | ⏸ solo NFS cambiaría (GE-Proton10-34 → Experimental): pendiente de tu permiso |
| A7 | TDP pendiente: se guarda y se envía a Panel al abrir el juego | Ep I Racer | ✅ 8 W en Panel al arrancar |
| A8 | Navegación con mando (flechas/A) en las 4 pestañas y en los chips | GR | ✅ todo alcanzable (detalle: al bajar se enfoca «30», no el elegido) |
| A9 | Juego sin perfil (BALL x PIT): qué ofrece, sin errores | BALL x PIT | ✅ sin errores. Mejora apuntada: «¿Qué quieres?» también en juegos sin archivo (TDP + límite) |
| A10 | Investigar con IA | — | ➖ ya probado con Moonlighter 2; no repito para no gastar tu uso |

## B. Con el juego abierto (lo hago yo con tu permiso para usar la consola)
| # | Prueba | Juego | Estado |
|---|---|---|---|
| B1 | Al abrir: TDP pendiente aplicado, comprobación «el juego respetó los ajustes» | Ep I Racer | ✅ 8 W enviados; «5/5 ajustes respetados» |
| B2 | Laboratorio «Buscar TDP mínimo» y que el resultado pase a «¿Se puede?» | Forza | ✅ el resultado del laboratorio (Batería 17 W) aparece como «Menos consumo» y, pidiendo 3 h, como propuesta principal |
| B3 | Registro de partida ≥5 min con FPS | Forza | ✅ 15 min registrados con FPS, W y temperatura (borrada después: tenía 4 min forzados a 10 W) |
| B4 | Límite de FPS en juego | Mistria, Ep I, Forza | ❌→✅ El de Steam NO funciona en la Ally (Steam no gestiona su pantalla). Rehecho con gamescope: Mistria 120 → 45 FPS clavados; se pone al abrir y se quita al cerrar; admite cualquier valor (40, 45…) |
| B5 | Aviso de FPS bajo (forzando poco TDP a propósito) | Forza | ✅ «⚠ Forza Horizon 6: Va a 52 FPS (objetivo 60)». Salió demasiado pronto (una sola muestra baja): ahora exige 4 de 6 muestras por debajo |
| B6 | Aviso de cierre inesperado y tarjeta Estabilidad | Mistria | ➖ ya probado el 14-dic con un fallo simulado; sin cierres reales hoy |
| B7 | Medir Equilibrado a 45 FPS → respuesta «Sí/No» | Galactic Racer | ⏸ te toca: juega 5 min con Equilibrado |
| B8 | Ep I Racer: medir y fijar el TDP mínimo real | Ep I Racer | ⏸ el juego no aceptó teclas simuladas en el menú; menú a 60 FPS con 8 W |

## C. Te necesito a ti
| # | Prueba | Estado |
|---|---|---|
| C1 | Jugar con batería (sin enchufar) 20–30 min: autonomía medida, sugerencia de situación, aviso de horas | ⬜ |
| C2 | Diablo IV (Battle.net): aplicar perfil y jugar un rato (tu sesión) | ⬜ |
| C3 | TV/dock: detectar TV y sugerencia «Calidad» (si tienes dock o cable) | ⬜ |
| C4 | Aviso de temperatura: solo aparece si de verdad se calienta; no lo fuerzo | ⬜ |

## Optimización final (lo que dejamos aplicado)
| Juego | Gráficos | TDP (Panel) | Límite FPS |
|---|---|---|---|
| Forza Horizon 6 | Equilibrado | 25 W | 60 |
| Galactic Racer | Equilibrado (Media, texturas Alto) | 25 W | 45 |
| Episode I Racer | Equilibrado | 8 W | 60 |
| Diablo IV (Battle.net) | Equilibrado | tus 17 W (no lo toco) | 60 |
| Moonlighter 2 | Equilibrado (IA: límite del juego 300 → 60) | tus 17 W (no lo toco) | 60 |
| REPLACED | sin archivo | 15 W al abrirlo | 60 |
| Spider-Man Remastered | sin archivo | 25 W al abrirlo | 60 |
| Metro 2033 Redux | sin archivo | 20 W al abrirlo | 60 |
| NFS Hot Pursuit R. | — | — | — (pendiente: cambiar Proton, te pregunto) |
| Fields of Mistria, BALL x PIT | sin cambios | — | — |

Hallazgo: «Optimizar» sustituía un TDP que ya pusiste en Panel por el estimado del perfil, aunque Panel hubiera medido que el tuyo basta
(Diablo IV 17 → 22 W, Moonlighter 17 → 15 W). Cancelados y arreglado: si tienes TDP propio en Panel medido con ese perfil,
se respeta («17 W (el tuyo)») y solo se baja si Panel vio que sobra potencia o el laboratorio midió algo mejor.

Después de las pruebas:
- «¿Qué quieres? / ¿Se puede?» también en juegos sin archivo de ajustes (NFS, REPLACED, Spider-Man, Metro): objetivo, medir,
  y «Aplicar N W y límite de G FPS». Probado en pantalla; sin partidas medidas aún.
- Arreglado «Aplicado «undefined»» en esos juegos (panel y botón de la biblioteca).
- Repaso final: 11 juegos × 4 pestañas sin errores ni textos raros.
- NFS: sin tocar Proton (esperando tu decisión).

## Resultados
Otros arreglos durante las pruebas:
- La selección de perfil se «heredaba» del juego anterior (Ep I Racer mostraba «Batería» por venir de Mistria).
- Si un juego se aplicó antes de existir el límite de FPS, ahora sale el botón para ponerlo (y «Optimizar» no dice «Optimizado» sin él).
- Probando con teclas simuladas, el salvapantallas de Panel quita el foco al juego y deja de dar FPS (con mando real no pasa).

## Diablo IV: «no hay datos de FPS» (14-dic, 22:00)
- Causa: Panel lee el foco de gamescope por un canal (stats.pipe) que también lee Steam; si Steam se lleva las líneas,
  Panel no sabe qué juego hay. Con juegos de Steam tiene respaldo (número del juego); con no-Steam (Diablo IV de Battle.net) no.
  Explica también los cortes intermitentes de FPS que vimos con Forza.
- Arreglo: el plugin pide los FPS a gamescope con el número del juego (reutiliza el lector de Panel) cuando Panel no los da.
  Probado con Diablo abierto: ~45 FPS a 17 W.
- 14-dic 22:15: lector de FPS propio (`fpsprobe.py`) validado en Mistria: 120 FPS sin límite y 45,0 con límite 45 (igual que Panel).
  Modo sin Panel probado en Forza: Perfil, Energía (autonomía visible; aviso de poner los W a mano) y Medir (partidas sí, laboratorio no).
