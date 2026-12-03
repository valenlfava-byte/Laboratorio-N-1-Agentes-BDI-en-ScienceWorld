import matplotlib.pyplot as plt
import networkx as nx
import re

# Completar las siguientes funciones auxiliares con el método que ejecuta las acciones

def available_rooms(env: ScienceWorldEnv):
    """
    Observa toda la habitación actual, retorna
    el nombre de la habitación en la que se encuentra el agente
    y la lista de las habitaciones conectadas a esta ultima.
    """
    # TODO

    obs = env.step("look around")[0]

    rooms_list = re.findall(r"A door to the (.+?) \(that is (?:open|closed)\)", obs)
    current_room = re.findall(r"is called (?:the )?(.+?)\.", obs).pop()

    return current_room, rooms_list

def open_doors(env: ScienceWorldEnv, rooms: list):
    """Abre todas las puertas de la lista de habitaciones pasada por parámetro."""

    for room in rooms:
      # TODO
      env.step(f"open door to {room}")
      
def navigate(env: ScienceWorldEnv, g: nx.Graph, origin: str, target: str):
    """Mueve al agente paso a paso desde `origin` hasta `target` usando el grafo."""

    path = nx.shortest_path(g, origin, target)
    for room in path[1:]:
        # TODO
        env.step(f"go to {room}")


def show_graph(G: nx.Graph):
    """Muestra el grafo de las habitaciones descubiertas por el grafo pasado por parámetro."""

    plt.figure(figsize=(8, 6))
    pos = nx.spring_layout(G, seed=42)
    nx.draw(
        G, pos,
        with_labels=True,
        node_color="lightblue",
        node_size=2500,
        font_size=9,
        font_weight="bold",
        edge_color="gray"
    )
    plt.title("Mapa del ambiente ScienceWorld")
    plt.show()
  
#---------------------------------------------------

from collections import deque

def explore_environment(env: ScienceWorldEnv) -> nx.Graph:
    """
    Explora todas las habitaciones accesibles del entorno y
    devuelve un grafo con el mapa del ambiente.
    """

    g = nx.Graph()
    current_room, _ = available_rooms(env)

    # TODO:
    g.add_node(current_room)
    visited = {current_room}          # habitaciones ya visitadas
    queue = deque([current_room])     # habitaciones pendientes de explorar
    position = current_room           # dónde se encuentra el agente

    while queue:

        # TODO:
        room_to_explore = queue.popleft()

        # El agente tiene que estar físicamente en la habitación para verla
        navigate(env, g, position, room_to_explore)
        position = room_to_explore

        _, rooms = available_rooms(env)
        open_doors(env, rooms)

        for room in rooms:
            # TODO:
             g.add_edge(room_to_explore, room)   # NetworkX crea el nodo si no existe
             if room not in visited:
                visited.add(room)
                queue.append(room)

    return g


G = explore_environment(env)
show_graph(G)
