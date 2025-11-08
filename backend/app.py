from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.main import create_repo_roadmap


app = FastAPI(title="GitHub Repo Knowledge Map")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def root():
    return {"message": "Repo Knowledge Map Backend Running"}


@app.get("/map/")
@app.get("/roadmap")
def generate_knowledge_map(repo_url: str):
    """
    Example: /map/?repo_url=https://github.com/tiangolo/fastapi
    """
    roadmap = create_repo_roadmap(repo_url)
    return {"repo_url": repo_url, "roadmap": roadmap}
