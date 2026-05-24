from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import requests
import re

app = FastAPI(title="Jellyfin Animeav1 Comments Bridge")

# Habilitamos CORS para que la interfaz web de Jellyfin pueda hacer fetch a esta API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # En producción puedes acotarlo a la IP de tu Jellyfin
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}

def get_episode_id_from_html(anime_slug: str, episode: int) -> int:
    """Busca el ID interno del episodio dentro del HTML de la página."""
    url = f"https://animeav1.com/media/{anime_slug}/{episode}"
    response = requests.get(url, headers=HEADERS)
    
    if response.status_code != 200:
        raise HTTPException(status_code=404, detail=f"No se encontró el anime '{anime_slug}' o el episodio {episode} en Animeav1")
    
    html = response.text
    
    # Buscamos patrones en el JSON interno. Buscamos el ID del episodio actual.
    # Como vimos que viene en una estructura compacta de JS, este regex busca combinaciones de id:NUMERO
    # Vamos a capturar los IDs numéricos cerca de las palabras clave del episodio.
    # Una opción muy robusta es buscar el ID que interactúa con la API de comentarios.
    
    # Intentemos extraer todos los números que parecen IDs de esa línea de datos
    # Buscamos un patrón común en el objeto del episodio, ej: id:3433
    ids = re.findall(r'id:(\d+)', html)
    
    if not ids:
        # Intento secundario por si viene entre comillas '"id":3433'
        ids = re.findall(r'"id":(\d+)', html)
        
    if ids:
        # Por la estructura de la página, el ID del episodio suele ser el más alto o el último en definirse en el objeto del episodio actual.
        # Volvamos a afinar el tiro: normalmente el primer ID es el de la serie (197) y el siguiente o de los últimos es el del episodio (3433).
        # Vamos a retornar el último ID encontrado de la sección de datos, o validamos dinámicamente:
        if len(ids) >= 2:
            return int(ids[-1]) # Usualmente el ID del episodio viene después del ID de la serie
        return int(ids[0])
        
    raise HTTPException(status_code=500, detail="No se pudo extraer el ID del episodio desde el HTML")

@app.get("/comments")
def get_anime_comments(anime: str, ep: int, order: str = "popular"):
    """
    Endpoint principal al que llamará Jellyfin.
    Ejemplo: /comments?anime=one-piece&ep=1
    """
    # Formateamos el slug (minúsculas y reemplazar espacios por guiones)
    anime_slug = anime.lower().strip().replace(" ", "-")
    
    try:
        # 1. Conseguimos el ID interno del episodio
        episode_id = get_episode_id_from_html(anime_slug, ep)
        
        # 2. Le pegamos a la API real de Animeav1
        api_url = f"https://animeav1.com/api/comments?type=episode&id={episode_id}&order={order}"
        api_response = requests.get(api_url, headers=HEADERS)
        
        if api_response.status_code != 200:
            return {"anime": anime, "episode": ep, "episode_id": episode_id, "comments": [], "error": "API de origen caída o bloqueada"}
            
        # Devolvemos la respuesta exacta de la API (que ya viene en JSON limpio)
        data = api_response.json()
        return {
            "anime": anime,
            "episode": ep,
            "episode_id": episode_id,
            "comments": data
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8600)
