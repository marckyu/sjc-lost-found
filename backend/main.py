from app.main import app

__all__ = ["app"]

if __name__ == "__main__":  # `python main.py` also works
    import uvicorn

    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
