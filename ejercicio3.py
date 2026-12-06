import re
import shutil
import textwrap

# Cómo se muestra cada objeto en los mensajes (si no está acá, se usa el nombre tal cual)
NOMBRES_VISIBLES = {"comida": "comida del gato"}

# Género y número de los nombres, para usar el artículo correcto en los mensajes
FEMENINOS = {"cocina", "pileta", "llave", "regadera", "planta", "comida", "cama", "macetas"}
PLURALES = {"guantes", "cultivos", "macetas"}
NO_CONTABLES = {"comida"}  # no se cuenta: "la comida del gato", pero no "una comida del gato"

# Al leer una acción se ignoran los artículos y se unifican algunas palabras
ARTICULOS = {"el", "la", "los", "las", "un", "una"}
PALABRAS_EQUIVALENTES = {
    "al": "a", "del": "de", "cajon": "cajón",
    # vegetales, verduras y cultivos son lo mismo
    "vegetales": "cultivos", "vegetal": "cultivos",
    "verduras": "cultivos", "verdura": "cultivos",
    "cultivo": "cultivos",
}
# Frases que se reemplazan por el nombre interno del objeto
# (el orden importa: primero las frases más largas)
FRASES_EQUIVALENTES = {
    "comida de gato": "comida",
    "recipiente de comida": "comedero",
    "recipiente comida": "comedero",
    "recipiente": "comedero",
    "tazón": "comedero",
    "tazon": "comedero",
}

# Lo que se puede cosechar en el huerto
COSECHABLES = {"huerto", "cultivos"}

# Texto ambiente de cada habitación
TEXTOS_HABITACIONES = {
    "pasillo": "Una larga alfombra roja cubre el piso.",
    "dormitorio": "El cuarto es cálido y tranquilo.",
    "cocina": "El piso a cuadros beige huele a lavanda.",
    "patio": "El pasto brilla bajo el sol y, en el medio, hay un huerto muy prolijo.",
    "invernadero": "El aire es cálido y húmedo. Sobre un estante hay varias plantas.",
}

# Mensajes al agarrar cada cosa (si no está acá, se usa uno genérico)
TEXTOS_AGARRAR = {
    "llave": "Agarraste la llave. Es pequeña y parece encajar en alguna cerradura.",
    "regadera": "Agarraste la regadera. Está vacía: habrá que llenarla.",
    "comida": "Agarraste la comida del gato. ¡Seguro le encanta!",
    "guantes": "Agarraste los guantes. Seguro sirven para trabajar en el huerto.",
}


def con_articulo(name: str) -> str:
    """Devuelve, por ejemplo, 'la cocina', 'el patio' o 'los guantes'."""
    text = NOMBRES_VISIBLES.get(name, name)
    if name in PLURALES:
        article = "las " if name in FEMENINOS else "los "
    else:
        article = "la " if name in FEMENINOS else "el "
    return article + text


def con_articulo_indefinido(name: str) -> str:
    """Devuelve, por ejemplo, 'una pileta', 'un armario' o 'unos guantes'."""
    text = NOMBRES_VISIBLES.get(name, name)
    if name in NO_CONTABLES:
        return text
    if name in PLURALES:
        article = "unas " if name in FEMENINOS else "unos "
    else:
        article = "una " if name in FEMENINOS else "un "
    return article + text


def hacia(name: str) -> str:
    """Devuelve, por ejemplo, 'a la cocina' o 'al patio'."""
    return ("a la " if name in FEMENINOS else "al ") + name


def enumerar(items: list) -> str:
    """Devuelve, por ejemplo, 'la regadera y la comida del gato'."""
    parts = [con_articulo(i) for i in items]
    if not parts:
        return "nada"
    if len(parts) == 1:
        return parts[0]
    return ", ".join(parts[:-1]) + " y " + parts[-1]


def mayuscula_inicial(text: str) -> str:
    """Pone en mayúscula solo la primera letra."""
    return text[0].upper() + text[1:]


