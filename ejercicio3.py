import re
import shutil
import textwrap

# Cómo se muestra cada objeto en los mensajes (si no está acá, se usa el nombre tal cual)
DISPLAY = {"comida": "comida del gato"}

# Género y número de los nombres, para usar el artículo correcto en los mensajes
FEMININE = {"cocina", "pileta", "llave", "regadera", "planta", "comida", "cama", "macetas"}
PLURAL = {"guantes", "cultivos", "macetas"}
MASS = {"comida"}  # no se cuenta: "la comida del gato", pero no "una comida del gato"

# Al leer una acción se ignoran los artículos y se unifican algunas palabras
ARTICLES = {"el", "la", "los", "las", "un", "una"}
REPLACEMENTS = {"al": "a", "del": "de", "jardin": "jardín", "cajon": "cajón"}
# Frases que se reemplazan por el nombre interno del objeto
ALIASES = {"comida de gato": "comida"}

# Lo que se puede cosechar en el huerto
HARVEST_TARGETS = {"huerto", "cultivos"}

# Texto ambiente de cada habitación
ROOM_TEXT = {
    "pasillo": "Una larga alfombra roja cubre el piso.",
    "dormitorio": "El cuarto es cálido y tranquilo.",
    "cocina": "El piso a cuadros beige huele a lavanda.",
    "jardín": "El pasto brilla bajo el sol y, en el medio, hay un huerto muy prolijo.",
    "invernadero": "El aire es cálido y húmedo. Sobre un estante hay tres macetas.",
}

# Mensajes al agarrar cada cosa (si no está acá, se usa uno genérico)
PICKUP_TEXT = {
    "llave": "Agarraste la llave. Es pequeña y parece encajar en alguna cerradura.",
    "regadera": "Agarraste la regadera. Está vacía: habrá que llenarla.",
    "comida": "Agarraste la comida del gato. ¡Seguro le encanta!",
    "guantes": "Agarraste los guantes. Seguro sirven para trabajar en el huerto.",
}


def the(name: str) -> str:
    """Devuelve, por ejemplo, 'la cocina', 'el jardín' o 'los guantes'."""
    text = DISPLAY.get(name, name)
    if name in PLURAL:
        article = "las " if name in FEMININE else "los "
    else:
        article = "la " if name in FEMININE else "el "
    return article + text


def one(name: str) -> str:
    """Devuelve, por ejemplo, 'una pileta', 'un armario' o 'unos guantes'."""
    text = DISPLAY.get(name, name)
    if name in MASS:
        return text
    if name in PLURAL:
        article = "unas " if name in FEMININE else "unos "
    else:
        article = "una " if name in FEMININE else "un "
    return article + text


def to_the(name: str) -> str:
    """Devuelve, por ejemplo, 'a la cocina' o 'al jardín'."""
    return ("a la " if name in FEMININE else "al ") + name


def listing(items: list) -> str:
    """Devuelve, por ejemplo, 'la regadera y la comida del gato'."""
    parts = [the(i) for i in items]
    if not parts:
        return "nada"
    if len(parts) == 1:
        return parts[0]
    return ", ".join(parts[:-1]) + " y " + parts[-1]


def cap(text: str) -> str:
    """Pone en mayúscula solo la primera letra."""
    return text[0].upper() + text[1:]


