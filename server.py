
from fastapi import FastAPI
from fastapi.responses import PlainTextResponse

app = FastAPI()


@app.get("/callback")
def callback():
    return PlainTextResponse(
        "Authorization received. "
        "Copy the complete URL into your terminal."
    )


@app.get("/privacy")
def privacy():
    return PlainTextResponse(
        "Personal application for accessing my own "
        "bank accounts. Financial data is processed locally."
    )


@app.get("/terms")
def terms():
    return PlainTextResponse(
        "This application is exclusively intended "
        "for personal, non-commercial use."
    )
