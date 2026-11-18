from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .models import model_loader

app = FastAPI(title="Online Restaurant Ordering System API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

model_loader.index()

@app.get("/")
def read_root():
    return {"message": "Online Restaurant Ordering System API is running"}