class MyGame:
    """
    Ambiente en lenguaje natural inspirado en ScienceWorld.

    Objetivos: regar la planta del invernadero, alimentar al gato,
    acariciarlo, cosechar los cultivos del huerto y comer una ensalada
    hecha con esos cultivos (lavados antes en la pileta).

    Mapa:
        dormitorio -- pasillo -- cocina
                         |
                       jardín -- invernadero

    Acciones de observación:
        mirar | inventario | examinar <objeto>

    Acciones sobre el ambiente:
        abrir puerta a <habitación> | ir a <habitación>
        destrabar <mueble> | abrir <mueble> | agarrar <objeto>
        concentrarse en <objeto>   (hace falta antes de abrir, destrabar,
                                    llenar la regadera, lavar, regar y cosechar)
        llenar regadera | regar planta | recoger cultivos
        lavar cultivos | hacer ensalada
        alimentar gato | acariciar gato
    """

    def __init__(self):
        """Crea el estado inicial del juego."""
        # Habitación -> habitaciones conectadas por una puerta
        self.rooms = {
            "pasillo": ["cocina", "dormitorio", "jardín"],
            "cocina": ["pasillo"],
            "dormitorio": ["pasillo"],
            "jardín": ["pasillo", "invernadero"],
            "invernadero": ["jardín"],
        }

        # Cosas fijas de cada habitación
        self.furniture = {
            "cocina": ["armario", "pileta"],
            "dormitorio": ["cajón", "cama", "gato", "comedero", "bebedero"],
            "jardín": ["huerto"],
            "invernadero": ["macetas", "planta"],
        }

        # Muebles que guardan objetos
        self.containers = {
            "cajón": {"open": False, "locked": False, "items": ["llave"]},
            "armario": {"open": False, "locked": True, "items": ["comida"]},
        }

        # Objetos tirados en el piso de cada habitación
        self.floor = {"cocina": ["regadera"], "invernadero": ["guantes"]}

        self.open_doors = set()
        self.current_room = "pasillo"
        self.inventory = []
        self.can_is_full = False
        self.cat_fed = False
        self.cat_petted = False
        self.harvested = False
        self.watered = False
        self.washed = False
        self.salad_eaten = False
        self.focus = None  # objeto en el que el jugador está concentrado
        self.done = False

    def step(self, action: str) -> (str, bool):
        """
        Función de transición: ejecuta `action` y devuelve
        (percepción textual, True si el juego terminó).
        """
        if self.done:
            return "El juego ya terminó. Creá un nuevo MyGame() para jugar otra vez.", True

        original = action.strip()
        words = action.lower().split()
        action = " ".join(REPLACEMENTS.get(w, w) for w in words if w not in ARTICLES)
        for phrase, name in ALIASES.items():
            action = action.replace(phrase, name)

        # El orden importa ej: "abrir puerta a X" debe ir antes que "abrir X"
        commands = [
            (r"mirar(?: alrededor)?", self._look_around),
            (r"inventario", self._check_inventory),
            (r"examinar (.+)", self._examine),
            (r"abrir puerta (?:(?:a|de|hacia) )?(.+)", self._open_door),
            (r"(?:ir|entrar|pasar) (?:(?:a|hacia) )?(.+)", self._go_to),
            (r"(?:destrabar|desbloquear) (.+)", self._unlock),
            (r"abrir (.+)", self._open_container),
            (r"(?:agarrar|tomar|recoger|recojer) (.+)", self._pick_up),
            (r"cosechar (.+)", self._harvest),
            (r"(?:concentrarse|concentrarme|concentrar|enfocarse) (?:en )?(.+)", self._focus_on),
            (r"lavar (.+)", self._wash),
            (r"(?:hacer|preparar|armar|comer) ensalada", self._make_salad),
            (r"llenar (.+)", self._fill),
            (r"regar (.+)", self._water),
            (r"(?:alimentar|dar de comer) (?:a )?(.+)", self._feed),
            (r"(?:acariciar|mimar) (?:a )?(.+)", self._pet),
        ]

        for pattern, handler in commands:
            match = re.fullmatch(pattern, action)
            if match:
                before = [achieved for _, achieved in self._goals()]
                perception = handler(*match.groups())
                for (label, achieved), was in zip(self._goals(), before):
                    if achieved and not was:
                        perception += f"\n★ Meta cumplida: {label}"
                if all(achieved for _, achieved in self._goals()):
                    self.done = True
                    perception += (
                        "\n\n¡Felicitaciones, ganaste! Regaste la planta, alimentaste "
                        "al gato, lo acariciaste, cosechaste el huerto y te comiste "
                        "una ensalada bien fresca."
                    )
                return perception, self.done

        return f"Acción inválida: no entiendo '{original}'.", False

    # ---------- Funciones auxiliares ----------

    def _door(self, room: str) -> frozenset:
        """Identifica la puerta entre la habitación actual y `room`."""
        return frozenset((self.current_room, room))

    def _needs_focus(self, name: str):
        """Mensaje de error si el jugador no está concentrado en `name`; si lo está, None."""
        if self.focus == name:
            return None
        return (f"Acción inválida: primero tenés que concentrarte en {the(name)} "
                f"(escribí 'concentrarse en {name}').")

    def _container_here(self, name: str):
        """Devuelve el mueble `name` si está en la habitación actual, si no None."""
        if name in self.furniture.get(self.current_room, []):
            return self.containers.get(name)
        return None

    def _visible_objects(self) -> list:
        """Cosas de la habitación: muebles, contenido de los abiertos y objetos en el piso."""
        visible = []
        for name in self.furniture.get(self.current_room, []):
            visible.append(name)
            if name in self.containers and self.containers[name]["open"]:
                visible += self.containers[name]["items"]
        visible += self.floor.get(self.current_room, [])
        return visible

    def _describe(self, name: str) -> str:
        """Descripción corta de una cosa fija de la habitación."""
        if name in self.containers:
            container = self.containers[name]
            if container["open"]:
                return f"{one(name)} (abierto, contiene: {listing(container['items'])})"
            if container["locked"]:
                return f"{one(name)} (cerrado y trabado)"
            return f"{one(name)} (cerrado)"
        if name == "gato":
            if self.cat_petted:
                state = "ronronea contento"
            elif self.cat_fed:
                state = "despierto y con la panza llena"
            else:
                state = "duerme en la cama"
        elif name == "comedero":
            state = "con comida" if self.cat_fed else "vacío"
        elif name == "bebedero":
            state = "con agua"
        elif name == "cama":
            state = "con el gato" if not self.cat_fed else "con las sábanas revueltas"
        elif name == "macetas":
            state = "en el estante"
        elif name == "planta":
            state = "ya regada, no necesita agua" if self.watered else "necesita agua"
        elif name == "huerto":
            state = "ya cosechado" if self.harvested else "con cultivos listos para cosechar"
        else:
            return one(name)
        return f"{one(name)} ({state})"

    def _goals(self) -> list:
        """Metas del juego y si ya se cumplieron."""
        return [
            ("Regar la planta del invernadero", self.watered),
            ("Alimentar al gato", self.cat_fed),
            ("Acariciar al gato", self.cat_petted),
            ("Cosechar los cultivos del huerto", self.harvested),
            ("Lavar los cultivos y comer una ensalada", self.salad_eaten),
        ]

    # ---------- Acciones de observación ----------

    def _look_around(self) -> str:
        lines = [f"Estás en {the(self.current_room)}. {ROOM_TEXT[self.current_room]}"]
        if self.focus:
            lines.append(f"Estás concentrado en {the(self.focus)}.")
        lines.append("Ves:")
        things = [self._describe(t) for t in self.furniture.get(self.current_room, [])]
        things += [f"{one(i)} (en el piso)" for i in self.floor.get(self.current_room, [])]
        lines += [f"\t{t}" for t in things] or ["\tnada"]
        lines.append("Puertas:")
        for room in self.rooms[self.current_room]:
            state = "abierta" if self._door(room) in self.open_doors else "cerrada"
            lines.append(f"\tpuerta {to_the(room)} ({state})")
        return "\n".join(lines)

    def _check_inventory(self) -> str:
        if not self.inventory:
            return "Tu inventario está vacío."
        names = [DISPLAY.get(i, i) for i in self.inventory]
        if self.washed:
            names = ["cultivos lavados" if n == "cultivos" else n for n in names]
        return "En tu inventario tenés: " + ", ".join(names) + "."

    def _examine(self, obj: str) -> str:
        if obj == "cultivos" and "cultivos" not in self.inventory:
            obj = "huerto"  # "examinar cultivos" mira el huerto
        if obj not in self._visible_objects() and obj not in self.inventory:
            return f"Acción inválida: no hay '{obj}' acá."
        if obj == "regadera":
            state = "llena de agua" if self.can_is_full else "vacía"
            return f"Una regadera. Está {state}."
        if obj in self.containers:
            if self.containers[obj]["locked"]:
                return f"{cap(the(obj))} está trabado. Tiene una pequeña cerradura."
            return f"Ves {self._describe(obj)}."
        if obj == "gato":
            if self.cat_petted:
                return "Un gato negro que ronronea feliz, con los ojitos entrecerrados."
            if self.cat_fed:
                return "Un gato negro, despierto y satisfecho. Se relame los bigotes."
            return "Un gato negro duerme acurrucado en la cama. Seguro tendrá hambre al despertar."
        if obj == "planta":
            if self.watered:
                return "Una planta con la tierra húmeda. Se ve mucho mejor."
            return "Una planta. La tierra está muy seca: necesita agua."
        if obj == "huerto":
            if self.harvested:
                return "Un huerto ya cosechado: solo quedan los surcos de tierra."
            return ("Un huerto con lechugas, zanahorias, tomates y repollos morados. "
                    "Está todo listo para cosechar.")
        descriptions = {
            "llave": "Una llave pequeña.",
            "comida": "Una bolsita con comida para gatos.",
            "guantes": "Unos guantes de jardinería, gruesos y resistentes.",
            "cultivos": ("Lechugas, zanahorias, tomates y repollos morados, limpios y "
                         "relucientes." if self.washed else
                         "Lechugas, zanahorias, tomates y repollos morados recién "
                         "cosechados. Todavía tienen tierra."),
            "pileta": "Una pileta con agua corriente.",
            "comedero": ("Un comedero rojo con comida." if self.cat_fed
                         else "Un comedero rojo. Está vacío."),
            "bebedero": "Un bebedero blanco con agua fresca.",
            "cama": ("Una cama con almohada blanca y sábanas azules. "
                     + ("El gato ya se levantó y dejó las sábanas revueltas."
                        if self.cat_fed else "El gato duerme acurrucado encima.")),
            "macetas": "Tres macetas con plantitas sanas y verdes. Ya están bien regadas.",
        }
        return descriptions[obj]

    # ---------- Exploración ----------

    def _open_door(self, room: str) -> str:
        if room not in self.rooms[self.current_room]:
            return f"Acción inválida: no hay una puerta hacia '{room}' acá."
        if self._door(room) in self.open_doors:
            return f"Acción inválida: la puerta {to_the(room)} ya está abierta."
        self.open_doors.add(self._door(room))
        return f"Abriste la puerta {to_the(room)}."

    def _go_to(self, room: str) -> str:
        if room not in self.rooms[self.current_room]:
            return f"Acción inválida: no podés ir a '{room}' desde acá."
        if self._door(room) not in self.open_doors:
            return f"Acción inválida: la puerta {to_the(room)} está cerrada."
        self.current_room = room
        self.focus = None
        return f"Ahora estás en {the(room)}. {ROOM_TEXT[room]}"

    # ---------- Manejo de objetos ----------

    def _unlock(self, name: str) -> str:
        container = self._container_here(name)
        if container is None:
            return f"Acción inválida: no hay '{name}' para destrabar acá."
        if not container["locked"]:
            return f"Acción inválida: {the(name)} no está trabado."
        if "llave" not in self.inventory:
            return f"Acción inválida: necesitás una llave para destrabar {the(name)}."
        problem = self._needs_focus(name)
        if problem:
            return problem
        container["locked"] = False
        return f"Destrabaste {the(name)} con la llave. ¡Ahora podés abrirlo!"

    def _open_container(self, name: str) -> str:
        container = self._container_here(name)
        if container is None:
            return f"Acción inválida: no hay '{name}' para abrir acá."
        if container["open"]:
            return f"Acción inválida: {the(name)} ya está abierto."
        if container["locked"]:
            return f"Acción inválida: {the(name)} está trabado."
        problem = self._needs_focus(name)
        if problem:
            return problem
        container["open"] = True
        if not container["items"]:
            return f"Abriste {the(name)}. Está vacío."
        return f"Abriste {the(name)}. Ves dentro: {listing(container['items'])}."

    def _pick_up(self, obj: str) -> str:
        if obj in HARVEST_TARGETS:
            return self._harvest(obj)
        return self._take(obj)

    def _take(self, obj: str) -> str:
        for name in self.furniture.get(self.current_room, []):
            container = self.containers.get(name)
            if container and container["open"] and obj in container["items"]:
                container["items"].remove(obj)
                self.inventory.append(obj)
                return PICKUP_TEXT.get(obj, f"Agarraste {the(obj)}.")
        on_floor = self.floor.get(self.current_room, [])
        if obj in on_floor:
            on_floor.remove(obj)
            self.inventory.append(obj)
            return PICKUP_TEXT.get(obj, f"Agarraste {the(obj)}.")
        if obj in self._visible_objects():
            return f"Acción inválida: no podés agarrar {the(obj)}."
        return f"Acción inválida: no hay '{obj}' acá para agarrar."

    def _fill(self, obj: str) -> str:
        if obj != "regadera" or obj not in self.inventory:
            return "Acción inválida: solo podés llenar una regadera que tengas en el inventario."
        if "pileta" not in self._visible_objects():
            return "Acción inválida: acá no hay agua."
        if self.can_is_full:
            return "Acción inválida: la regadera ya está llena."
        problem = self._needs_focus("pileta")
        if problem:
            return problem
        self.can_is_full = True
        return "Llenaste la regadera con agua de la pileta. ¡Ya pesa!"

    def _water(self, obj: str) -> str:
        if obj == "macetas" and "macetas" in self._visible_objects():
            return "Acción inválida: las macetas del estante ya están bien regadas."
        if obj != "planta" or obj not in self._visible_objects():
            return f"Acción inválida: no hay '{obj}' para regar acá."
        if "regadera" not in self.inventory or not self.can_is_full:
            return "Acción inválida: necesitás la regadera llena de agua."
        problem = self._needs_focus("planta")
        if problem:
            return problem
        self.can_is_full = False
        self.watered = True
        return "Regaste la planta. La tierra se oscurece y las hojas se levantan: ¡se ve mucho mejor!"

    # ---------- El gato y el huerto ----------

    def _feed(self, name: str) -> str:
        if name != "gato" or name not in self._visible_objects():
            return f"Acción inválida: no hay '{name}' para alimentar acá."
        if self.cat_fed:
            return "Acción inválida: el gato ya comió y está satisfecho."
        if "comida" not in self.inventory:
            return "Acción inválida: necesitás la comida del gato en tu inventario."
        self.inventory.remove("comida")
        self.cat_fed = True
        return ("Serviste la comida del gato en el comedero. El gato se despierta, "
                "se estira y empieza a comer con ganas.")

    def _pet(self, name: str) -> str:
        if name != "gato" or name not in self._visible_objects():
            return f"Acción inválida: no hay '{name}' para acariciar acá."
        if self.cat_petted:
            return "El gato sigue ronroneando, muy contento con tus caricias."
        self.cat_petted = True
        if self.cat_fed:
            return "Acariciás al gato mientras termina de comer. ¡El gato empezó a ronronear!"
        return "Acariciás con suavidad al gato dormido. ¡El gato empezó a ronronear!"

    def _harvest(self, obj: str) -> str:
        if obj not in HARVEST_TARGETS or "huerto" not in self._visible_objects():
            return f"Acción inválida: no hay '{obj}' para cosechar acá."
        if self.harvested:
            return "Acción inválida: ya cosechaste todo lo que había en el huerto."
        if "guantes" not in self.inventory:
            return "Acción inválida: necesitás guantes para cosechar sin lastimarte las manos."
        problem = self._needs_focus("huerto")
        if problem:
            return problem
        self.harvested = True
        self.inventory.append("cultivos")
        return ("Te ponés los guantes y cosechás lechugas, zanahorias, tomates y repollos "
                "morados. Guardaste los cultivos en tu inventario.")

    # ---------- Concentrarse, lavar y cocinar ----------

    def _focus_on(self, name: str) -> str:
        if name == "cultivos" and "cultivos" not in self.inventory:
            name = "huerto"  # "concentrarse en cultivos" mira el huerto
        if name not in self._visible_objects() and name not in self.inventory:
            return f"Acción inválida: no hay '{name}' acá para concentrarse."
        self.focus = name
        return f"Te concentrás en {the(name)}."

    def _wash(self, obj: str) -> str:
        if obj != "cultivos" or obj not in self.inventory:
            return "Acción inválida: solo podés lavar cultivos que tengas en el inventario."
        if "pileta" not in self._visible_objects():
            return "Acción inválida: acá no hay agua para lavarlos."
        if self.washed:
            return "Acción inválida: los cultivos ya están lavados."
        problem = self._needs_focus("pileta")
        if problem:
            return problem
        self.washed = True
        return "Lavás los cultivos bajo el agua de la pileta. Quedan limpios y relucientes."

    def _make_salad(self) -> str:
        if "pileta" not in self._visible_objects():
            return "Acción inválida: la ensalada se prepara en la cocina."
        if "cultivos" not in self.inventory:
            return "Acción inválida: necesitás los cultivos del huerto para hacer la ensalada."
        if not self.washed:
            return ("Acción inválida: los cultivos todavía tienen tierra. "
                    "Lavalos primero en la pileta.")
        self.inventory.remove("cultivos")
        self.salad_eaten = True
        return ("Cortás las lechugas, zanahorias, tomates y repollos ya lavados, los "
                "mezclás en un bol y te comés la ensalada en el momento.")

    # ---------- Ayuda ----------

    def help_text(self) -> str:
        """Objetos a la vista, acciones disponibles y metas del juego."""
        doors = []
        for room in self.rooms[self.current_room]:
            state = "abierta" if self._door(room) in self.open_doors else "cerrada"
            doors.append(f"{room} ({state})")

        lines = [
            "OBJETOS: cajón, llave, armario, regadera, comida del gato, pileta, planta,",
            "  gato, cama, comedero, bebedero, huerto, macetas, guantes",
            "INVENTARIO: " + (", ".join(DISPLAY.get(i, i) for i in self.inventory) or "vacío"),
            "PUERTAS: " + ", ".join(doors),
            "ACCIONES:",
            "  mirar, inventario, examinar X, abrir puerta a X, ir a X,",
            "  concentrarse en X, destrabar X, abrir X, agarrar X, llenar regadera,",
            "  regar planta, recoger cultivos, lavar cultivos, hacer ensalada,",
            "  alimentar gato, acariciar gato, salir",
            "TIP: para abrir, destrabar, llenar, lavar, regar o cosechar,",
            "  primero hay que concentrarse en el objeto (ej: concentrarse en pileta).",
            "METAS:",
        ]
        for goal, achieved in self._goals():
            mark = "x" if achieved else " "
            lines.append(f"  [{mark}] {goal}")
        return "\n".join(lines)


