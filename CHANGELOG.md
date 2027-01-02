# Changelog

All notable changes to SweetSpot. Versions follow [Semantic Versioning](https://semver.org/). Each version has the
same notes in English (`### What's new`) and Spanish (`### Novedades`): they are published as its GitHub release
notes, and the plugin shows the ones in your language. See [docs/RELEASING.md](docs/RELEASING.md).

## [Unreleased]

### What's new

- Optimize opens with a summary: your goal, how the game is doing, what you can do next and why, with the FPS measured in your sessions. "See the data"
  has where that comes from, how old it is, and what SweetSpot doesn't change in that game. If there's no reliable evidence, it says so.
- Optimize pressed right after closing a game applies its graphics. If the panel had been opened while the game was still closing, they were left for the next close, and
  the game opened once more with the old ones.
- An FPS target that has been saved stays, however long the game's data take to load. The slider could stay "saving" and Optimize disabled.
- An FPS target you chose on a console with a faster screen shows as the most this one can do, which is what SweetSpot already went by. The one you chose is kept. Before, Optimize
  could say that it had changed. And the panel says which refresh rate suits your FPS, and no longer promises that the screen will have it: a limit of yours, or one that's waiting, may leave it as it is.
- AI research is now an experimental option, off by default, in Advanced settings at the end of "Your games". It
  never turns on by itself (not even with the hidden switch of development builds): you turn it on after a notice of
  what is sent, to whom and what it costs, and you can turn it off at any time, which stops a research in progress.
  It runs only when you ask on one game, one at a time, with exactly what you saw would be sent: recognised graphics
  settings with numbers, on/off or known graphics options, never names, accounts, addresses, IDs or free text. Its proposal is checked and
  applied like any other. SweetSpot works the same without it.
- If the graphics values you set or captured yourself can't be read at that moment, or their file is damaged, Optimize no longer writes its own in their place, and changing one no longer loses the others. The list of settings says that it couldn't read them, instead of showing others, and a session closed without being able to read them is kept, but nothing is learned from it.
- Built-in profiles say where they come from (made and checked on a test device), and none of them claims to have
  been checked on your console.
- When SweetSpot couldn't work out how a game is, or is still checking another target, it no longer shows it as "Applied", nor its limits as already
  there. A power or FPS limit that waits for the game to open says so in its row, and the average FPS only appear next to a target that has been checked.
- Settings that go together are only lowered or raised as one if all of them have the same value, so that going back leaves each as it was. And
  the first step down is only said to help, or not to, if nothing else that Optimize writes changed meanwhile.
- To check the first graphics change, SweetSpot uses the FPS it judged each session by. Before, with two readers, it could accept or undo the change depending on which one gave more samples.
- If SweetSpot's FPS reader fails, SweetSpot uses Power Control's reader when available. A malformed response no longer stops measurements for the rest of the session.
- If looking for a game's settings again, or ending the learning of its settings, fails, SweetSpot says so and its buttons can be used again.
- An in-game warning that arrives once you've closed that game or are in another one isn't shown, and pressing an old one no longer opens the panel on another game.
- When better graphics turn out to be too much, what SweetSpot raised goes back also if you have set another of those settings yourself
  meanwhile. Yours stays as you put it. And a setting that the game writes by itself is no longer offered to be raised.
- The package is checked before it is published: nothing private or from development, the settings-file index with
  its licence, and each profile with its origin.
- SweetSpot no longer mistakes a default, template or backup copy for your game's settings file, and when two copies
  of the same settings can't be told apart it changes neither.
- Applying and restoring settings is all or nothing: if anything fails (no permission, no space, a file that can't be
  written, the console stopping halfway) your files stay as they were, the next change puts back anything left
  halfway, and you see what went wrong.
- "Lower to N FPS", the priority and the FPS slider do nothing if Steam has just moved to another game and the menu still shows the one before. They
  changed the game you had left. What had already been sent still ends, for its own game.
- SweetSpot only changes a game's graphics with a checked profile, your own capture, values it works out for that game or an AI
  proposal you asked for. Before, a profile's file could say it was one of those, and it was believed.
- After picking another priority or FPS target, Optimize waits until SweetSpot has checked it. For a moment it could still be pressed with
  what was left to do for the one before.
- When two of a game's settings paths lead to the same file (a linked folder or file), SweetSpot changes nothing and tells you why. Before, one
  change could undo the other, or a link could be replaced.
- When SweetSpot can't work out how a game is and its last look found nothing left to change, "Your games" and the button on the game's page say "Not checked".
  They said "Applied · not checked", also with nothing applied or with its limits still waiting. The list no longer says "0 settings to change" either.
- If a game's settings file is a link, it stays one: SweetSpot writes the file it leads to, and Restore goes back to it. If the link
  leads elsewhere since the copy was made, or nowhere, nothing is touched and the copy is kept.
- If writing the graphics is cut short and can't be undone, the game stays as "Incomplete" until that file is known to be right: also if
  SweetSpot finds out as it starts, or if you then apply another priority that doesn't touch it. The copy
  from before isn't deleted meanwhile, so that Restore can go back to it.
- With a game closed and Steam back at Home, the menu still open on that game now shows what you've just changed. It went back to what it showed before,
  or kept loading for ever if the game was closed too soon.
- After a game update, whether lowering the graphics helps is checked again as you play the new version. What was learned stays, to start from.
- While it writes a game's settings, SweetSpot never uses, follows or removes a temporary file that isn't its own.
- If an older SweetSpot process is still running next to a new one, one no longer undoes what the other is
  writing with Optimize or Restore: a change could be said to be applied and be lost, with no copy.
- If a game's folder leads somewhere else, SweetSpot no longer takes it for the same one just because its settings match: it changes nothing,
  keeps the copy and tells you why. If you moved the game to another drive, open it from Steam once first.
- In Unreal games that keep each quality group twice, what you set by hand in the second place stays: what SweetSpot learns no longer
  changes it.
- After updating, a settings file an earlier version picked from a backup or template folder is checked again and
  set aside, so SweetSpot writes your game's real file and leaves the copy alone.
- If an older SweetSpot process is still running next to a new one, what one learns of a game is no longer lost, nor left as another game's.
- What each game was measured to draw is no longer lost for all of them if SweetSpot stops, or there's no space, right as it's saved.
- A game's panel opens even if something damaged was left in what SweetSpot had learned of it: that isn't used, and the rest is.
- What SweetSpot learns from a game session only counts for the recommendation you were playing with when it started. If that changes meanwhile, or it can't be known after SweetSpot restarts with the game open, that session is
  recorded but doesn't change what's recommended.
- If two SweetSpot processes are left running at once, a game's changes are no longer lost when both save at the same time (FPS target, limits or an Optimize that waits), nor do they end up in another game. Both have to be of this version.
- If two SweetSpot processes are left running at once, a game session is no longer lost when both save one at the same time, nor does it end up in another game. Both have to be of this version.
- If a game resets a setting only once, SweetSpot no longer stops writing it because two of its processes, or two looks after a single Optimize, saw the same reset. And checking a game as it's closed no longer undoes what a Restore or another Optimize wrote meanwhile.
- If a shortcut starts opening another game while SweetSpot looks at the one you opened or closed, its notices are no longer shown under the other game's name. What was measured or learned is kept. And a notice meant to be shown once no longer comes back when two games open or close at the same time.
- Pressing a notice that leads to a game's page no longer opens the panel on another game.
- Picking a game in "Your games" no longer opens the panel on another game.
- If you press two notices before the panel opens, only the last valid notice can open it.
- What an AI research would send is no longer shown over another game if you leave while it's being prepared.
- SweetSpot discards the AI research preview if it detects that you closed the menu while the preview was loading.
- A shortcut that opens another game for a moment while SweetSpot reads it is noticed also when the two changes leave Steam's file with the same date.
- Each game now shows what SweetSpot can do with it (graphics, power limit, FPS limit, measuring), why something
  isn't available and what unlocks it. A game is no longer called "Optimized" just because nothing was left to do:
  until its performance is checked it says "Applied · not checked", and a new game says "Not optimized yet".
  A change that waits for the game to open or close, or for Steam to confirm it, says "Application pending" and
  when it will happen, instead of counting as applied.
- When you change the priority, or a game's settings are read again, a late answer no longer brings back the list of
  settings left as they are, or how learning the game was going, from before.
- Optimize offers only what can be applied now, is named after it ("Apply power and FPS"), and afterwards says what
  was applied and what wasn't. A part that couldn't be applied stays shown until it is.
- The panel, the game list, the label on the game's page and the notice when a game opens always show the same state.
- "Your games" counts as optimized only the games that say so, and the label on a game's page never shows the state of the game you were at before,
  nor of the one a shortcut opened before if you change it while SweetSpot looks at it. The notice when a game opens no longer waits for Power Control if it doesn't answer.
- If a game's data are read twice in a row, or you go to another game and back, a late answer from the first read no
  longer puts older power, battery or session data back in the panel.
- The Quality priority is called Quality everywhere (it was "Image" in places).
- If "Your games" can't be read, it says so and lets you try again. It looked as if there were none. If it takes long, it says so too, and after a minute you can ask for it again, instead of
  waiting for ever with nothing to press. Whatever comes first is shown, however long it takes.
- When you change the priority with the settings editor open, the other priority's settings can no longer stay in it,
  nor can a change made on them be saved.
- If the settings editor can't read a game's settings, it says so and lets you try again, instead of waiting for ever. And if a change can't be saved,
  it tells you if you're still on the same view, and shows what is really saved.
- Sessions are kept even when the console doesn't report the processor's power use: their FPS still counts in
  Measure, and no watts or hours are shown for them instead of "0 W".
- The hours of battery are told as what they are: an estimate for a full charge, from the whole console's average draw with the game open
  and unplugged, and what that average puts together is said. They aren't what you have left, nor measured. Without that data, no hours are shown.
- SweetSpot no longer suggests saving power when a game nearly reached its FPS target (55 of 60): only once it
  reaches it.
- Battery use counts as measured only for a session played unplugged from start to end.
- The low battery warning also shows at 0 % if the time left can be estimated. Invalid readings no longer give warnings.
- If a game falls short while you play, the panel says what the latest readings averaged when it was noticed, and offers the lower target as one to try, without promising that it will run steady or use less power.
- The high temperature warning only shows after several high readings in a row. A failed reading, a missing one or the console going to sleep starts the count again.
- Measure counts every session at the priority and FPS target it was played at, also for games without a profile,
  with nothing editable, or shortcuts; a session whose priority changed mid-game counts at neither.
- A session played with a different FPS limit for a while (from Steam too), or plugged in for part of it, is no
  longer taken as a steady one to save power, even if everything was back as before by the end.
- Measure is rebuilt for the console's screen and the gamepad: a summary of your FPS against the target and the
  APU's power use (the processor and integrated graphics, not the whole console), how many sessions give FPS, watts
  and comparisons, the differences observed between sessions played at two power limits, and a compact history.
  A opens a session or a comparison: what it is good for, why not, and what to do so the next one counts. A valid
  measurement and reaching the target are told apart. Nothing in Measure changes your settings or recommends a change.
- A session whose FPS were read before SweetSpot could tell what it was played with, with another game open for one, no longer proves that its settings hold the target. It
  stays in Measure with its figures.
- Measure tells which power limits you've played have held your target, with the game as it's set up now. It says "lowest limit proven stable"
  only if the one right below fell short too; if not, it's the "lowest measured". It's only information: it changes and proposes nothing.
- Measure no longer calls a power limit the lowest measured if a lower one also held the target, nor says that none held it while your sessions don't agree.
- Measure can compare two power limits in the same game: you play the same scene twice, once at your limit and once
  at a lower one (one step below by default, or the one you choose), and it shows the difference in APU power use,
  FPS and low FPS as an observation, with its confidence. SweetSpot changes that game's limit only during the second
  session, asks for yours back when it ends, and never says it is back before Steam confirms it; if you change the
  limit yourself, your value stays. When it can't be put back you see your original value, the current one, a retry
  and how to set it yourself. Games whose power is controlled by Panel de Control (or whose Steam profile SweetSpot
  doesn't keep) can be compared too: you set the limit and SweetSpot only measures.
- Measure no longer shows low FPS that can't be compared: read by Power Control, by two readers, or in a minute that doesn't count. When two limits are compared, the minute
  after the console wakes up is left out of the FPS and the watts. Comparisons already finished keep their FPS and watts.
- Native Linux games are now recognised without a Proton prefix: SweetSpot looks for their settings in their install
  folder and in the folders with their exact name where Linux games keep them, never in the rest of your files.
- Games you added to Steam yourself are recognised by the program they open and their settings file, not by their ID or
  name: a built-in profile keeps working if the shortcut changes, and a different game with the same name never gets it.
- If you make a shortcut open another game, the copies, settings and sessions of the one before are put aside and never
  applied to the new one. They come back if the shortcut opens the first game again. If you change it just as a session
  is being learned from, what it taught isn't written in the new game either. The panel never mixes the two either: if it
  changes while it's being read, it's read again. And if the panel still shows the first one, its buttons and open
  dialogs do nothing to the new one: it stops, says what had already been saved, and loads the game there is now.
- With SweetSpot's own power control, the last limit you choose is always the one that stays, also if you change it just
  as the game opens or closes.
- Graphics waiting for a shortcut's game to close aren't lost any more if the drive was full just as the shortcut was
  changed: they're applied once there's room.
- The copy Restore goes back to is always of the game's own file: if its folder leads somewhere else while the copy's
  made, nothing is changed. What was left for when the game closes is tried again, and goes on waiting if it must.
- If a link takes a game's folder to another install, even for a moment, SweetSpot doesn't show, keep or write anything by
  the other one's settings.
- If a shortcut's launch options change in a way that may open another game, SweetSpot changes nothing, not even your
  choices for it, until you put them back or press "Search now" in the game's file details, which starts over with the current ones.
- SweetSpot leaves alone saved games, files reached through links that lead outside the game's folders, and folders
  that two installs of a game could share.
- "Learn this game" now opens and closes games you added to Steam yourself. Before, Steam ignored the request.
- Graphics left for when the game closes are also written if the game was open only a moment.
- A comparison of two power limits belongs to its game: if a shortcut opens another one, the comparison waits, and
  neither its result nor its limit reaches the other.
- Settings files named in the game's language (`ajustes.ini`, `Einstellungen.ini`, `設定.ini`) are found too. Copies,
  templates and saved games named in those languages are left alone.
- If a secondary piece of data can't be read, the panel shows the rest instead of waiting forever.
- A game now counts as holding its FPS target only if it's also smooth: SweetSpot looks at how many readings fall short
  and at the slowest half-seconds, not just the middle value. "Optimized" and "Goal not reached" now appear, after two
  sessions that agree, played with the settings and limits you have now.
- Fewer watts or better graphics are only suggested when the target held smoothly in two such sessions. If it stops
  holding afterwards, SweetSpot suggests going back, and doesn't offer that same change again until the game is updated. A
  suggestion you haven't applied yet is withdrawn if the game stops holding its target.
- Leaving the game for a moment and coming back no longer counts as if it had frozen when judging how smoothly it runs.
- Measure says "Target reached" only of sessions that held it smoothly. It counts apart the ones that weren't steady, and
  the ones it can't tell, as those from before this version.
- SweetSpot no longer blames the processor for a missed target: when it can't tell the cause, it says so.
- The first minutes of a session (menus and loading), the moment after waking the console and sessions where a limit
  changed no longer count when judging how a game runs. A session that ends too soon stays in the history only.
- Optimize says "applied" for the power limit only after checking it's really there. Until then it says it's waiting for
  confirmation.
- If you change the priority, the FPS target or a setting after pressing Optimize, what was still waiting for the game to
  open or close is no longer written. If you go back before then, it is.
- If something fails halfway, SweetSpot still tells you what was applied, what wasn't and what waits. Two quick presses
  count as one.
- What was measured is kept by how it was played: the game's version, console, screen, resolution when the game says it,
  charger, priority, exact FPS, limits and graphics. Changing any of them starts measuring that way, going back finds what
  was measured, and playing at another priority no longer pushes it out. Earlier sessions stay as history: an "Optimized"
  game says "Applied · not checked" until it's played twice more. A game whose resolution can't be read stays that way.
- Learning is kept apart for each exact FPS target, screen, resolution and charger. Where nothing was learned yet you see
  that it starts from an estimate. Docking or plugging in never changes your settings by itself.
- A value you set by hand after SweetSpot had learned that setting is now the one applied.
- A damaged history or learning file is kept aside and never written over.
- The power limit you see is exactly the one Optimize writes: it's decided in one place, also when the panel hasn't been
  opened. A limit you set yourself, in Panel de Control or on Steam's slider, is never changed: SweetSpot says what it would
  use. **A limit a game already had in Panel de Control or in its own Steam profile counts as yours**, also if an earlier
  SweetSpot left it: remove it there to have SweetSpot set it again. With a general power limit in Steam, Steam copies it
  into each game's profile and it can't be told from one of yours: that game's power is left alone until you remove it in
  its profile. Its FPS limit and graphics aren't affected.
- Panel de Control's suggestion to lower the watts is shown and no longer applied by itself, as nobody checked it. Results
  of the old lab are only a starting estimate.
- With Automatic FPS, a game you haven't optimized yet starts at its reference's FPS when SweetSpot brings one for your console
  (45 in Quality instead of 60, for example). Games you already use keep their target and their limits.
- The starting watts go with the FPS of their reference. For other FPS they're an estimate, and it says where it comes from. On a
  console I don't know, I don't propose watts without data of its own.
- If you ask for more FPS than a priority's graphics give, and a lighter one was measured at those FPS on your same console, I start
  from its graphics and its watts, and say so. Your priority, your own settings and what you already use don't change.
- Frame generation no longer counts as the game's performance: with it on, or when I don't know whether it is, you see the FPS
  measured but the target isn't taken as checked.
- In Unreal games, the internal resolution has its own row in the graphics table and counts: before, it was written but not shown
  nor compared. A game that looked optimized may have it still to apply.
- The resolution row compares each width and each height: before, it could say nothing changed when one of them did, or take
  1080×1920 for 1920×1080.
- The graphics table shows every value of a setting the game keeps in several places when they aren't the same, instead of only
  the first one.
- The notice that a game's FPS dropped after an update only compares sessions played alike: same console, screen, resolution, graphics and power
  limit. In sessions recorded from now on, if any of them isn't known there's no notice.
- A settings file with a number too big to be one (`1e999`, `inf`) no longer stops SweetSpot from reading that game's
  graphics: it's taken for a value it doesn't know.
- A game whose settings are in a format this version doesn't know (from another version, or a profile made by hand) no longer
  stops being measured when you open it, nor looks ready to optimize. SweetSpot writes nothing in it, and its measurements, FPS
  and watts go on as usual.
- When a game is updated, the panel no longer shows, as if it were today's, the notice that lowering the graphics didn't help in the version
  before, nor, until you play the new one, the one that it can't reach its target.
- When Optimize applies the graphics with the game closed, an earlier Optimize no longer stays waiting: it could be
  applied later, over whatever you had changed since. If another one is queued meanwhile, or SweetSpot can't tell
  for sure what was waiting, it changes nothing and asks you to try again. If the graphics are already as
  recommended, the one waiting is dropped, whatever its priority, with nothing written and no extra copy.
- "See the diagnosis", at the end of "Your games": a summary of what SweetSpot can do with your games and what it has
  measured, made of counts and middle values, with no game names, paths nor accounts. It's only shown on your screen: it isn't kept nor sent.
  If a shortcut may open another game by now, its data are left out. At its end, "Copy the diagnosis" puts that very text in the clipboard, in place of what's there: only if you press it.
- "Restore my original options" only says it's done once Steam has them, and the copy is kept until then. If it can't be told which launch options
  are yours, or they have just changed, nothing is changed and it says so. Applying the recommended ones is also said to be done only once Steam has them, and
  while a change can't be confirmed no other is made over it.
- When a game's data can't be loaded, or don't come in 15 seconds, it says so and lets you try again, instead of waiting for ever. There and in Measure, "Try again" stays while it tries, and
  can be pressed again if that fails.
- Measure shows your sessions, their comparisons and the comparison of two power limits also when they're slow to load: it no longer asks for them again before they come. If they take
  too long, it says so and lets you try again; the last sessions and comparisons stay meanwhile.
- The warning that a game is running under its FPS target only goes by readings in a row. After the console had slept, or you had been out of the game, a single low one could
  set it off together with those from before. Nor does it mix those from before you change the target or the FPS limit with the ones after. And what it offered
  for a target doesn't come back if you change it and then return to it.
- If you move the FPS limit in Steam while playing, in a profile that SweetSpot doesn't keep, that session no longer counts as played at a single limit: it's listed, and nothing is
  concluded from it. Nor does it warn that a game runs under its target when it's at the limit you've just set.
- A recommendation that had stopped changing isn't looked at again for a single session whose power limit isn't known. It could change after that with nothing wrong.

### Novedades

- Optimizar empieza con un resumen: tu objetivo, cómo va el juego, qué puedes hacer ahora y por qué, con los FPS medidos en tus partidas. En «Ver los
  datos» está de dónde sale, de cuándo es y qué no cambia SweetSpot en ese juego. Si no hay pruebas fiables, lo dice.
- Optimizar justo después de cerrar un juego aplica sus gráficos. Si el panel se había abierto mientras el juego aún se cerraba, quedaban para el cierre siguiente y el
  juego se abría otra vez con los de antes.
- Un objetivo de FPS ya guardado se mantiene aunque los datos del juego tarden en cargar. El control podía quedarse «guardando» y Optimizar, desactivado.
- Un objetivo de FPS que elegiste en una consola con una pantalla más rápida se muestra como el máximo de esta, que es con el que SweetSpot ya contaba. El que elegiste se conserva.
  Antes, Optimizar podía decir que había cambiado. Y el panel dice qué Hz van bien con tus FPS, y ya no asegura que la pantalla vaya a usarlos: un límite tuyo, o uno en espera, puede dejarla como está.
- La investigación con IA es ahora una opción experimental, desactivada de serie, en Ajustes avanzados al final de
  «Tus juegos». Nunca se activa sola (tampoco con el interruptor oculto de las versiones de desarrollo): la
  activas tras un aviso de qué se envía, a quién y qué cuesta, y puedes desactivarla cuando quieras, lo que detiene una
  investigación en curso. Solo se ejecuta cuando la pides en un juego, de una en una, con exactamente lo que viste que
  se enviaría: ajustes gráficos reconocidos con números, sí/no u opciones gráficas conocidas, nunca nombres, cuentas,
  direcciones, identificadores ni texto libre. Su propuesta se comprueba y se aplica como cualquier otra. SweetSpot funciona igual sin ella.
- Si en ese momento no se pueden leer los valores gráficos que pusiste o capturaste tú, o su archivo está dañado, Optimizar ya no escribe los suyos en su lugar, y cambiar uno ya no pierde los demás. La lista de ajustes dice que no ha podido leerlos, en vez de mostrar otros, y una sesión que se cierra sin poder leerlos se guarda, pero no se aprende de ella.
- Los perfiles incluidos dicen de dónde vienen (hechos y comprobados en una consola de pruebas), y ninguno afirma
  haberse comprobado en tu consola.
- Cuando SweetSpot no ha podido averiguar cómo está un juego, o aún está comprobando otro objetivo, ya no lo da por «Aplicado» ni sus límites por
  puestos. Un límite de potencia o de FPS que espera a que se abra el juego lo dice en su fila, y los FPS de media solo salen junto a un objetivo ya comprobado.
- Los ajustes que van juntos solo bajan o suben a la vez si todos tienen el mismo valor, para que al volver atrás cada uno quede como estaba. Y
  solo se dice que la primera bajada ayudó, o que no, si mientras tanto no cambió nada más de lo que escribe Optimizar.
- Para comprobar el primer ajuste gráfico, SweetSpot usa los FPS con los que evaluó cada partida. Si había dos lectores, antes podía aceptar o deshacer el ajuste según cuál aportara más
  muestras.
- Si el lector de FPS de SweetSpot falla, se usa el de Panel de Control cuando está disponible, y una respuesta incorrecta ya no detiene las mediciones de la sesión.
- Si falla volver a detectar los ajustes de un juego o terminar de aprenderlos, SweetSpot lo dice y sus botones vuelven a poder usarse.
- Un aviso durante la partida que llega cuando ya has cerrado ese juego o estás en otro no se muestra, y pulsar uno antiguo ya no abre el panel en otro juego.
- Cuando unos gráficos mejores resultan ser demasiado, lo que subió SweetSpot vuelve atrás también si mientras tanto has fijado tú otro de esos
  ajustes. El tuyo se queda como lo pusiste. Y ya no se ofrece subir un ajuste que el juego escribe por su cuenta.
- El paquete se revisa antes de publicarlo: nada privado ni de desarrollo, el índice de archivos de ajustes con su
  licencia y cada perfil con su procedencia.
- SweetSpot ya no confunde una copia por defecto, una plantilla o una copia de seguridad con el archivo de ajustes de
  tu juego, y si no puede distinguir dos copias de los mismos ajustes no toca ninguna.
- Aplicar y restaurar ajustes es todo o nada: si algo falla (sin permiso, sin espacio, un archivo que no se puede
  escribir, la consola que se apaga a medias) tus archivos quedan como estaban, el siguiente cambio deshace lo que
  quedara a medias y ves qué ha fallado.
- «Bajar a N FPS», la prioridad y el control de FPS no hacen nada si Steam acaba de pasar a otro juego y el menú aún muestra el anterior. Cambiaban el juego
  que habías dejado. Lo que ya se había enviado termina igualmente, para su propio juego.
- SweetSpot solo cambia los gráficos de un juego con un perfil comprobado, una captura tuya, valores que calcula para ese juego o una
  propuesta de la IA que pediste. Antes, el archivo de un perfil podía decir que era uno de esos, y se le creía.
- Al elegir otra prioridad u otro objetivo de FPS, Optimizar espera a que SweetSpot lo haya comprobado. Por un momento aún se podía pulsar con
  lo que quedaba por hacer para el anterior.
- Si dos rutas de ajustes de un juego llevan al mismo archivo (una carpeta o un archivo enlazado), SweetSpot no cambia nada y te
  dice por qué. Antes un cambio podía deshacer el otro, o sustituirse el enlace.
- Cuando SweetSpot no puede averiguar cómo está un juego y la última vez no quedaba nada por cambiar, «Tus juegos» y el botón de su página dicen «Sin revisar».
  Decían «Aplicado · sin comprobar», también sin nada aplicado o con sus límites aún en espera. La lista tampoco dice ya «0 ajustes por cambiar».
- Si el archivo de ajustes de un juego es un enlace, lo sigue siendo: SweetSpot escribe en el archivo al que lleva y Restaurar vuelve a él.
  Si desde la copia el enlace lleva a otro sitio, o a ninguno, no se toca nada y la copia se conserva.
- Si una escritura de los gráficos se corta y no se puede deshacer, el juego sigue como «Aplicación incompleta» hasta
  saber que ese archivo está bien: también si SweetSpot lo descubre al arrancar, o si después aplicas otra prioridad que no lo toca.
  Mientras tanto no se borra la copia de antes, para que Restaurar pueda volver a ella.
- Con un juego cerrado y Steam de vuelta en Inicio, el menú que sigue abierto en ese juego ya muestra lo que acabas de cambiar. Volvía a lo de antes, o se
  quedaba cargando para siempre si el juego se cerraba demasiado pronto.
- Tras una actualización del juego se vuelve a comprobar, al jugar a la nueva versión, si bajar los gráficos ayuda. Los valores aprendidos se
  mantienen como punto de partida.
- Al escribir los ajustes de un juego, SweetSpot nunca usa, sigue ni borra un archivo temporal que no sea suyo.
- Si un proceso anterior de SweetSpot sigue abierto junto a uno nuevo, uno ya no deshace lo que el otro está
  escribiendo al optimizar o restaurar: un cambio podía darse por aplicado y perderse, sin copia.
- Si la carpeta de un juego lleva a otro sitio, SweetSpot ya no la da por la misma solo porque sus ajustes coincidan: no cambia nada, conserva
  la copia y te dice por qué. Si has movido el juego a otra unidad, ábrelo antes una vez desde Steam.
- En los juegos de Unreal que guardan cada grupo de calidad en dos sitios, lo que fijas a mano en el segundo se queda: lo que SweetSpot
  aprende ya no lo cambia.
- Tras actualizar, si una versión anterior eligió un archivo de una carpeta de copias o plantillas, se revisa otra vez
  y se aparta: SweetSpot escribe el archivo real de tu juego y deja la copia intacta.
- Si un proceso anterior de SweetSpot sigue abierto junto a uno nuevo, lo que uno aprende de un juego ya no se pierde ni acaba en otro juego.
- El consumo medido de tus juegos ya no se pierde para todos si SweetSpot se detiene, o falta espacio, justo al guardarlo.
- El panel de un juego se abre aunque haya algo dañado en lo que SweetSpot había aprendido de él: eso no se usa, y lo demás sí.
- Lo que SweetSpot aprende de una partida solo cuenta para la recomendación que tenías al empezarla. Si cambia mientras juegas, o no se puede saber porque SweetSpot se reinició con el juego abierto, esa partida se
  guarda, pero no cambia lo recomendado.
- Si quedan dos procesos de SweetSpot en marcha a la vez, ya no se pierden cambios de un juego cuando los dos guardan al mismo tiempo (objetivo de FPS, límites o un Optimizar en espera), ni acaban en otro juego. Los dos tienen que ser de esta versión.
- Si quedan dos procesos de SweetSpot en marcha a la vez, ya no se pierde una sesión de juego cuando los dos guardan una al mismo tiempo, ni acaba en otro juego. Los dos tienen que ser de esta versión.
- Si un juego cambia un ajuste una sola vez, SweetSpot ya no deja de escribirlo porque dos de sus procesos, o dos revisiones tras un único Optimizar, vieran el mismo cambio. Y revisar un juego al cerrarlo ya no deshace lo que un Restaurar u otro Optimizar escribió entretanto.
- Si un acceso directo pasa a abrir otro juego mientras SweetSpot revisa el que has abierto o cerrado, sus avisos ya no salen con el nombre del otro. Lo medido o aprendido se conserva. Y un aviso que solo debe salir una vez ya no vuelve a salir cuando dos juegos se abren o se cierran a la vez.
- Al pulsar un aviso que lleva a la ficha de un juego, SweetSpot ya no abre el panel de otro juego.
- Al elegir un juego en «Tus juegos», SweetSpot ya no abre el panel de otro juego.
- Si pulsas dos avisos seguidos antes de que se abra el panel, solo el último aviso válido puede abrirlo.
- Lo que enviaría una investigación con IA ya no se muestra sobre otro juego si te vas mientras se prepara.
- SweetSpot descarta la vista previa de la investigación con IA si detecta que has cerrado el menú mientras se prepara.
- Si un acceso directo abre otro juego por un momento mientras SweetSpot lo lee, se nota también cuando los dos cambios dejan el archivo de Steam con la misma fecha.
- Cada juego muestra ahora lo que SweetSpot puede hacer con él (gráficos, límite de potencia, límite de FPS, medir),
  por qué algo no está disponible y qué lo desbloquea. Un juego ya no sale «Optimizado» solo porque no quede nada
  pendiente: hasta comprobar su rendimiento dice «Aplicado · sin comprobar», y un juego nuevo dice «Sin optimizar».
  Un cambio que espera a que abras o cierres el juego, o a que Steam lo confirme, dice «Aplicación pendiente» y
  cuándo se hará, en vez de contar como aplicado.
- Al cambiar de prioridad, o al volver a leer los ajustes de un juego, una respuesta tardía ya no trae de vuelta la lista
  de ajustes que se dejan como están, ni el estado de «aprender el juego», de antes.
- Optimizar ofrece solo lo que se puede aplicar ahora, se llama como lo que hace («Aplicar potencia y FPS») y después
  dice qué se aplicó y qué no. Lo que no se pudo aplicar sigue a la vista hasta que se aplique.
- El panel, la lista de juegos, la etiqueta de la página del juego y el aviso al abrirlo dicen siempre el mismo estado.
- «Tus juegos» cuenta como optimizados solo los juegos que lo dicen, y la etiqueta de la página de un juego nunca muestra el estado del que mirabas
  antes, ni del que abría antes un acceso directo si lo cambias mientras SweetSpot lo mira. El aviso al abrir un juego ya no espera a Panel de Control si no responde.
- Si los datos de un juego se leen dos veces seguidas, o pasas a otro juego y vuelves, una respuesta tardía de la
  primera lectura ya no devuelve al panel datos anteriores de potencia, batería o sesiones.
- La prioridad Calidad se llama Calidad en todas partes (en algunos sitios ponía «Imagen»).
- Si no se puede leer «Tus juegos», lo dice y te deja reintentarlo. Parecía que no había ninguno. Si tarda mucho, también lo dice, y al cabo de un minuto puedes volver a pedirla, en vez de
  esperar para siempre sin nada que pulsar. Se muestra la primera que llegue, tarde lo que tarde.
- Al cambiar de prioridad con el editor de ajustes abierto, ya no pueden quedar en él los de la otra prioridad, ni
  guardarse un cambio hecho sobre ellos.
- Si el editor de ajustes no puede leer los de un juego, lo dice y te deja reintentarlo, en vez de quedarse esperando para siempre. Y si un cambio no se
  puede guardar, te avisa si sigues en la misma vista y muestra lo que hay guardado de verdad.
- Las partidas se guardan aunque la consola no informe del consumo del procesador: sus FPS siguen contando en Medir,
  y en vez de «0 W» no se muestran vatios ni horas.
- Las horas de batería se cuentan como lo que son: una estimación con la carga completa, a partir del consumo medio de toda la consola con el
  juego abierto y sin enchufar, y se explica qué junta esa media. No son las que te quedan ni están medidas. Sin esos datos, no se muestran horas.
- SweetSpot ya no propone ahorrar potencia cuando un juego casi alcanza su objetivo de FPS (55 de 60): solo cuando lo
  alcanza.
- El consumo de batería solo cuenta como medido en partidas jugadas sin enchufar de principio a fin.
- El aviso de batería baja también aparece al 0 % si se puede estimar el tiempo restante. Las lecturas inválidas ya no generan avisos.
- Si un juego se queda corto mientras juegas, el panel dice la media de las últimas lecturas al detectarlo y ofrece el objetivo más bajo como prueba, sin prometer que irá estable ni que gastará menos.
- El aviso de temperatura alta solo sale tras varias lecturas altas seguidas. Si una lectura falla, falta alguna o la consola se suspende, la cuenta empieza de nuevo.
- Medir cuenta cada partida en la prioridad y el objetivo de FPS con que se jugó, también en juegos sin perfil, sin
  ajustes editables o accesos directos; una partida cuya prioridad cambió a mitad no cuenta en ninguna.
- Una partida jugada un rato con otro límite de FPS (también desde Steam), o enchufada durante una parte, ya no se
  toma como estable para ahorrar potencia, aunque al final todo volviera a estar como al principio.
- Medir se ha rehecho para la pantalla de la consola y el mando: un resumen de tus FPS frente al objetivo y del
  consumo de la APU (el procesador y los gráficos integrados, no toda la consola), cuántas partidas aportan FPS,
  vatios y comparaciones, las diferencias observadas entre partidas jugadas con dos límites de potencia y un historial
  compacto. Con A abres una partida o una comparación: para qué sirve, por qué no y qué hacer para que la próxima
  cuente. Una medida válida y alcanzar el objetivo se distinguen. Nada en Medir cambia tus ajustes ni recomienda cambios.
- Una partida con FPS leídos antes de que SweetSpot supiera con qué ajustes se jugaba, por ejemplo con otro juego abierto, ya no prueba que sus ajustes mantengan el
  objetivo. Sigue en Medir con sus cifras.
- Medir te dice qué límites de potencia de los que has jugado han mantenido tu objetivo, con el juego como está ahora. Solo dice «menor límite
  estable probado» si el de justo debajo también se quedó corto; si no, es el «menor límite medido». Es solo información: no cambia ni propone nada.
- Medir ya no llama «menor límite medido» a uno si otro más bajo también mantuvo el objetivo, ni dice que ninguno lo mantuvo cuando tus partidas no coinciden.
- Medir puede comparar dos límites de potencia en un mismo juego: juegas dos veces la misma escena, una con tu límite y
  otra con uno más bajo (un paso menos por defecto, o el que elijas), y te enseña la diferencia de consumo de la APU,
  FPS y FPS bajos como una observación, con su confianza. SweetSpot solo cambia el límite de ese juego durante la
  segunda partida, pide volver al tuyo al terminar y nunca dice que ha vuelto antes de que Steam lo confirme; si
  cambias tú el límite, se queda tu valor. Si no puede devolverlo ves tu valor original, el actual, un reintento y
  cómo ponerlo tú. Los juegos cuya potencia controla Panel de Control (o cuyo perfil de Steam no gestiona SweetSpot)
  también se pueden comparar: tú pones el límite y SweetSpot solo mide.
- Medir ya no muestra unos FPS bajos que no se pueden comparar: leídos por Panel de Control, por dos lectores, o de un minuto que no cuenta. Al comparar dos límites, el minuto
  que sigue a despertar la consola queda fuera de los FPS y de los vatios. Las comparaciones ya terminadas conservan sus FPS y sus vatios.
- Los juegos nativos de Linux se reconocen sin prefijo de Proton: SweetSpot busca sus ajustes en su carpeta de
  instalación y en las carpetas con su nombre exacto donde los guardan los juegos de Linux, nunca en el resto de tus archivos.
- Los juegos que añadiste tú a Steam se reconocen por el programa que abren y su archivo de ajustes, no por su ID ni su
  nombre: un perfil incluido sigue sirviendo si cambia el acceso directo, y otro juego que se llame igual nunca lo recibe.
- Si haces que un acceso directo abra otro juego, las copias, ajustes y partidas del anterior se guardan aparte y nunca
  se aplican al nuevo. Vuelven si el acceso directo abre otra vez el primero. Si lo cambias justo mientras se aprende
  de una partida, lo aprendido tampoco se escribe en el juego nuevo. El panel tampoco mezcla los dos: si cambia mientras
  se lee, se lee otra vez. Y si sigue mostrando el primero, sus botones y las ventanas abiertas no le hacen nada al
  nuevo: se detiene, dice qué se había guardado ya y carga el juego que hay ahora.
- Con el control de potencia propio de SweetSpot, siempre queda el último límite que eliges, también si lo cambias justo
  al abrir o cerrar el juego.
- Los gráficos que esperan a que se cierre el juego de un acceso directo ya no se pierden si el disco estaba lleno justo
  al cambiarlo: se aplican cuando vuelve a haber sitio.
- La copia a la que vuelve Restaurar es siempre del archivo del propio juego: si su carpeta lleva a otro sitio mientras se
  hace la copia, no se cambia nada. Lo que quedó para cuando se cierre el juego se reintenta y, si hace
  falta, sigue en espera.
- Si un enlace lleva la carpeta de un juego a otra instalación, aunque sea un momento, SweetSpot no muestra, guarda ni
  escribe nada según los ajustes de la otra.
- Si las opciones de lanzamiento de un acceso directo cambian de forma que podrían abrir otro juego, SweetSpot no
  modifica nada, ni lo que tenías elegido, hasta que las devuelvas o pulses «Buscar ahora» en los detalles de su archivo, que empieza de nuevo con las actuales.
- SweetSpot no toca partidas guardadas, archivos a los que se llega por enlaces que salen de las carpetas del juego, ni
  carpetas que podrían compartir dos instalaciones de un juego.
- «Aprender este juego» ya abre y cierra los juegos que añadiste tú a Steam. Antes, Steam ignoraba la petición.
- Los gráficos que quedaban para el cierre del juego se escriben también si el juego estuvo abierto solo un momento.
- Una comparación de dos límites de potencia pertenece a su juego: si un acceso directo abre otro, la comparación
  espera, y ni su resultado ni su límite llegan al otro.
- También se encuentran los archivos de ajustes con nombre en el idioma del juego (`ajustes.ini`, `Einstellungen.ini`,
  `設定.ini`). Las copias, plantillas y partidas guardadas con nombre en esos idiomas no se tocan.
- Si un dato secundario no se puede leer, el panel muestra el resto en vez de quedarse esperando.
- Ahora un juego cumple su objetivo de FPS solo si además va fluido: SweetSpot mira cuántas lecturas se quedan cortas y
  los medios segundos más lentos, no solo el valor central. «Optimizado» y «Objetivo no alcanzado» aparecen ya, tras
  dos partidas que coinciden, jugadas con los ajustes y límites que tienes ahora.
- Bajar vatios o subir gráficos solo se propone si el objetivo se mantuvo con fluidez en dos partidas así. Si después
  deja de cumplirse, SweetSpot propone volver atrás y no ofrece ese mismo cambio hasta que el juego se actualice. Una
  propuesta que aún no aplicaste se retira si el juego deja de cumplir su objetivo.
- Salir un momento del juego y volver ya no cuenta como si se hubiera congelado al juzgar con qué fluidez va.
- Medir dice «Objetivo alcanzado» solo de las partidas que lo mantuvieron con fluidez. Cuenta aparte las que no fueron
  estables y las que no se pueden saber, como las anteriores a esta versión.
- SweetSpot ya no culpa al procesador cuando no se alcanza el objetivo: si no puede saber la causa, lo dice.
- Los primeros minutos de una partida (menús y carga), el momento tras despertar la consola y las partidas en que
  cambió un límite ya no cuentan para juzgar cómo va un juego. Una partida que acaba demasiado pronto queda solo en el
  historial.
- Optimizar dice que el límite de potencia está aplicado solo tras comprobar que lo está. Hasta entonces dice que espera
  confirmación.
- Si cambias la prioridad, el objetivo de FPS o un ajuste después de pulsar Optimizar, lo que aún esperaba a que se
  abriera o cerrara el juego ya no se escribe. Si vuelves atrás antes, sí.
- Si algo falla a medias, SweetSpot te dice igualmente qué se aplicó, qué no y qué espera. Dos pulsaciones seguidas
  cuentan como una.
- Lo medido se guarda según cómo se jugó: versión del juego, consola, pantalla, resolución cuando el juego la dice,
  cargador, prioridad, FPS exactos, límites y gráficos. Si cambia algo se mide de nuevo, al volver atrás se recupera lo
  medido, y jugar con otra prioridad ya no lo borra. Las partidas anteriores quedan como historial: un juego «Optimizado»
  pasa a «Aplicado · sin comprobar» hasta jugarlo dos veces más. Si no se puede leer su resolución, se queda así.
- Lo aprendido va separado por FPS exactos, pantalla, resolución y cargador. Donde aún no se ha aprendido nada verás que
  se parte de una estimación. Conectar la tele o el cargador nunca cambia tus ajustes por sí solo.
- Un valor que pongas a mano después de que SweetSpot aprendiera ese ajuste es ahora el que se aplica.
- Un archivo de historial o de aprendizaje dañado se aparta entero y nunca se escribe encima.
- El límite de potencia que ves es exactamente el que escribe Optimizar: se decide en un solo sitio, también si no has
  abierto el panel. Un límite que pongas tú, en Panel de Control o en el control de Steam, no se cambia nunca: SweetSpot dice
  cuál usaría. **El límite que un juego ya tuviera en Panel de Control o en su propio perfil de Steam cuenta como tuyo**,
  aunque lo dejara un SweetSpot anterior: quítalo allí para que lo vuelva a poner SweetSpot. Con un límite de potencia general en Steam, Steam lo copia
  en el perfil de cada juego y no se distingue de uno tuyo: la potencia de ese juego no se toca hasta que lo quites en su
  perfil. Su límite de FPS y sus gráficos siguen igual.
- La sugerencia de Panel de Control de bajar vatios se muestra y ya no se aplica sola, porque nadie la ha comprobado. Los
  resultados del laboratorio antiguo son solo una estimación de partida.
- Con FPS automáticos, un juego que aún no hayas optimizado empieza por los FPS de su referencia si SweetSpot la trae para tu
  consola (por ejemplo, 45 en Calidad en lugar de 60). Los juegos que ya usas conservan su objetivo y sus límites.
- Los vatios de partida corresponden a los FPS de su referencia. Para otros FPS son una estimación, y te digo de dónde sale. En
  una consola que no conozco no propongo vatios sin datos suyos.
- Si pides más FPS de los que dan los gráficos de una prioridad y otra más ligera se midió a esos FPS en tu misma consola, parto de
  sus gráficos y sus vatios, y te lo digo. Tu prioridad, tus ajustes y lo que ya usas no cambian.
- La generación de fotogramas ya no cuenta como rendimiento del juego: con ella activada, o si no sé si lo está, ves los FPS medidos
  pero no doy el objetivo por comprobado.
- En juegos de Unreal, la resolución interna tiene su propia fila en la tabla de gráficos y cuenta: antes se escribía sin enseñarla
  ni compararla. Un juego que parecía optimizado puede tenerla aún por aplicar.
- La fila de resolución compara cada ancho y cada alto: antes podía decir que no cambiaba nada cuando sí, o tomar 1080×1920 por
  1920×1080.
- La tabla de gráficos enseña todos los valores de un ajuste que el juego guarda en varios sitios cuando no son iguales, en lugar
  de solo el primero.
- El aviso de que los FPS de un juego bajaron tras una actualización solo compara sesiones jugadas igual: misma consola, pantalla, resolución,
  gráficos y límite de potencia. En las sesiones que se graben a partir de ahora, si alguno no se conoce no hay aviso.
- Un archivo de ajustes con un número demasiado grande para serlo (`1e999`, `inf`) ya no impide a SweetSpot leer los
  gráficos de ese juego: lo toma por un valor que no conoce.
- Un juego con los ajustes en un formato que esta versión no conoce (de otra versión, o de un perfil hecho a mano) ya no deja de
  medirse al abrirlo ni aparece como listo para optimizar. SweetSpot no escribe nada en él, y sus mediciones, FPS y vatios
  siguen como siempre.
- Cuando un juego se actualiza, el panel ya no muestra como actual el aviso de que bajar los gráficos no ayudó en la versión anterior ni,
  hasta que juegues a la nueva, el de que no llega a su objetivo.
- Cuando Optimizar aplica los gráficos con el juego cerrado, ya no queda en espera un Optimizar anterior: antes podía
  aplicarse más tarde, encima de lo que hubieras cambiado después. Si entretanto se pone otro en espera, o SweetSpot no
  puede saber con seguridad qué había, no cambia nada y te pide que lo intentes de nuevo. Si los gráficos ya
  están como se recomienda, el que esperaba se retira, sea cual sea su prioridad, sin escribir nada ni hacer otra copia.
- «Ver diagnóstico», al final de «Tus juegos»: un resumen de lo que SweetSpot puede hacer con tus juegos y de lo que ha
  medido, hecho de recuentos y valores centrales, sin nombres de juegos, rutas ni cuentas. Solo se muestra en tu pantalla: no se guarda ni se envía.
  Si un acceso directo puede abrir ya otro juego, sus datos se dejan fuera. Al final, «Copiar diagnóstico» pone ese mismo texto en el portapapeles, en lugar de lo que haya: solo si lo pulsas.
- «Restaurar mis opciones originales» solo dice que lo ha hecho cuando Steam ya las tiene, y hasta entonces conserva la copia. Si no se puede saber qué opciones
  de arranque son tuyas, o acaban de cambiar, no cambia nada y lo dice. Al aplicar las recomendadas también espera a que Steam las tenga para decirlo y,
  mientras un cambio no se pueda confirmar, no hace otro encima.
- Cuando no se pueden cargar los datos de un juego, o no llegan en 15 segundos, lo dice y te deja reintentarlo, en vez de quedarse esperando para siempre. Ahí y en Medir, «Reintentar» sigue
  mientras lo intenta, y se puede volver a pulsar si falla.
- Medir muestra tus partidas, sus comparaciones y la comparación de dos límites de potencia también cuando tardan en cargar: ya no las vuelve a pedir antes de que lleguen. Si tardan
  demasiado, lo dice y te deja reintentarlo; las últimas partidas y comparaciones siguen ahí mientras tanto.
- El aviso de que un juego va por debajo de su objetivo de FPS solo se guía por lecturas seguidas. Tras suspender la consola, o salir un rato del juego, una sola lectura baja
  podía hacerlo saltar junto con las de antes. Tampoco mezcla las de antes de cambiar el objetivo o el límite de FPS con las de después. Y lo que proponía
  para un objetivo no reaparece si lo cambias y luego vuelves a él.
- Si mueves el límite de FPS en Steam mientras juegas, en un perfil que SweetSpot no gestiona, esa partida ya no cuenta como jugada con un solo límite: aparece en la lista, y no se
  saca ninguna conclusión de ella. Tampoco avisa de que el juego va por debajo de su objetivo cuando va al límite que acabas de poner.
- Una recomendación que ya había dejado de cambiar no se revisa por una sola partida de la que no se sabe el límite de potencia. Después de eso podía cambiar sin que nada fuera mal.

## [0.1.6] - 2026-12-20

### What's new

- SweetSpot understands more settings of Counter-Strike 2, Deadlock, Warframe and Rust, such as shadows, ambient
  occlusion or model detail, and sets them for your goal: it lowers shadows and effects, and keeps textures high.

### Novedades

- SweetSpot entiende más ajustes de Counter-Strike 2, Deadlock, Warframe y Rust, como las sombras, la oclusión
  ambiental o el detalle de los modelos, y los ajusta a tu objetivo: baja las sombras y los efectos, y deja las
  texturas altas.

## [0.1.5] - 2026-12-20

### What's new

- Fixed: some settings that save power when they are on, such as "cheap water" or "disable motion blur", were read
  the other way round.
- Fixed: Battery could draw more pixels than you had before, or shrink the image twice in games with their own
  upscaler. Now it never raises your resolution and lowers it only once.
- SweetSpot understands more games' quality words, such as Red Dead Redemption 2's, and volumetric fog, clouds and
  lighting, which it used to take for sound settings.
- With a new game, SweetSpot waits for it to create its own graphics file instead of taking another one, as happened
  with Cyberpunk 2077, and tells you what to do meanwhile.
- SweetSpot can now optimize the graphics of Cyberpunk 2077 and GTA V Legacy.
- It turns ray tracing off in more games: it costs too much on a handheld.
- It reads Valve's settings files too, such as those of Counter-Strike 2, Dota 2 or Deadlock.

### Novedades

- Corregido: algunos ajustes que ahorran cuando están activados, como «agua barata» o «desactivar el desenfoque», se
  interpretaban al revés.
- Corregido: Batería podía dibujar más píxeles de los que tenías, o reducir la imagen dos veces en juegos con escalado
  propio. Ahora nunca sube tu resolución y la baja una sola vez.
- SweetSpot entiende las palabras de calidad de más juegos, como Red Dead Redemption 2, y la niebla, las nubes y la
  iluminación volumétricas, que antes tomaba por ajustes de sonido.
- Con un juego nuevo, SweetSpot espera a que cree su archivo de gráficos en vez de elegir otro, como pasaba con
  Cyberpunk 2077, y te dice qué hacer mientras tanto.
- SweetSpot ya puede optimizar los gráficos de Cyberpunk 2077 y GTA V Legacy.
- Quita el trazado de rayos en más juegos: gasta demasiado en una consola portátil.
- También lee los archivos de ajustes de los juegos de Valve, como Counter-Strike 2, Dota 2 o Deadlock.

## [0.1.4] - 2026-12-20

### What's new

- Fixed: in games that store their settings in quotes (Diablo IV), SweetSpot could write them without the quotes. The
  game then ignored them and went back to its own values, such as 150 FPS instead of 60.
- The settings SweetSpot leaves alone are now in a folded list that says why for each one, with clear names. If it
  can't optimize a game's graphics, it says so and tells you what you can do.

### Novedades

- Corregido: en juegos que guardan sus ajustes entre comillas (Diablo IV), SweetSpot podía escribirlos sin ellas. El
  juego los ignoraba y volvía a sus propios valores, como 150 FPS en vez de 60.
- Los ajustes que SweetSpot no toca están ahora en una lista plegada que dice el motivo de cada uno, con nombres
  claros. Si no sabe optimizar los gráficos de un juego, lo dice y te explica qué puedes hacer.

## [0.1.3] - 2026-12-19

### What's new

- Maintenance: updated the libraries SweetSpot is built with. Nothing changes in how it works.

### Novedades

- Mantenimiento: actualizadas las librerías con las que se construye SweetSpot. No cambia nada en su funcionamiento.

## [0.1.2] - 2026-12-19

### What's new

- Fixed: after updating SweetSpot, the Quick Access menu could show the Decky and SweetSpot tabs several times, with
  overlapping text, until Steam restarted. This version also cleans up the copies left by the update.

### Novedades

- Corregido: tras actualizar SweetSpot, el menú de acceso rápido podía mostrar varias veces las pestañas de Decky y de
  SweetSpot, con textos superpuestos, hasta reiniciar Steam. Esta versión también limpia las copias que deje la
  actualización.

## [0.1.1] - 2026-12-19

### What's new

- Fixed: texts with a count of one ("1 sessions"), a check for new versions that waited for the next boot after
  Steam restarted, and a phantom game while Steam starts.
- Fixed: notifications shown twice when an earlier copy of SweetSpot was left running in the background (after
  installing or updating twice in a row); from this version, a copy left behind goes idle.
- Fixed: a session where the FPS target or limit changed mid-game ("Lower to N FPS") no longer skews the averages in
  Measure.
- Fixed: the install steps in the README match Decky's Developer tab (the URL field, and the third-party plugin warning).
- Clearer in-game warning when a game falls just short of an FPS limit: for example, why it offers 45 FPS if the
  game runs at almost 60.
- Fixed: in Metro 2033 Redux, the panel no longer recommends turning on two of the game's internal diagnostics options,
  mistaken for graphics settings.

### Novedades

- Corregido: textos con una sola unidad («1 partidas»), la búsqueda de versiones nuevas que esperaba al siguiente
  arranque tras reiniciar Steam, y un juego fantasma mientras arranca Steam.
- Corregido: notificaciones repetidas cuando quedaba en segundo plano una copia anterior de SweetSpot (tras instalar
  o actualizar dos veces seguidas); desde esta versión, una copia que se quede atrás se queda inactiva.
- Corregido: una partida en la que cambia el objetivo o el límite de FPS («Bajar a N FPS») ya no descuadra las medias
  de Medir.
- Corregido: los pasos de instalación del README coinciden con la pestaña Desarrollador de Decky (el campo URL y el aviso de
  plugin de terceros).
- Aviso en partida más claro cuando el juego se queda a punto de alcanzar un límite de FPS: por ejemplo, por qué ofrece
  45 FPS si el juego va casi a 60.
- Corregido: en Metro 2033 Redux, el panel ya no recomienda activar dos opciones internas de diagnóstico del juego, que
  confundía con ajustes gráficos.

## [0.1.0] - 2026-12-18

### What's new

- First public release.
- Optimal graphics per game: each setting as you have it and its optimal value for your handheld, written into the
  game's own config file after a backup, with "Restore my settings" to bring yours back.
- Games without a built-in profile are learned on the device; "Research this game" can prepare one with Claude
  (optional).
- Priority (Battery, Balanced, Image) and FPS target per game, with Automatic FPS.
- Power and FPS limits saved in Steam's own per-game performance settings; on the Steam Deck the refresh rate follows
  the FPS.
- Learning from sessions: one small suggested change after two similar sessions, and a lower FPS target when the
  processor holds a game back.
- In-game warnings for FPS below the target, high temperature and low battery.
- Measure tab: this session live, your sessions at the current target, battery life.
- Compatibility tab: recommended Proton and launch options, and crash warnings per Proton version.
- Your games at a glance, and a label on each game's page.
- English and Spanish, following Steam's language.
- Tells you about new versions, with their notes in your language, and updates through Decky when you choose.

### Novedades

- Primera versión pública.
- Gráficos óptimos para cada juego: cada ajuste como lo tienes y su valor óptimo para tu consola, escritos en el
  archivo de configuración del propio juego tras hacer una copia de seguridad, con «Restaurar mis ajustes» para recuperar los tuyos.
- Los juegos sin perfil incluido se aprenden en la consola; «Investigar este juego» puede prepararle uno con Claude
  (opcional).
- Prioridad (Batería, Equilibrado, Imagen) y objetivo de FPS para cada juego, con FPS automáticos.
- Límites de potencia y de FPS guardados en los ajustes de rendimiento por juego del propio Steam; en la Steam Deck la
  frecuencia de actualización de la pantalla se ajusta a los FPS.
- Aprende de tus partidas: tras dos partidas parecidas propone un único cambio pequeño, y un objetivo de FPS más bajo
  cuando lo que frena al juego es el procesador.
- Avisos durante la partida: FPS por debajo del objetivo, temperatura alta y batería baja.
- Pestaña Medir: la partida en curso, tus partidas con el objetivo actual y la autonomía.
- Pestaña Compatibilidad: versión de Proton y opciones de lanzamiento recomendadas, y avisos de cierres inesperados según
  la versión de Proton.
- Tus juegos de un vistazo, y una etiqueta en la página de cada juego.
- Inglés y español, según el idioma de Steam.
- Te avisa de las versiones nuevas, con sus novedades en tu idioma, y se actualiza a través de Decky cuando tú
  decides.