class MyGame:
    """
    Ambiente en lenguaje natural inspirado en ScienceWorld.

    Objetivos: regar la planta del invernadero, alimentar al gato,
    acariciarlo, cosechar los cultivos del huerto y guardarlos en el armario
    de la cocina.

    Mapa:
        dormitorio -- pasillo -- cocina
                         |
                        patio -- invernadero

    Acciones de observación:
        mirar | inventario | examinar <objeto>

    Acciones sobre el ambiente:
        abrir puerta a <habitación> | ir a <habitación>
        destrabar <mueble> | abrir <mueble> | agarrar <objeto>
        concentrarse en <objeto>   (hace falta antes de abrir, destrabar,
                                    llenar la regadera, regar, cosechar,
                                    guardar, llenar el comedero y acariciar)
        llenar regadera | regar planta | recoger cultivos
        guardar <objeto> en <mueble>
        llenar comedero con comida   (también vale: tazón, recipiente de comida)
        acariciar gato (concentrado en el gato)
    """

    def __init__(self):
        """Crea el estado inicial del juego."""
        # Habitación -> habitaciones conectadas por una puerta
        self.rooms = {
            "pasillo": ["cocina", "dormitorio", "patio"],
            "cocina": ["pasillo"],
            "dormitorio": ["pasillo"],
            "patio": ["pasillo", "invernadero"],
            "invernadero": ["patio"],
        }

        # Cosas fijas de cada habitación
        self.furniture = {
            "cocina": ["armario", "pileta"],
            "dormitorio": ["cajón", "cama", "gato", "comedero", "bebedero"],
            "patio": ["huerto"],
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
        self.stored = False  # los cultivos ya se guardaron en el armario
        self.focus = None  # objeto en el que el jugador está concentrado
        self.done = False

    def step(self, action: str) -> (str, bool):

        if self.done:
            return "El juego ya terminó. Creá un nuevo MyGame() para jugar otra vez.", True

        original = action.strip()

        words = action.lower().split()
        action = " ".join(PALABRAS_EQUIVALENTES.get(w, w) for w in words if w not in ARTICULOS)
        for phrase, name in FRASES_EQUIVALENTES.items():
            action = action.replace(phrase, name)

        # El orden importa ej: "abrir puerta a X" debe ir antes que "abrir X"
        commands = [
            (r"mirar(?: alrededor)?", self._look_around),
            (r"inventario", self._check_inventory),
            (r"examinar (.+)", self._examine),
            (r"abrir puerta (?:(?:a|de|hacia) )?(.+)", self._open_door),
            (r"(?:ir|entrar|pasar) (?:(?:a|hacia) )?(.+)", self._go_to),
            (r"(?:destrabar|desbloquear|usar llave(?: en)?) (.+)", self._unlock),
            (r"abrir (.+)", self._open_container),
            (r"(?:agarrar|tomar|recoger|recojer) (.+)", self._pick_up),
            (r"cosechar (.+)", self._harvest),
            (r"(?:concentrarse|concentrarme|concentrar|enfocarse) (?:en )?(.+)", self._focus_on),
            (r"(?:guardar|meter|poner|dejar) (.+?) en (.+)", self._store),
            (r"llenar (.+?) con comida", self._fill_bowl),
            (r"llenar (.+)", self._fill),
            (r"regar (.+)", self._water),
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
                        "al gato, lo acariciaste, cosechaste el huerto y guardaste "
                        "los cultivos en el armario."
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
        return (f"Acción inválida: primero tenés que concentrarte en {con_articulo(name)} "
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
                return f"{con_articulo_indefinido(name)} (abierto, contiene: {enumerar(container['items'])})"
            if container["locked"]:
                return f"{con_articulo_indefinido(name)} (cerrado y trabado)"
            return f"{con_articulo_indefinido(name)} (cerrado)"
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
            return con_articulo_indefinido(name)
        return f"{con_articulo_indefinido(name)} ({state})"

    def _goals(self) -> list:
        """Metas del juego y si ya se cumplieron."""
        return [
            ("Regar la planta del invernadero", self.watered),
            ("Alimentar al gato", self.cat_fed),
            ("Acariciar al gato", self.cat_petted),
            ("Cosechar los cultivos del huerto", self.harvested),
            ("Guardar los cultivos en el armario", self.stored),
        ]

    # ---------- Acciones de observación ----------

    def _look_around(self) -> str:
        lines = [f"Estás en {con_articulo(self.current_room)}. {TEXTOS_HABITACIONES[self.current_room]}"]
        if self.focus:
            lines.append(f"Estás concentrado en {con_articulo(self.focus)}.")
        lines.append("Ves:")
        things = [self._describe(t) for t in self.furniture.get(self.current_room, [])]
        things += [f"{con_articulo_indefinido(i)} (en el piso)" for i in self.floor.get(self.current_room, [])]
        lines += [f"\t{t}" for t in things] or ["\tnada"]
        lines.append("Puertas:")
        for room in self.rooms[self.current_room]:
            state = "abierta" if self._door(room) in self.open_doors else "cerrada"
            lines.append(f"\tpuerta {hacia(room)} ({state})")
        return "\n".join(lines)

    def _check_inventory(self) -> str:
        if not self.inventory:
            return "Tu inventario está vacío."
        names = [NOMBRES_VISIBLES.get(i, i) for i in self.inventory]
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
                return f"{mayuscula_inicial(con_articulo(obj))} está trabado. Tiene una pequeña cerradura."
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
            "cultivos": ("Lechugas, zanahorias, tomates y repollos morados recién "
                         "cosechados."),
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
            return f"Acción inválida: la puerta {hacia(room)} ya está abierta."
        self.open_doors.add(self._door(room))
        return f"Abriste la puerta {hacia(room)}."

    def _go_to(self, room: str) -> str:
        if room not in self.rooms[self.current_room]:
            return f"Acción inválida: no podés ir a '{room}' desde acá."
        if self._door(room) not in self.open_doors:
            return f"Acción inválida: la puerta {hacia(room)} está cerrada."
        self.current_room = room
        self.focus = None
        return f"Ahora estás en {con_articulo(room)}. {TEXTOS_HABITACIONES[room]}"

    # ---------- Manejo de objetos ----------

    def _unlock(self, name: str) -> str:
        container = self._container_here(name)
        if container is None:
            return f"Acción inválida: no hay '{name}' para destrabar acá."
        if not container["locked"]:
            return f"Acción inválida: {con_articulo(name)} no está trabado."
        if "llave" not in self.inventory:
            return f"Acción inválida: necesitás una llave para destrabar {con_articulo(name)}."
        problem = self._needs_focus(name)
        if problem:
            return problem
        container["locked"] = False
        return f"Destrabaste {con_articulo(name)} con la llave. ¡Ahora podés abrirlo!"

    def _open_container(self, name: str) -> str:
        container = self._container_here(name)
        if container is None:
            return f"Acción inválida: no hay '{name}' para abrir acá."
        if container["open"]:
            return f"Acción inválida: {con_articulo(name)} ya está abierto."
        if container["locked"]:
            return f"Acción inválida: {con_articulo(name)} está trabado."
        problem = self._needs_focus(name)
        if problem:
            return problem
        container["open"] = True
        if not container["items"]:
            return f"Abriste {con_articulo(name)}. Está vacío."
        return f"Abriste {con_articulo(name)}. Ves dentro: {enumerar(container['items'])}."

    def _pick_up(self, obj: str) -> str:
        if obj in COSECHABLES:
            return self._harvest(obj)
        return self._take(obj)

    def _take(self, obj: str) -> str:
        for name in self.furniture.get(self.current_room, []):
            container = self.containers.get(name)
            if container and container["open"] and obj in container["items"]:
                container["items"].remove(obj)
                self.inventory.append(obj)
                return TEXTOS_AGARRAR.get(obj, f"Agarraste {con_articulo(obj)}.")
        on_floor = self.floor.get(self.current_room, [])
        if obj in on_floor:
            on_floor.remove(obj)
            self.inventory.append(obj)
            return TEXTOS_AGARRAR.get(obj, f"Agarraste {con_articulo(obj)}.")
        if obj in self._visible_objects():
            return f"Acción inválida: no podés agarrar {con_articulo(obj)}."
        return f"Acción inválida: no hay '{obj}' acá para agarrar."

    def _store(self, obj: str, name: str) -> str:
        container = self._container_here(name)
        if container is None:
            return f"Acción inválida: no hay '{name}' para guardar cosas acá."
        if obj not in self.inventory:
            return f"Acción inválida: no tenés '{obj}' en tu inventario."
        if not container["open"]:
            return f"Acción inválida: {con_articulo(name)} está cerrado. Abrilo primero."
        problem = self._needs_focus(name)
        if problem:
            return problem
        self.inventory.remove(obj)
        container["items"].append(obj)
        if obj == "cultivos" and name == "armario":
            self.stored = True
        return f"Guardaste {con_articulo(obj)} en {con_articulo(name)}."

    def _fill(self, obj: str) -> str:
        if obj == "comedero":
            return self._fill_bowl(obj)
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
        return "Llenaste la regadera con agua de la pileta."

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

    def _fill_bowl(self, obj: str) -> str:
        if obj != "comedero":
            return "Acción inválida: con comida solo podés llenar el comedero del gato."
        if obj not in self._visible_objects():
            return "Acción inválida: acá no hay ningún comedero."
        if self.cat_fed:
            return "Acción inválida: el comedero ya está lleno y el gato ya comió."
        if "comida" not in self.inventory:
            return "Acción inválida: necesitás la comida del gato en tu inventario."
        problem = self._needs_focus("comedero")
        if problem:
            return problem
        self.inventory.remove("comida")
        self.cat_fed = True
        return ("Llenaste el comedero con la comida del gato. El gato se despierta, "
                "se estira y empieza a comer con ganas.")

    def _pet(self, name: str) -> str:
        if name != "gato" or name not in self._visible_objects():
            return f"Acción inválida: no hay '{name}' para acariciar acá."
        if self.cat_petted:
            return "El gato sigue ronroneando, muy contento con tus caricias."
        problem = self._needs_focus("gato")
        if problem:
            return problem
        self.cat_petted = True
        if self.cat_fed:
            return "Acariciás al gato mientras termina de comer. ¡El gato empezó a ronronear!"
        return "Acariciás con suavidad al gato dormido. ¡El gato empezó a ronronear!"

    def _harvest(self, obj: str) -> str:
        if obj not in COSECHABLES or "huerto" not in self._visible_objects():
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

    # ---------- Concentrarse ----------

    def _focus_on(self, name: str) -> str:
        if name == "cultivos" and "cultivos" not in self.inventory:
            name = "huerto"  # "concentrarse en cultivos" mira el huerto
        if name not in self._visible_objects() and name not in self.inventory:
            return f"Acción inválida: no hay '{name}' acá para concentrarse."
        self.focus = name
        return f"Te concentrás en {con_articulo(name)}."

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
            "INVENTARIO: " + (", ".join(NOMBRES_VISIBLES.get(i, i) for i in self.inventory) or "vacío"),
            "PUERTAS: " + ", ".join(doors),
            "ACCIONES:",
            "  mirar, inventario, examinar X, abrir puerta a X, ir a X,",
            "  concentrarse en X, destrabar X (o usar llave en X), abrir X,",
            "  agarrar X, llenar regadera, regar planta,",
            "  recoger cultivos (o verduras, vegetales), guardar X en Y,",
            "  llenar comedero con comida (o tazón), acariciar gato, salir",
            "TIP: para abrir, destrabar, llenar, regar, cosechar o guardar,",
            "  primero hay que concentrarse en el objeto (ej: concentrarse en pileta).",
            "  Para dar de comer al gato, concentrate en el comedero (o tazón) y",
            "  escribí 'llenar comedero con comida'; para acariciarlo, concentrate",
            "  en el gato.",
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
        "acariciarlo, cosechar el huerto y guardar lo cosechado en el armario.\n"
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