# ---------- Cartel para mostrar los mensajes ----------
def banner(text: str, width: int = 50) -> str:
    """Encierra `text` en un cartel que nunca es más ancho que la terminal."""
    columns = shutil.get_terminal_size((80, 24)).columns
    width = max(20, min(width, columns - 6))
    lines = []
    for raw in text.expandtabs(4).split("\n"):
        indent = raw[: len(raw) - len(raw.lstrip())]
        lines += textwrap.wrap(raw, width, subsequent_indent=indent) or [""]
    inner = max(len(line) for line in lines)
    top = "╔" + "═" * (inner + 2) + "╗"
    bottom = "╚" + "═" * (inner + 2) + "╝"
    return "\n".join([top] + [f"║ {line.ljust(inner)} ║" for line in lines] + [bottom])


# ---------- Para jugar ----------
if __name__ == "__main__":
    A = "(escribí 'ayuda' para ver la ayuda): "

    game = MyGame()
    done = False

    print(banner(
        "¡Bienvenido!\n"
        "Tu misión: regar la planta del invernadero, alimentar al gato, "
        "acariciarlo, cosechar el huerto y comer una ensalada con lo cosechado.\n"
        "Tip: empezá mirando alrededor ('mirar')."
    ))
    user_command = input(A).strip().lower()

    while user_command != "salir":
        if user_command == "ayuda":
            print(banner(game.help_text()))
        else:
            perception, done = game.step(user_command)
            print(banner(perception))
            if done:
                print("Terminado: sí")

        if done:
            break

        user_command = input(A).strip().lower()
