# SweetSpot · Instrucciones de desarrollo para Claude

SweetSpot ayuda a elegir y comprobar ajustes por juego en consolas SteamOS. La prueba principal es una instalación nueva con un juego ajeno a la biblioteca de desarrollo. Mantén útil el plugin sin perfiles incluidos, historial, Panel de Control, Claude, red ni archivos privados, dentro de las capacidades reales del dispositivo.

## Antes de cambiar código

- Lee las instrucciones locales aplicables, comprueba rama, revisión, cambios sin confirmar y diferencias con la base del plan. Conserva el trabajo en curso. Si la consola ya resolvió una tarea, demuéstralo con pruebas y evita duplicarla.
- Para la evolución del optimizador usa docs/PLAN_OPTIMIZACION.es.md y docs/CLAUDE_CONSOLA.es.md. La evidencia de partida está en docs/AUDITORIA_INSTALACION_LIMPIA.es.md. El plan histórico describe también funcionalidades retiradas. Comprueba el código actual.
- Trabaja en el bloque solicitado. Para empezar desde cero usa 00. No avances a cambios funcionales si el encargo se limita a diagnóstico. Una tarea puntual fuera del plan puede resolverse directamente.

## Reglas de producto

1. Trata como capacidades independientes lectura de sensores, evaluación de FPS, control de potencia, límite de FPS, gráficos, compatibilidad e investigación opcional. Si falta una, conserva las demás. Explica qué se puede hacer y qué evidencia falta. Cero cambios pendientes no demuestra rendimiento.
2. Primero reproduce el problema con un juego ficticio sin perfil. Si necesitas una regla específica, aísla los datos en un perfil o adaptador comprobado. Añade un segundo caso ajeno y un caso negativo. Evita condicionales por título, ID personal, ruta de usuario o consola en la lógica común. Un nombre parecido nunca basta para escribir.
3. Distingue estimado, aplicado, pendiente, parcial y verificado. Guarda objetivo y resultados por contexto. No mezcles vatios APU con descarga de batería. No recomiendes reducir potencia si el objetivo o su estabilidad fallan o se desconocen.
4. Respeta las preferencias, la propiedad del control de potencia y el consentimiento. No modifiques gráficos desconocidos. Conserva copia y retorno al estado previo. Los cambios al cerrar deben corresponder al juego y propuesta aceptados. La investigación externa debe ser voluntaria y prescindible.
5. Evita datos privados, rutas personales y afirmaciones sobre «tu consola» en perfiles compartidos. Mantén ES/EN, navegación con mando y datos de versiones anteriores.

## Validación y entrega

- Usa directorios temporales, dispositivos simulados y servicios falsos para pruebas automáticas. Nunca borres datos del jugador para simular una instalación nueva. No instales, publiques, actives depuración ni cambies ajustes de la consola como efecto secundario de probar el código.
- Ejecuta los comandos pertinentes de docs/CLAUDE_CONSOLA.es.md y la CI del repositorio. Usa las pruebas Python por archivo. Comprueba tipos y compilación al tocar el cliente. Revisa cambios y archivos nuevos.
- Distingue inspección, simulación, paquete probado y medición física. Entrega los fallos, resultados, pasos de reversión y pruebas pendientes. No extrapoles cobertura a Steam a partir de casos sintéticos.
